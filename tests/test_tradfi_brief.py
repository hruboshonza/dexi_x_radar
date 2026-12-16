import json
import os
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tradfi_brief"))
import brief  # noqa: E402


def utc(*a):
    return datetime(*a, tzinfo=timezone.utc)


MARKETS = {
    "stocks": {"now": {"long": 101_868_368, "short": 27_508_621}, "d1": {"long": 101_326_198, "short": 26_621_457},
               "wallets": {"long": 58, "short": 44, "neutral": 9}},
    "commodities": {"now": {"long": 3_049_875, "short": 7_135_140}, "d1": {"long": 2_641_453, "short": 7_127_858},
                    "wallets": {"long": 18, "short": 8, "neutral": 1}},
}
MOMENT = {"kind": "flip", "m": "stocks", "key": "perp:EWY", "side": "short", "head": "EWY flipped: $5k long to $1.8M short",
          "sub": "one wallet, 0x67fc…e51d, 24h net change", "t": None, "win": "24h", "venue": "Hyperliquid",
          "v": {"a": "EWY", "form": "flip", "now": -1_755_833.1, "d1": 4_844.7, "addr": "0x67fc…e51d"}}
BOOK = [{"ticker": "NVDA", "venues": ["hyperliquid", "lighter"], "long_count": "25", "short_count": "11",
         "long_value": "27171508.80", "short_value": "274340.73", "total_upnl": "-1001110.52"},
        {"ticker": "EWY", "venues": ["hyperliquid"], "long_count": "2", "short_count": "3",
         "long_value": "41000", "short_value": "1810000", "total_upnl": "0"}]
XB = {"cards": {
    "liquidation": {"largest_at_risk": {"coin": "SP500", "side": "long", "value": 12_873_733.5, "dist": 0.03696,
                                        "liq": 6833.7, "mark": 7095.99}},
    "leverage": {"coins": [{"coin": "SP500", "long": 48.695, "short": 4.04}]},
    "book": {"longs": [{"coin": "SP500", "value": 13_140_232, "count": 4}], "shorts": []},
    "adds": {"list": [{"coin": "EWY", "side": "short", "added": 1_777_846.9, "wallets": 2, "window_return_pct": -3.207},
                      {"coin": "SOXL", "side": "short", "added": 3425.1, "wallets": 2, "window_return_pct": -1.9}]},
    "weekly": {"bias": {"start": 0.6103, "end": 0.5781}},
    "accumulation7d": {"list": [
        {"coin": "NVDA", "positioning_delta": 6_444_517.16, "long_added": 6_283_131.34, "short_added": 9_210.71,
         "long_cut": 11_803.47, "short_cut": 182_400, "breadth": 12, "window_return_pct": -7.192},
        {"coin": "GOLD", "positioning_delta": -3_800_062.32, "long_added": 9_455.63, "short_added": 0,
         "long_cut": 3_809_517.94, "short_cut": 0, "breadth": 2, "window_return_pct": -1.246}]},
    "accumulation": {"list": [
        {"coin": "SKHX", "positioning_delta": 767_344.11, "long_added": 25_271.27, "short_added": 0, "long_cut": 65_050.68,
         "short_cut": 807_123.52, "breadth": 4, "window_return_pct": -3.005},
        {"coin": "TLT", "positioning_delta": 40_000, "long_added": 40_000, "breadth": 1, "window_return_pct": 0.1}]},
    "swing": {"losers": [
        {"coin": "DRAM", "side": "long", "value": 6_624_692, "upnl": -3_374_999, "entry": 60.25, "mark": 39.915, "lev": 20, "wallet": "0x519c…6a47"},
        {"coin": "SKHX", "side": "long", "value": 4_424_125, "upnl": -1_002_298, "entry": 1104.633, "mark": 900.6, "lev": 5, "wallet": "0x519c…6a47"},
    ], "winners": []},
}}
SRC = {"dashboard": {"at": "2026-12-14T10:13:26Z", "markets": MARKETS, "moments": {"stocks": [MOMENT]}},
       "book": BOOK, "xbrief_xyz": XB, "xbrief_crypto": {}}


class PlanTest(unittest.TestCase):
    def setUp(self):
        os.environ.pop("TRADFI_BRIEF_MODE", None)

    def test_winter_and_summer_preopen(self):
        self.assertEqual(brief.plan(utc(2026, 12, 15, 13, 30))["mode"], "preopen")   # 08:30 EST
        self.assertEqual(brief.plan(utc(2026, 12, 15, 14, 30))["mode"], "intraday")  # 09:30 EST
        self.assertEqual(brief.plan(utc(2027, 6, 15, 12, 30))["mode"], "preopen")    # 08:30 EDT
        self.assertEqual(brief.plan(utc(2027, 6, 15, 20, 30))["mode"], "off")        # 16:30 EDT

    def test_weekend_and_holiday_off(self):
        self.assertEqual(brief.plan(utc(2026, 12, 19, 14, 30))["reason"], "weekend")
        self.assertEqual(brief.plan(utc(2026, 12, 25, 14, 30))["reason"], "NYSE holiday")
        self.assertEqual(brief.plan(utc(2026, 12, 15, 12, 30))["mode"], "off")       # 07:30 EST

    def test_forced_mode(self):
        os.environ["TRADFI_BRIEF_MODE"] = "intraday"
        try:
            self.assertEqual(brief.plan(utc(2026, 12, 19, 3, 0))["mode"], "intraday")
        finally:
            del os.environ["TRADFI_BRIEF_MODE"]


class FormatTest(unittest.TestCase):
    def test_formats(self):
        self.assertEqual(brief.usd(27_096_184), "$27.1M")
        self.assertEqual(brief.usd(-386_185), "$386k")
        self.assertEqual(brief.price(6833.7), "6,834")
        self.assertEqual(brief.price(60.25), "60.25")
        self.assertEqual(brief.pct(-3.207), "-3.2%")
        self.assertEqual(brief.lev(48.695), "48.7x")


class FactsTest(unittest.TestCase):
    def test_preopen(self):
        f = brief.build_facts("preopen", SRC, {"days": {}}, "2026-12-14")
        self.assertEqual(f["bias"]["net_usd"], "$70.3M")
        self.assertEqual(f["bias"]["bias_pct"], "50%")
        self.assertEqual(f["board"][0]["ticker"], "NVDA")
        self.assertEqual(f["board"][0]["long_wallets"], "25")
        self.assertNotIn("_size", f["board"][0])
        r = f["market_read"]
        self.assertEqual([a["ticker"] for a in r["adds_24h"]], ["EWY"])  # SOXL $3k is dust
        self.assertEqual(r["week_bias"], {"week_ago_pct": "61%", "week_ago_side": "long", "now_pct": "58%", "now_side": "long"})
        nv, gold = r["week_flows"]
        self.assertEqual((nv["toward"], nv["net_usd"], nv["long_added"], nv["price_change"], nv["read"]),
                         ("long", "$6.4M", "$6.3M", "-7.2%", "buying into a falling price"))
        self.assertEqual((gold["toward"], gold["long_cut"], gold["read"], gold["mostly"]),
                         ("short", "$3.8M", "following the price", "longs closing, few new shorts"))
        self.assertEqual([x["ticker"] for x in r["day_flows"]], ["SKHX"])  # TLT $40k is below the floor
        self.assertEqual(r["day_flows"][0]["mostly"], "shorts covering, few new longs")
        a = f["stories"]["A"]
        self.assertEqual((a["liq_price"], a["mark_price"], a["drop_to_liq"], a["avg_leverage_this_side"]),
                         ("6,834", "7,096", "3.7%", "48.7x"))
        self.assertEqual((a["wallets_same_side_hl_xyz"], a["same_side_usd_hl_xyz"]), ("4", "$13.1M"))
        self.assertEqual(a["points_to_liq"], "262")
        c = f["stories"]["C"]
        self.assertEqual([l["ticker"] for l in c["legs"]], ["DRAM", "SKHX"])
        self.assertEqual(c["legs"][0]["price_since_entry"], "-33.8%")
        self.assertEqual(c["themes"]["memory chips"], {"tickers": ["DRAM", "SKHX"], "position_usd": "$11.0M", "open_pnl": "-$4.4M"})
        self.assertNotIn("_size", f["moments_today"][0]["book_row"])
        for s in ("$70.3M", "6,834", "48.7x", "$1.8M", "60.25"):
            self.assertIn(s, f["allowed_numbers"])

    def test_intraday_dedupe_and_cap(self):
        f = brief.build_facts("intraday", SRC, {"days": {}}, "2026-12-14")
        self.assertEqual(f["new_moments"][0]["key"], "flip|perp:EWY|short")
        seen = {"days": {"2026-12-14": {"moments": ["flip|perp:EWY|short"]}}}
        self.assertEqual(brief.build_facts("intraday", SRC, seen, "2026-12-14")["new_moments"], [])
        self.assertEqual(len(brief.build_facts("intraday", SRC, seen, "2026-12-15")["new_moments"]), 1)
        full = {"days": {"2026-12-14": {"moments": ["a", "b", "c", "d"]}}}
        self.assertEqual(brief.build_facts("intraday", SRC, full, "2026-12-14")["new_moments"], [])


class MomentFilterTest(unittest.TestCase):
    def test_small_and_hedge_pairs_are_dropped(self):
        hedge = [{"kind": "whale", "key": "perp:SP500", "side": "short", "v": {"now": 0, "d1": 583_348, "addr": "2814…6187"}},
                 {"kind": "whale", "key": "perp:SPY", "side": "long", "v": {"now": 0, "d1": -582_195, "addr": "2814…6187"}}]
        small = {"kind": "against", "key": "perp:EWY", "side": "long", "v": {"ret": -10.7, "wallets": 1, "pd": 66_034}}
        signal = {"kind": "signal", "key": "perp:NVDA", "side": "long", "v": {"a": "NVDA", "net": 5}}
        self.assertEqual(brief.postable_moments(hedge + [small, signal, MOMENT]), [signal, MOMENT])


class LintTest(unittest.TestCase):
    def setUp(self):
        self.facts = brief.build_facts("preopen", SRC, {"days": {}}, "2026-12-14")

    def drafts(self, text, typ="A", humanizer="cut a closer", facts=("$SP500 long $12.9M, likvidace 6,834",)):
        return {"posts": [{"type": typ, "text": text}], "humanizer": humanizer, "facts": list(facts)}

    def test_note_facts_are_required_and_checked(self):
        p = brief.lint(self.drafts("One whale is long $12.9M of $SP500 on xyz.", facts=()), self.facts)
        self.assertTrue(any("facts is empty" in x for x in p))
        p = brief.lint(self.drafts("One whale is long $12.9M of $SP500 on xyz.", facts=("long $99.9M",)), self.facts)
        self.assertEqual(p, ["facts: number '$99.9M' is not in facts.json"])

    def test_clean_post_passes(self):
        t = ("One whale is long $12.9M of $SP500 on xyz.\nA 3.7% drop liquidates it at 6,834. Mark is 7,096 now.\n"
             "The $SP500 longs we track run 48.7x on average.")
        self.assertEqual(brief.lint(self.drafts(t), self.facts), [])

    def test_number_inside_a_ticker_name_passes(self):
        t = "One whale is long $12.9M of $SP500 (S&P 500 index) on xyz."
        self.assertEqual(brief.lint(self.drafts(t), self.facts), [])

    def test_invented_number_dash_and_phrase(self):
        p = brief.lint(self.drafts("One whale is long $13.5M of $SP500 — here's why. 24h"), self.facts)
        self.assertTrue(any("$13.5M" in x for x in p))
        self.assertTrue(any("dash" in x for x in p))
        self.assertTrue(any("here's" in x for x in p))
        self.assertFalse(any("'24'" in x for x in p))

    def test_board_without_pnl_and_humanizer_required(self):
        p = brief.lint(self.drafts("$NVDA 25 long, 11 short. Open PnL is red", typ="B", humanizer=""), self.facts)
        self.assertTrue(any("open PnL" in x for x in p))
        self.assertTrue(any("humanizer" in x for x in p))

    def test_link_and_hashtag(self):
        p = brief.lint(self.drafts("$NVDA 25 long #stocks dexiscan.com/go/x"), self.facts)
        self.assertTrue(any("hashtag" in x for x in p))
        self.assertTrue(any("link" in x for x in p))


class NoteTest(unittest.TestCase):
    def test_note(self):
        f = brief.build_facts("intraday", SRC, {"days": {}}, "2026-12-14")
        n = brief.note_text({"posts": [{"type": "FLOW", "text": "x"}], "humanizer": "nothing changed: checked closers",
                             "facts": ["$NVDA: 2 peněženky zavřely longy"], "checks": "stejná peněženka?"}, f)
        self.assertTrue(n.startswith("📋 Poznámka, nepostovat · TradFi brief během obchodování · 2026-12-14 · FLOW"))
        self.assertIn("Pod ní přijde 1 příspěvek na X", n)
        self.assertIn("• $NVDA: 2 peněženky zavřely longy", n)
        self.assertIn("Ověř: stejná peněženka?", n)
        self.assertIn("humanizer: nothing changed", n)


if __name__ == "__main__":
    unittest.main()
