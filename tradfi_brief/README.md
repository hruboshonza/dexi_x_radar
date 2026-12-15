# TradFi brief (cloud scheduled task)

X post drafts about the stock and commodity whales (Hyperliquid xyz + Lighter), written by Claude on the owner's
subscription in a Claude Code cloud session, delivered to Telegram through @DexiScanBriefBot. Runs with the PC
off. Nothing here is part of the radar service image (the Dockerfile copies `dexi_x_radar/` and `prompts/` only).

| When (New York time, US trading days) | Post | Data |
|---|---|---|
| the run between 08:00 and 09:29 | one TAKE (market read) + at most one STORY | `/api/dashboard` markets, `/api/xyz/positions/assets?venue=all`, `/api/x-brief/xyz`, `/api/x-brief` |
| every run 09:30 to 16:00 | FLOW, only for a Dashboard moment not sent today (at least $250k, no hedge pairs), at most 4 a day | `/api/dashboard` moments (stocks), the stock book |

Files: `PROMPT.md` (what the task does), `STYLE.md` (how the posts read, owner 2026-12-15), `brief.py` (time, data,
number check, Telegram, state), `out/` (per run, not committed). State: branch `claude/tradfi-brief-state`,
one file `sent.json` (last 7 days of sent moments), written by `brief.py send`.

## Owner setup (once)

1. **Web on master**: in the monorepo `dexi_scan_app` (folder `hyperliquid_whales/`), development
   already has the old repo's #281 (`X_BRIEF_KEY_REMOTE`) and #300 (the key also reads
   `/api/dashboard` and `/api/xyz/positions/assets`); they ship with the next master release. Railway `paper-portfolio-web` production: set
   `X_BRIEF_KEY_REMOTE` to a new random value of at least 24 characters (`openssl rand -hex 24`).
2. **This folder on master** of `dexi_x_radar` (the task clones the default branch).
3. **Cloud environment** (claude.ai/code, Environments, new environment "tradfi-brief"):
   - Network access: Custom, keep the defaults, add `dexiscan.com` and `api.telegram.org`.
   - Environment variables:
     `DEXISCAN_REMOTE_KEY` = the value of `X_BRIEF_KEY_REMOTE`,
     `TELEGRAM_BOT_TOKEN` = @DexiScanBriefBot's token, `TELEGRAM_CHAT_ID` = the chat the old brief used.
4. **Scheduled task** (claude.ai/code/routines, or `/schedule` in Claude Code): repository
   `hruboshonza/dexi_x_radar`, environment "tradfi-brief", prompt `Follow tradfi_brief/PROMPT.md.`, schedule
   every hour at :30 from 13:30 to 22:30 Prague time, Monday to Friday. The script decides from New York
   time what each run does, so the US and EU daylight-saving switch needs no change. Allow pushes to
   `claude/` branches (the default) so the state can be saved.
5. **Test run** ("Run now" on the task): outside US hours it stops with "outside 08:00-16:00 New York". To see a
   real draft at any time, add `TRADFI_BRIEF_MODE=preopen` to the environment for one run, then remove it.
   The pre-open sends once per day, so a forced run on a trading day uses up that day's board.

Revoke: unset `X_BRIEF_KEY_REMOTE` on Railway (the web stops answering the task), or pause the task.

## Local check

```bash
python -m unittest tests.test_tradfi_brief
TRADFI_BRIEF_MODE=preopen TRADFI_BRIEF_DRY=1 python tradfi_brief/brief.py send tradfi_brief/out/drafts.json
```
