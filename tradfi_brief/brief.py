"""TradFi brief for @DexiScan: the data, the guards and the delivery behind the cloud scheduled task.

The task (tradfi_brief/PROMPT.md) runs in a Claude Code cloud session on the owner's subscription, PC off.
Claude writes the words; this script does everything that must not depend on a model: when to post, which numbers
exist, whether a draft uses only those numbers, the Telegram call, and what was already sent today.

    python3 tradfi_brief/brief.py plan               preopen | intraday | off, from New York time
    python3 tradfi_brief/brief.py facts              writes tradfi_brief/out/facts.json for the current mode
    python3 tradfi_brief/brief.py lint  <drafts>     every number in a post must come from facts.json
    python3 tradfi_brief/brief.py send  <drafts>     the owner's note (Czech, facts), then each post alone, then state

Environment: DEXISCAN_REMOTE_KEY (X_BRIEF_KEY_REMOTE on the web), TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID,
optional DEXISCAN_BASE (default https://dexiscan.com), TRADFI_BRIEF_MODE (force a mode for a test run),
TRADFI_BRIEF_DRY=1 (send prints instead of posting and records nothing). Standard library only.
Secrets are never printed: errors name the variable, never its value.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
ET = ZoneInfo("America/New_York")
STATE_BRANCH = "claude/tradfi-brief-state"
STATE_FILE = "sent.json"
STATE_KEEP_DAYS = 7
MAX_INTRADAY_PER_DAY = 4
MIN_MOMENT_USD = 250_000   # an intraday post needs real money behind the moment
MIN_FLOW_USD = 100_000     # smallest add or flow a market read may name
AGAINST_MOVE_PCT = 1.0     # price move (in %) that makes a flow "against the move"

# NYSE full-day closures (nyse.com holiday calendar). Early closes (13:00 ET) are not modelled: an intraday run after
# an early close finds no new moment more often than not, and a post then is harmless.
HOLIDAYS = {
    date(2026, 1, 1), date(2026, 1, 19), date(2026, 2, 16), date(2026, 4, 3), date(2026, 5, 25), date(2026, 6, 19),
    date(2026, 7, 3), date(2026, 9, 7), date(2026, 11, 26), date(2026, 12, 25),
    date(2027, 1, 1), date(2027, 1, 18), date(2027, 2, 15), date(2027, 3, 26), date(2027, 5, 31), date(2027, 6, 18),
    date(2027, 7, 5), date(2027, 9, 6), date(2027, 11, 25), date(2027, 12, 24),
}
HOLIDAYS_UNTIL = date(2027, 12, 31)
PREOPEN_FROM, OPEN, CLOSE = time(8, 0), time(9, 30), time(16, 0)

# Tickers whose meaning was checked (owner rule: never describe a ticker nobody verified). Anything else: cashtag only.
VERIFIED_TICKERS = {
    "SKHX": "SK hynix", "DRAM": "Roundhill Memory ETF", "MU": "Micron", "NVDA": "Nvidia", "GOOGL": "Alphabet",
    "TSLA": "Tesla", "SP500": "S&P 500 index", "EWY": "iShares MSCI South Korea ETF", "CL": "WTI crude oil",
    "TLT": "iShares 20+ Year Treasury Bond ETF", "NATGAS": "natural gas", "GOLD": "gold", "SILVER": "silver",
}

# Story C themes: only verified tickers, so a theme total never groups a ticker nobody checked.
THEMES = {"memory chips": {"DRAM", "SKHX", "MU"}}


# ── time ────────────────────────────────────────────────────────────────────

def plan(now: datetime | None = None) -> dict:
    """Which run this is, from New York wall time (DST handled by zoneinfo)."""
    now = now or datetime.now(timezone.utc)
    et = now.astimezone(ET)
    d, t = et.date(), et.time()
    out = {"now_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "now_et": et.strftime("%Y-%m-%d %H:%M %Z"),
           "date_et": d.isoformat()}
    forced = os.environ.get("TRADFI_BRIEF_MODE", "").strip()
    if forced:
        return {**out, "mode": forced, "reason": "forced by TRADFI_BRIEF_MODE"}
    if d.weekday() >= 5:
        return {**out, "mode": "off", "reason": "weekend"}
    if d in HOLIDAYS:
        return {**out, "mode": "off", "reason": "NYSE holiday"}
    if d > HOLIDAYS_UNTIL:
        out["warning"] = f"holiday table ends {HOLIDAYS_UNTIL}; extend HOLIDAYS in brief.py"
    if PREOPEN_FROM <= t < OPEN:
        return {**out, "mode": "preopen", "reason": "before the US open"}
    if OPEN <= t < CLOSE:
        return {**out, "mode": "intraday", "reason": "US session"}
    return {**out, "mode": "off", "reason": "outside 08:00-16:00 New York"}


# ── formatting: every number a post may print is made here ─────────────────

def usd(v: float) -> str:
    a = abs(v)
    if a >= 1e9:
        return f"${a / 1e9:.1f}B"
    if a >= 1e6:
        return f"${a / 1e6:.1f}M"
    if a >= 1e3:
        return f"${round(a / 1e3)}k"
    return f"${round(a)}"


def price(v: float) -> str:
    a = abs(v)
    if a >= 1000:
        return f"{v:,.0f}"
    if a >= 10:
        return f"{v:,.2f}"
    return f"{v:.4g}"


def pct(v: float, signed: bool = True) -> str:
    return f"{v:+.1f}%" if signed else f"{v:.1f}%"


def lev(v: float) -> str:
    return f"{v:.1f}x"


def num(x) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


# ── data ────────────────────────────────────────────────────────────────────

def _get(path: str) -> dict | list:
    base = os.environ.get("DEXISCAN_BASE", "https://dexiscan.com").rstrip("/")
    key = os.environ.get("DEXISCAN_REMOTE_KEY", "").strip()
    if not key:
        raise SystemExit("DEXISCAN_REMOTE_KEY is not set in the cloud environment")
    req = urllib.request.Request(base + path, headers={"X-Admin-Key": key, "Accept": "application/json",
                                                       "User-Agent": "dexiscan-tradfi-brief"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"GET {path}: HTTP {e.code}") from None
    except urllib.error.URLError as e:
        raise SystemExit(f"GET {path}: {e.reason} (is the host allowed in the cloud environment's network settings?)") from None


def fetch(mode: str) -> dict:
    src = {"dashboard": _get("/api/dashboard"), "book": _get("/api/xyz/positions/assets?venue=all")}
    if mode == "preopen":
        src["xbrief_xyz"] = _get("/api/x-brief/xyz")
        src["xbrief_crypto"] = _get("/api/x-brief")
    return src


class Facts:
    """Collects facts and the exact strings a post may print."""

    def __init__(self):
        self.numbers: set[str] = set()

    def f(self, s: str) -> str:
        self.numbers.add(s)
        return s


def book_rows(book: list, F: Facts) -> list[dict]:
    rows = []
    for r in book or []:
        lv, sv = num(r.get("long_value")), num(r.get("short_value"))
        lc, sc = int(num(r.get("long_count"))), int(num(r.get("short_count")))
        if lv + sv <= 0:
            continue
        side = "long" if lv >= sv else "short"
        tk = r.get("ticker") or r.get("asset")
        rows.append({
            "ticker": tk, "venues": r.get("venues") or [],
            "long_wallets": F.f(str(lc)), "short_wallets": F.f(str(sc)),
            "long_usd": F.f(usd(lv)), "short_usd": F.f(usd(sv)),
            "net_side": side, "net_usd": F.f(usd(lv - sv)),
            "_size": max(lv, sv),
            "meaning": VERIFIED_TICKERS.get(tk),
        })
    rows.sort(key=lambda x: -x["_size"])
    return rows


def tradfi_bias(markets: dict, F: Facts) -> dict:
    """Stocks + commodities from the Dashboard's markets block; bias = (L - S) / (L + S), the product's formula."""
    def part(m):
        x = markets.get(m) or {}
        return num((x.get("now") or {}).get("long")), num((x.get("now") or {}).get("short")), \
            num((x.get("d1") or {}).get("long")), num((x.get("d1") or {}).get("short")), x.get("wallets") or {}
    out = {"per_market": {}}
    L = S = L1 = S1 = 0.0
    for m in ("stocks", "commodities"):
        l, s, l1, s1, w = part(m)
        L, S, L1, S1 = L + l, S + s, L1 + l1, S1 + s1
        out["per_market"][m] = {"long_usd": F.f(usd(l)), "short_usd": F.f(usd(s)),
                                "wallets_long": F.f(str(w.get("long", 0))), "wallets_short": F.f(str(w.get("short", 0))),
                                "wallets_neutral": F.f(str(w.get("neutral", 0)))}
    b = (L - S) / (L + S) if L + S else 0.0
    b1 = (L1 - S1) / (L1 + S1) if L1 + S1 else 0.0
    out.update({
        "long_usd": F.f(usd(L)), "short_usd": F.f(usd(S)), "net_usd": F.f(usd(L - S)),
        "net_side": "long" if L >= S else "short",
        "bias_pct": F.f(f"{abs(b) * 100:.0f}%"),
        "bias_side": "long" if b >= 0 else "short",
        "bias_24h_ago_pct": F.f(f"{abs(b1) * 100:.0f}%"), "bias_24h_ago_side": "long" if b1 >= 0 else "short",
        "net_24h_ago_usd": F.f(usd(L1 - S1)),
        "arithmetic": f"stocks+commodities now L {L:.0f} S {S:.0f}; 24h ago L {L1:.0f} S {S1:.0f}; bias=(L-S)/(L+S)",
        "venues": "Hyperliquid xyz + Lighter",
    })
    return out


def moment_key(m: dict) -> str:
    return f"{m.get('kind')}|{m.get('key')}|{m.get('side')}"


def shape_moment(m: dict, rows_by_ticker: dict, F: Facts) -> dict:
    v = m.get("v") or {}
    nums = {}
    for k, val in v.items():
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            if k in ("now", "d1", "pd", "net"):
                nums[k] = F.f(usd(val)) if k != "net" else F.f(str(int(val)))
            elif k == "ret":
                nums[k] = F.f(pct(val))
            else:
                nums[k] = F.f(str(int(val)) if float(val).is_integer() else f"{val:.1f}")
    a = v.get("a") or str(m.get("key", "")).split(":")[-1]
    return {"key": moment_key(m), "kind": m.get("kind"), "ticker": a, "side": m.get("side"), "venue": m.get("venue"),
            "window": m.get("win"), "dashboard_head": m.get("head"), "dashboard_sub": m.get("sub"),
            "numbers": nums, "wallet": v.get("addr"), "book_row": rows_by_ticker.get(a),
            "meaning": VERIFIED_TICKERS.get(a)}


def _same_side(book: dict, coin: str, side: str, F: Facts) -> dict:
    """The x-brief book card (HL xyz): how many wallets hold this coin on this side and how much in total."""
    row = next((r for r in book.get("longs" if side == "long" else "shorts") or [] if r.get("coin") == coin), None)
    if not row:
        return {}
    return {"wallets_same_side_hl_xyz": F.f(str(row.get("count"))), "same_side_usd_hl_xyz": F.f(usd(num(row.get("value"))))}


def stories(xb: dict, xc: dict, F: Facts) -> dict:
    """A: the largest position near liquidation + leverage. C: one wallet with several stock positions."""
    cards = (xb or {}).get("cards") or {}
    out = {}
    risk = (cards.get("liquidation") or {}).get("largest_at_risk")
    levc = cards.get("leverage") or {}
    if risk and num(risk.get("value")) >= 1e6:
        coin = risk["coin"]
        lev_coin = next((c for c in levc.get("coins") or [] if c.get("coin") == coin), None)
        out["A"] = {
            "ticker": coin, "side": risk.get("side"), "position_usd": F.f(usd(num(risk["value"]))),
            "liq_price": F.f(price(num(risk["liq"]))), "mark_price": F.f(price(num(risk["mark"]))),
            "drop_to_liq": F.f(pct(num(risk["dist"]) * 100, signed=False)),
            "points_to_liq": F.f(f"{abs(num(risk['mark']) - num(risk['liq'])):,.0f}"),
            "avg_leverage_this_side": F.f(lev(num(lev_coin[risk.get("side")]))) if lev_coin and lev_coin.get(risk.get("side")) else None,
            **_same_side(cards.get("book") or {}, coin, risk.get("side"), F),
            "venue": "Hyperliquid xyz", "meaning": VERIFIED_TICKERS.get(coin),
        }
    sw = cards.get("swing") or {}
    by_wallet = defaultdict(list)
    for r in (sw.get("losers") or []) + (sw.get("winners") or []):
        by_wallet[r.get("wallet")].append(r)
    best = max(by_wallet.items(), key=lambda kv: sum(num(r.get("value")) for r in kv[1]), default=None)
    if best and len(best[1]) >= 2 and sum(num(r.get("value")) for r in best[1]) >= 5e6:
        wallet, rows = best
        legs = []
        seen = set()
        for r in sorted(rows, key=lambda r: -num(r.get("value"))):
            if r["coin"] in seen:
                continue
            seen.add(r["coin"])
            legs.append({"ticker": r["coin"], "side": r.get("side"), "position_usd": F.f(usd(num(r.get("value")))),
                         "entry": F.f(price(num(r.get("entry")))), "mark": F.f(price(num(r.get("mark")))),
                         "open_pnl": F.f(("+" if num(r.get("upnl")) >= 0 else "-") + usd(num(r.get("upnl")))),
                         "leverage": F.f(f"{num(r.get('lev')):.0f}x"), "meaning": VERIFIED_TICKERS.get(r["coin"]),
                         "price_since_entry": F.f(pct((num(r.get("mark")) / num(r.get("entry")) - 1) * 100)) if num(r.get("entry")) else None})
        total = sum(num(r.get("value")) for r in rows)
        upnl = sum(num(r.get("upnl")) for r in rows)
        crypto = [r for r in ((((xc or {}).get("cards") or {}).get("swing") or {}).get("losers") or [])
                  + ((((xc or {}).get("cards") or {}).get("swing") or {}).get("winners") or []) if r.get("wallet") == wallet]
        themes = {}
        for name, tickers in THEMES.items():
            th = [r for r in rows if r["coin"] in tickers]
            if len({r["coin"] for r in th}) >= 2:
                tu = sum(num(r.get("upnl")) for r in th)
                themes[name] = {"tickers": sorted({r["coin"] for r in th}), "position_usd": F.f(usd(sum(num(r.get("value")) for r in th))),
                                "open_pnl": F.f(("+" if tu >= 0 else "-") + usd(tu))}
        out["C"] = {
            "wallet": wallet, "stock_book_usd": F.f(usd(total)), "themes": themes,
            "open_pnl_total": F.f(("+" if upnl >= 0 else "-") + usd(upnl)), "legs": legs,
            "crypto_legs_same_wallet": [{"coin": r.get("coin"), "side": r.get("side"), "position_usd": F.f(usd(num(r.get("value"))))}
                                        for r in crypto],
            "venue": "Hyperliquid xyz",
        }
    return out


def _flow(item: dict, ret_key: str, F: Facts) -> dict:
    """One accumulation row (x-brief, HL xyz) as a market read: which way the money moved and against what price."""
    d = num(item.get("positioning_delta"))
    ret = num(item.get(ret_key))
    toward = "long" if d >= 0 else "short"
    out = {"ticker": item.get("coin"), "toward": toward, "net_usd": F.f(usd(d)),
           "wallets": F.f(str(int(num(item.get("breadth"))))), "price_change": F.f(pct(ret)),
           "meaning": VERIFIED_TICKERS.get(item.get("coin"))}
    for k in ("long_added", "long_cut", "short_added", "short_cut"):
        if num(item.get(k)) >= 50_000:
            out[k] = F.f(usd(num(item.get(k))))
    if abs(ret) >= AGAINST_MOVE_PCT and (d > 0) != (ret > 0):
        out["read"] = "buying into a falling price" if d > 0 else "selling into a rising price"
    elif abs(ret) >= AGAINST_MOVE_PCT:
        out["read"] = "following the price"
    if toward == "long" and num(item.get("short_cut")) > num(item.get("long_added")):
        out["mostly"] = "shorts covering, few new longs"
    elif toward == "short" and num(item.get("long_cut")) > num(item.get("short_added")):
        out["mostly"] = "longs closing, few new shorts"
    return out


def market_read(xb: dict, F: Facts) -> dict:
    """What the whales did to the market, for a take: the week, the day, and where they pushed against price."""
    cards = (xb or {}).get("cards") or {}
    wk = cards.get("weekly") or {}
    out = {"venue": "Hyperliquid xyz"}
    b = wk.get("bias") or {}
    if b.get("start") is not None and b.get("end") is not None:
        s, e = num(b["start"]), num(b["end"])
        out["week_bias"] = {"week_ago_pct": F.f(f"{abs(s) * 100:.0f}%"), "week_ago_side": "long" if s >= 0 else "short",
                            "now_pct": F.f(f"{abs(e) * 100:.0f}%"), "now_side": "long" if e >= 0 else "short"}
    week = [i for i in ((cards.get("accumulation7d") or {}).get("list") or []) if abs(num(i.get("positioning_delta"))) >= MIN_FLOW_USD]
    out["week_flows"] = [_flow(i, "window_return_pct", F) for i in week[:5]]
    day = [i for i in ((cards.get("accumulation") or {}).get("list") or []) if abs(num(i.get("positioning_delta"))) >= MIN_FLOW_USD]
    out["day_flows"] = [_flow(i, "window_return_pct", F) for i in day[:6]]
    adds = ((cards.get("adds") or {}).get("list") or [])
    out["adds_24h"] = [{"ticker": a["coin"], "side": a["side"], "added_usd": F.f(usd(num(a["added"]))),
                        "wallets": F.f(str(a["wallets"])), "price_change": F.f(pct(num(a["window_return_pct"]))),
                        "meaning": VERIFIED_TICKERS.get(a["coin"])}
                       for a in adds if num(a.get("added")) >= MIN_FLOW_USD][:6]
    return out


def _moment_usd(m: dict) -> float | None:
    v = m.get("v") or {}
    vals = [abs(num(v[k])) for k in ("now", "d1", "pd", "net") if k in v and m.get("kind") != "signal"]
    return max(vals) if vals else None


def postable_moments(moments: list) -> list:
    """Drop moments too small to post and a wallet's offsetting pair (a hedge closed on both legs says nothing)."""
    by_addr = defaultdict(set)
    for m in moments:
        a = (m.get("v") or {}).get("addr")
        if a:
            by_addr[a].add(m.get("side"))
    out = []
    for m in moments:
        size = _moment_usd(m)
        if size is not None and size < MIN_MOMENT_USD:
            continue
        a = (m.get("v") or {}).get("addr")
        if a and len(by_addr[a]) > 1:
            continue
        out.append(m)
    return out


def build_facts(mode: str, src: dict, state: dict, today: str) -> dict:
    F = Facts()
    dash = src["dashboard"] or {}
    rows = book_rows(src.get("book") or [], F)
    by_t = {r["ticker"]: {k: v for k, v in r.items() if k != "_size"} for r in rows}
    facts = {"mode": mode, "date_et": today, "data_at": dash.get("at"),
             "sources": ["GET /api/dashboard (markets, moments)", "GET /api/xyz/positions/assets?venue=all (HL xyz + Lighter)"]}
    moments = postable_moments(((dash.get("moments") or {}).get("stocks")) or [])
    sent_today = set(((state.get("days") or {}).get(today) or {}).get("moments") or [])
    if mode == "preopen":
        xb, xc = src.get("xbrief_xyz") or {}, src.get("xbrief_crypto") or {}
        facts["sources"] += ["GET /api/x-brief/xyz (HL xyz cards)", "GET /api/x-brief (HL crypto cards, story C only)"]
        facts["already_sent_today"] = bool(((state.get("days") or {}).get(today) or {}).get("preopen"))
        facts["bias"] = tradfi_bias(dash.get("markets") or {}, F)
        facts["board"] = [{k: v for k, v in r.items() if k != "_size"} for r in rows[:8]]
        facts["market_read"] = market_read(xb, F)
        facts["stories"] = stories(xb, xc, F)
        facts["moments_today"] = [shape_moment(m, by_t, F) for m in moments[:8]]
    else:
        new = [m for m in moments if moment_key(m) not in sent_today]
        n_today = len(sent_today)
        facts["intraday_sent_today"] = n_today
        facts["new_moments"] = [] if n_today >= MAX_INTRADAY_PER_DAY else [shape_moment(m, by_t, F) for m in new[:2]]
    for meaning in VERIFIED_TICKERS.values():  # "S&P 500 index": a name, printed with the cashtag, not data
        for m in NUM_RE.finditer(meaning):
            F.f(m.group(0))
    facts["allowed_numbers"] = sorted(F.numbers)
    return facts


# ── state (a one-file branch, written with git plumbing: no checkout) ──────

def _git(*args, input_: str | None = None) -> str:
    env = {**os.environ}
    env.setdefault("GIT_AUTHOR_NAME", "tradfi-brief")
    env.setdefault("GIT_AUTHOR_EMAIL", "tradfi-brief@users.noreply.github.com")
    env.setdefault("GIT_COMMITTER_NAME", env["GIT_AUTHOR_NAME"])
    env.setdefault("GIT_COMMITTER_EMAIL", env["GIT_AUTHOR_EMAIL"])
    # bytes in and out: text mode would turn "\n" into "\r\n" on Windows and name the file "sent.json\r"
    r = subprocess.run(["git", *args], cwd=HERE.parent, input=None if input_ is None else input_.encode(),
                       capture_output=True, env=env)
    if r.returncode:
        raise RuntimeError(f"git {args[0]}: {r.stderr.decode(errors='replace').strip()[:300]}")
    return r.stdout.decode().strip()


def load_state() -> tuple[dict, str | None]:
    try:
        _git("fetch", "-q", "origin", STATE_BRANCH)
        head = _git("rev-parse", "FETCH_HEAD")
        return json.loads(_git("show", f"{head}:{STATE_FILE}")), head
    except (RuntimeError, json.JSONDecodeError):
        return {"days": {}}, None


def save_state(state: dict, parent: str | None, msg: str) -> None:
    keep = sorted(state.get("days", {}))[-STATE_KEEP_DAYS:]
    state = {"days": {d: state["days"][d] for d in keep}}
    blob = _git("hash-object", "-w", "--stdin", input_=json.dumps(state, indent=1, sort_keys=True) + "\n")
    tree = _git("mktree", "-z", input_=f"100644 blob {blob}\t{STATE_FILE}\0")
    commit = _git("commit-tree", tree, *(["-p", parent] if parent else []), "-m", msg)
    _git("push", "-q", "origin", f"{commit}:refs/heads/{STATE_BRANCH}")


# ── lint ────────────────────────────────────────────────────────────────────

NUM_RE = re.compile(r"(?<![A-Za-z0-9.])[-+]?\$?\d[\d,]*(?:\.\d+)?(?:[kMB%x])?")
BANNED = [
    "here's", "let that sink in", "read that again", "not just", "stay tuned", "bottom line", "meanwhile",
    "underneath", "under it", "game-changer", "delve", "dive in", "buckle up", "the kicker", "spoiler",
    "the result?", "unpopular opinion", "nobody talks about", "went the other way", "not one of them",
    "barely moved", "we'll see", "under water", "underwater", "ai-driven", "in conclusion",
]


def _bare(s: str) -> str:
    return s.lstrip("+-").lstrip("$").rstrip("%xkMB").replace(",", "")


def _unknown_numbers(text: str, allowed: set, allowed_bare: set) -> list[str]:
    out = []
    for m in NUM_RE.finditer(text):
        tok = m.group(0).rstrip(",.")
        core = tok.lstrip("+-")
        if core in allowed or tok in allowed or _bare(tok) in allowed_bare:
            continue
        if re.fullmatch(r"\d{1,2}", core) and int(core) <= 24:
            continue  # small counts and windows (24h, 7 days) are words, not data
        out.append(tok)
    return out


def lint(drafts: dict, facts: dict) -> list[str]:
    allowed = set(facts.get("allowed_numbers") or [])
    allowed_bare = {_bare(a) for a in allowed}
    problems = []
    posts = drafts.get("posts") or []
    if not posts:
        problems.append("no posts")
    for i, p in enumerate(posts, 1):
        t = p.get("text") or ""
        tag = f"post {i} ({p.get('type')})"
        if "—" in t or "–" in t or " -- " in t:
            problems.append(f"{tag}: dash (em/en/--) found")
        if re.search(r"(^|\s)#\w", t):
            problems.append(f"{tag}: hashtag")
        if "http" in t or "dexiscan.com" in t.lower():
            problems.append(f"{tag}: link in the post (links go in a reply)")
        low = t.lower()
        for b in BANNED:
            if b in low:
                problems.append(f"{tag}: banned phrase '{b}'")
        problems += [f"{tag}: number '{tok}' is not in facts.json" for tok in _unknown_numbers(t, allowed, allowed_bare)]
        if p.get("type") in ("B", "TAKE") and re.search(r"\bpnl\b|in the red|losing", low):
            problems.append(f"{tag}: the market read shows no open PnL of the whole book (owner 2026-12-14)")
        head = "\n".join(t.splitlines()[:2])
        if len(head) > 280:
            problems.append(f"{tag}: first two lines are {len(head)} chars, the point must land before 'Show more' (280)")
    if not (drafts.get("humanizer") or "").strip():
        problems.append("humanizer note is empty: write what the humanizer pass changed")
    # the note's facts are read as data too (owner 2026-12-16): no number in them that facts.json lacks
    note_facts = drafts.get("facts") or []
    if not isinstance(note_facts, list) or not note_facts:
        problems.append("facts is empty: list the numbers the posts rest on, one line each, in Czech")
    else:
        for line in note_facts:
            problems += [f"facts: number '{tok}' is not in facts.json"
                         for tok in _unknown_numbers(str(line), allowed, allowed_bare)]
    return problems


# ── Telegram ────────────────────────────────────────────────────────────────

def telegram(text: str) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        raise SystemExit("TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID are not set in the cloud environment")
    body = urllib.parse.urlencode({"chat_id": chat, "text": text[:4096], "disable_web_page_preview": "true"}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=body)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            if not json.load(r).get("ok"):
                raise SystemExit("Telegram answered ok=false")
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Telegram: HTTP {e.code}") from None
    except urllib.error.URLError as e:
        raise SystemExit(f"Telegram: {e.reason} (is api.telegram.org allowed in the network settings?)") from None


MODE_CZ = {"preopen": "před otevřením", "intraday": "během obchodování"}


def note_text(drafts: dict, facts: dict) -> str:
    """The owner's note (owner 2026-12-16): sent first, in Czech, facts behind the posts. Not for X."""
    posts = drafts.get("posts") or []
    types = " + ".join(p.get("type", "?") for p in posts)
    n = len(posts)
    lines = [f"📋 Poznámka, nepostovat · TradFi brief {MODE_CZ.get(facts['mode'], facts['mode'])} · "
             f"{facts['date_et']} · {types}",
             "Pod ní přijde 1 příspěvek na X, ke zkopírování." if n == 1 else
             f"Pod ní {'přijdou' if n < 5 else 'přijde'} {n} {'příspěvky' if n < 5 else 'příspěvků'} na X, "
             "každý zvlášť, ke zkopírování.",
             "",
             "Fakta:"]
    lines += [f"• {str(f).strip()}" for f in drafts.get("facts") or []]
    if (drafts.get("checks") or "").strip():
        lines += ["", "Ověř: " + drafts["checks"].strip()]
    lines += ["", f"data {facts.get('data_at') or '?'} · Hyperliquid xyz + Lighter",
              f"humanizer: {drafts.get('humanizer', '').strip()}"]
    return "\n".join(lines)


# ── CLI ─────────────────────────────────────────────────────────────────────

def _read_json(p: str | Path) -> dict:
    return json.loads(Path(p).read_text(encoding="utf-8"))


def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "plan"
    if cmd == "plan":
        print(json.dumps(plan(), indent=1))
        return 0
    if cmd == "facts":
        p = plan()
        if p["mode"] == "off":
            print(json.dumps(p, indent=1))
            return 0
        state, _ = load_state()
        facts = build_facts(p["mode"], fetch(p["mode"]), state, p["date_et"])
        facts["plan"] = p
        OUT.mkdir(exist_ok=True)
        (OUT / "facts.json").write_text(json.dumps(facts, indent=1, ensure_ascii=False), encoding="utf-8")
        summary = {"mode": facts["mode"], "file": str(OUT / "facts.json")}
        if facts["mode"] == "preopen":
            summary["already_sent_today"] = facts["already_sent_today"]
            summary["stories"] = sorted(facts["stories"])
        else:
            summary["new_moments"] = [m["dashboard_head"] for m in facts["new_moments"]]
        print(json.dumps(summary, indent=1, ensure_ascii=False))
        return 0
    if cmd in ("lint", "send"):
        drafts = _read_json(argv[2] if len(argv) > 2 else OUT / "drafts.json")
        facts = _read_json(OUT / "facts.json")
        problems = lint(drafts, facts)
        if problems:
            print("\n".join(problems))
            return 1
        if cmd == "lint":
            print("lint ok")
            return 0
        if os.environ.get("TRADFI_BRIEF_DRY"):
            print("--- note\n" + note_text(drafts, facts))
            for p in drafts["posts"]:
                print(f"--- {p.get('type')} ({len(p['text'])} chars)\n{p['text']}")
            return 0
        state, parent = load_state()
        day = state.setdefault("days", {}).setdefault(facts["date_et"], {})
        if facts["mode"] == "preopen" and day.get("preopen"):
            print("pre-open brief already sent today: nothing sent")
            return 0
        # the note first, then each post alone: the last messages are the clean posts he copies to X
        telegram(note_text(drafts, facts))
        for p in drafts["posts"]:
            telegram(p["text"])
        keys = [p["moment_key"] for p in drafts["posts"] if p.get("moment_key")]
        if facts["mode"] == "preopen":
            # what the board already covered is not news at 9:30: D waits for a moment that appears later
            day["preopen"] = True
            keys += [m["key"] for m in facts.get("moments_today") or []]
        day["moments"] = sorted(set(day.get("moments") or []) | set(keys))
        try:
            save_state(state, parent, f"{facts['mode']} {facts['date_et']} {' '.join(keys)}".strip())
        except RuntimeError as e:
            print(f"sent, but the state was not saved ({e}); the next run may repeat a moment")
            return 0
        print(f"sent {len(drafts['posts'])} post(s) + note")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
