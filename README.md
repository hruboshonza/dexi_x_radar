# dexi_x_radar

A reply radar for an X account. It watches a few accounts and your own mentions, then
sends reply drafts to your phone (Telegram), written in your voice by Claude. **You post
every reply yourself** from the X app. The radar never posts, likes or follows.

Built for [@DexiScan](https://x.com/DexiScan). Reply rules: [`PLAYBOOK.md`](PLAYBOOK.md).

> **Status:** phase 1. The service (`python -m dexi_x_radar serve`) and its MCP tools work.
> Drafts come from Claude Code on the owner's PC. `radar_poll.py` is the older one-shot
> script, kept for manual runs.

## How it works

```
             ┌──────────────── dexi_x_radar service ────────────────┐
X API ──────►│ poller (every 5 min)  → SQLite: cursor, queue,       │
             │                         drafts, sent replies, feedback│
             │ Telegram bot ─────────────────────────────────────────┼──► your phone
             │ MCP server (HTTP + token) ◄──────────────┐            │
             └──────────────────────────────────────────┼────────────┘
                                                        │
                        Claude (writes the drafts) ─────┘
                        • Claude Code on your PC (subscription), or
                        • a Claude app with the MCP connector, or
                        • later: a model inside the service (API key)
```

1. **Poll.** Every `POLL_INTERVAL_SECONDS` (default 300 s) the service reads the X API:
   new original posts from `watchlist.txt`, mentions of `X_OWN_HANDLE`, and your own new
   replies. It uses `since_id`, so each post is read (and paid for) once.
2. **Queue.** New posts go into the queue. Nothing is sent to your phone yet.
3. **Draft.** Claude takes pending posts (inside the service through the API, or over MCP),
   adds data (for DexiScan: x-brief and Whale Radar) and, for the insight reply, a web search,
   writes drafts per `PLAYBOOK.md` in your voice and saves them. Only then does the bot send
   one message, which pings: the author's post, with the drafts right under it (**A** data,
   **B** short human reaction, **🔎 N** insight with its source, **🌐 G** critique or macro).
   A post older than `LATE_AFTER_MINUTES` (60) arrives without a sound, marked ⏰ pozdě. A post
   Claude skips (meme, off-topic) never reaches your phone.
4. **You post.** **↩** opens X with the reply prefilled. **Copy** copies it.
   **Edit** takes your instruction and redrafts. **Skip** asks for a reason.
5. **Learn.** The radar sees what you actually posted and how it did (see *Feedback*).

## Ways to draft

A and B use the MCP server, a Claude session calls it. C needs no session: the service calls the Claude API itself.

### A. Local Claude with a subscription (default, phase 1)

Claude Code on your own machine, logged in with your Claude subscription, runs the
`/radar-draft` command from this repo (`.claude/commands/radar-draft.md`) in a loop:

```
/loop 10m /radar-draft
```

- No Anthropic API key and no per-token cost. It uses your subscription, which is meant
  for your own interactive use. That is why this mode runs on your PC rather than on a
  server.
- Drafts are written by the strongest model you have in Claude Code.
- Drafts only appear while that session is running. While it is off, nothing reaches
  your phone. Posts keep queueing, and those still undrafted after 6 h are dropped. A
  `/loop` expires after 7 days; start it again.

### B. MCP server from any Claude client (on demand)

The service is an MCP server, so any Claude client can use it as a tool. This includes
Claude Code anywhere, and Claude apps once the server is added as a custom connector
(public HTTPS needed). Ask in plain words:

- "show the radar queue"
- "redraft #12, shorter, end with a takeaway"
- "what did I post today and which drafts did I use?"
- "summarise this week's feedback and suggest PLAYBOOK changes"

This is how you work with the radar from a phone or a second machine, and how the weekly
playbook review happens.

### C. Drafts inside the service (Claude API)

Set `ANTHROPIC_API_KEY` and the service drafts by itself, with no PC and no loop. About a
minute after a post is queued (`DRAFT_CHECK_SECONDS`), `TRIAGE_MODEL` (Haiku) decides whether
it is worth a reply and whether a web search could add a fact. If so, `NOTE_MODEL` (Sonnet 5.6,
low effort, at most `NOTE_SEARCHES` searches) looks for one or two facts with sources for the
insight reply N. Then one call to `DRAFT_MODEL` (Sonnet 5.6 by default) with `PLAYBOOK.md`, your
voice skill (`prompts/voice/`), the humanizer skill (`prompts/humanizer/`), the x-brief, Whale
Radar for any wallet in the post, the research, its images, your latest own replies with their
reach, and the replies that got the most reach. The drafts go through the same
`radar_save_drafts` checks as in A and B; a rejected draft is rewritten up to twice. An edit or
a redraft you ask for in Telegram is picked up the same way, within a minute.

- Billed per token through the Anthropic API, separately from any subscription.
- `DRAFT_DAILY_BUDGET_USD` (default 5) stops drafting for the day; the bot tells you once. It
  counts tokens and web searches ($10 per 1,000) together.
- Stop the local `/loop` while this runs, or both will draft the same posts.
- `prompts/humanizer/` is a copy of the humanizer skill (MIT). Update it when the skill changes.
- `prompts/voice/` is a copy of your `rudejohn-x-voice` skill. After you change the skill, run
  `python -m dexi_x_radar sync-voice` on your PC, commit and deploy. The test suite fails on your
  PC while the copy is out of date.

### Quiet hours

From `QUIET_HOURS` (default `22-6`, local time in `TIMEZONE`, default `Europe/Prague`) the
service neither reads X nor drafts. The Telegram bot keeps answering. After the pause the
watched accounts are read from 06:00 on, so posts from the night are never read or paid for;
mentions and your own replies are read from where they stopped. `QUIET_HOURS=off` turns it off.

## What the radar remembers

All in its own SQLite file (`DB_PATH`). It never connects to any other database.

1. **Where it stopped.** The last post id per source, so a restart neither re-reads nor
   re-pays.
2. **The draft queue.** A Telegram button carries only a short id, so the text lives
   here. MCP reads the queue from here too.
3. **Your feedback.** What you posted, which draft it came from, what you changed, and
   how it did.
4. **What was already sent to you.** The same post never reaches your phone twice.

## How it knows what you posted

Tapping ↩ only opens X; it does not prove you posted. So the poller also reads your own
latest posts every cycle (cheap "owned reads"):

- A reply whose `replied_to` is a queued post marks that post **sent** and stores your
  final text. This works whether you used ↩, Copy or typed the reply yourself.
- The final text is compared with each draft:
  - **used A / B / C** when it matches closely,
  - **merged** when it combines drafts,
  - **own** when it matches none.
  The diff (what you added or cut) is stored.
- A post with drafts stays on your phone until you delete it (🗑, with a confirmation),
  so you can come back to old drafts and give feedback. Only a post that never got
  drafts becomes **ignored** after 6 h.

## Feedback

| Signal | Source | Tells us |
|---|---|---|
| Which draft, what you changed | your posted reply vs the drafts | voice, by example: replies you edited go with every `radar_pending` |
| Skip + reason (off-topic / weak data / tone / too late) | Telegram button | triage and watchlist |
| Edit instructions ("shorter", "add a takeaway") | Telegram reply | recurring fixes |
| Ideal wording (💡: how the reply should have sounded, posted or not) | Telegram reply | voice, by example: the latest ones go with every `radar_pending` |
| Delete (🗑) without a reply | Telegram button | what was not worth answering |
| Likes, replies, impressions after 24 h; did the author answer | X API, one read per reply | what actually works |

Once a week Claude reads the feedback over MCP and proposes concrete `PLAYBOOK.md`
changes as a diff. You approve them, and they are committed. Accounts that are always
skipped get proposed for removal from the watchlist.

## Setup

### 1. X API

1. Sign in at [console.x.com](https://console.x.com) **as the account you reply from**,
   so that reading its own mentions and replies counts as cheap owned reads.
2. Create an app and buy a few dollars of pay-per-use credit.
3. Copy the app's **Bearer Token** into `X_BEARER_TOKEN`. It is shown only once.

### 2. Telegram

1. In Telegram: [@BotFather](https://t.me/BotFather) → `/newbot` → token into
   `TELEGRAM_BOT_TOKEN`. Keep it secret. If it leaks, use `/revoke` and paste the new one.
2. Send `/start` to your bot.
3. Run `python -m dexi_x_radar chat-id` and put the number into `TELEGRAM_CHAT_ID`. The
   bot answers only this chat.

### 3. `.env`

```bash
cp .env.example .env     # then fill it in
```

| Variable | Required | What |
|---|---|---|
| `X_BEARER_TOKEN` | yes | X API app-only token |
| `X_OWN_HANDLE` | yes | your account, without @ |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | yes | the bot and your chat with it |
| `MCP_TOKEN` | yes | shared secret for the MCP server |
| `MCP_PATH` | no (`/mcp`) | URL path of the MCP server (see *Troubleshooting*) |
| `LOOKBACK_HOURS` | no (2) | how far back the very first poll reads |
| `RADAR_URL` | bridge only | full MCP URL of the deployed radar, e.g. `https://<host>/mcp` |
| `POLL_INTERVAL_SECONDS` | no (300) | how often to read X |
| `MAX_POSTS_PER_POLL` | no (40) | cost guard per source per poll |
| `WATCHLIST_FILE` | no (`watchlist.txt`) | accounts to watch |
| `DB_PATH` | no (`data/radar.db`) | the SQLite file |
| `PORT` | no (8080) | HTTP port (Railway sets it) |
| `DEXISCAN_BASE_URL`, `X_BRIEF_KEY`, `API_READ_KEY` | no | DexiScan data for drafts (read-only keys) |
| `QUIET_HOURS`, `TIMEZONE` | no (`22-6`, `Europe/Prague`) | no polling and no drafting in these hours; `off` disables |
| `ANTHROPIC_API_KEY` | no | drafts inside the service (mode C) |
| `DRAFT_MODEL`, `TRIAGE_MODEL` | no (`claude-sonnet-5-6`, `claude-haiku-5-5`) | models for mode C |
| `DRAFT_EFFORT` | no (`medium`) | effort of the drafting call |
| `DRAFT_DAILY_BUDGET_USD` | no (5) | mode C stops for the day at this spend |
| `DRAFT_CHECK_SECONDS` | no (60) | how often mode C looks for pending posts |
| `HUMANIZER_FILE` | no (`prompts/humanizer/SKILL.md`) | the humanizer skill mode C checks with |
| `VOICE_FILE` | no (`prompts/voice/SKILL.md`) | the voice skill mode C writes in |
| `NOTE_MODEL` | no (`claude-sonnet-5-6`) | web research for the insight reply N; `off` disables it |
| `NOTE_SEARCHES` | no (2) | web searches per post at most |
| `LATE_AFTER_MINUTES` | no (60) | older posts reach the phone silently, marked late |
| `VOICE_SKILL_SOURCE` | no | `sync-voice` only: the skill file, when it isn't under `~/.claude/skills/synced` |

### 4. Run it

**Locally:** everything on your PC; MCP at `http://localhost:8080/mcp`.

```bash
pip install -r requirements.txt
python -m dexi_x_radar chat-id     # once, after /start to the bot (service stopped)
python -m dexi_x_radar poll-once   # one poll cycle, prints what it did and cost
python -m dexi_x_radar serve       # the service: poller + bot + MCP
python -m dexi_x_radar status      # queue counts
python -m dexi_x_radar sync-voice  # refresh prompts/voice/ from your rudejohn-x-voice skill
```

Run **one instance at a time**. Telegram lets only one process read the bot's updates, and
each instance keeps its own cursors, so two instances would also read and pay twice.

**On Railway:** the poller and bot run even when your PC is off.

1. New Railway project, then a service from this repository. No database plugin is needed.
2. Add a **volume** mounted at `/data` and set `DB_PATH=/data/radar.db`.
3. Set the variables from `.env` and generate a public domain for the service.

### 5. Connect Claude Code

Directly over HTTP:

```bash
claude mcp add --transport http dexi-x-radar https://<your-host>/mcp \
  --header "Authorization: Bearer <MCP_TOKEN>"
```

Or through the **stdio bridge**. Use this one if an antivirus breaks MCP traffic (see
*Troubleshooting*). Claude Code then talks to a local Python process, which calls the radar
over HTTPS. Set `RADAR_URL` and `MCP_TOKEN` in `.env`; the token then stays out of the
Claude config.

```bash
claude mcp add dexi-x-radar -s local -e PYTHONPATH=<repo> -- <repo>/.venv/Scripts/python.exe -m dexi_x_radar bridge
```

Then start the loop from *A* above in a Claude Code session in this folder.

## Troubleshooting

**MCP calls fail with "peer unexpectedly closed connection" or `InvalidHTTPResponse` while
`/health` works.** Some antivirus web filters inspect MCP traffic and cut the response off.
They act on requests whose path ends in `/mcp` or that carry the `mcp-protocol-version`
header, over HTTP and, for some programs, over HTTPS too.

Seen on a Windows PC running Norton. There, curl and Claude Code got broken responses even
over HTTPS. With the protocol header, even Python's client had the responses to write tools
(`radar_skip`, `radar_save_drafts`) held back, while read tools passed. The server had
already answered and saved. The bridge therefore speaks plain JSON-RPC to the radar without
that header (the server is stateless and does not need it). Fixes:
- connect Claude Code through the **stdio bridge** (above), and
- serve MCP under another path (`MCP_PATH=/radar`) for local plain-HTTP use, or
- add an exception in the antivirus.

## Cost

| Item | Roughly |
|---|---|
| X API reads | $0.005 per post from the watchlist; owned reads $0.001. About $15-45/month for 20-30 accounts, depending on how much they post |
| Telegram | free |
| Drafts, mode A or B | included in your Claude subscription |
| Drafts, inside the service | Anthropic API per token: about $0.10 a drafted post on Sonnet, double on Opus (estimate from the 5.5 models, same token prices); capped by `DRAFT_DAILY_BUDGET_USD` |
| Railway (optional) | one small container and a 1 GB volume |

## Safety

- The radar never posts. Replies go out only when you press Post in X (X restricts API
  replies and AI reply bots anyway).
- The bot ignores every chat except `TELEGRAM_CHAT_ID`.
- The MCP server requires `MCP_TOKEN`.
- DexiScan keys are read-only.
- No cookies, no scraping: X data comes only from the official API.

## Files

| Path | What |
|---|---|
| `PLAYBOOK.md` | reply rules, grown from your feedback |
| `prompts/humanizer/` | copy of the humanizer skill for drafts inside the service |
| `prompts/voice/` | copy of the owner's voice skill (`sync-voice` refreshes it) |
| `watchlist.txt` | accounts to watch |
| `radar_poll.py` | phase-0 poller (one run, writes `inbox/`) |
| `drafts/` | early rounds, kept as playbook evidence |
