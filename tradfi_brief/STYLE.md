# TradFi brief: what the owner approved (2026-12-14)

Read this after `prompts/voice/SKILL.md` (his voice) and `prompts/humanizer/SKILL.md` (AI tells). Where they
disagree, this file wins for TradFi posts. The examples are the shapes he signed off. Their numbers are from
2026-12-14 and are never reused: every number in a post comes from today's `out/facts.json`.

## Rules for every post

- English, for @DexiScan on X. Hook on line 1, and the first two lines carry the whole point.
- Every number is a string from `facts.json` `allowed_numbers`, printed exactly (same rounding, same unit).
  `brief.py lint` refuses anything else. Counts of wallets and dollars side by side where both exist.
- Tickers as uppercase cashtags. Say what a ticker is only when `meaning` in the facts gives it, and only the
  first time: "$SKHX (SK hynix)". Without `meaning` (for example $ANT, $SPCX) it is the cashtag alone.
- Say where the data is from when it matters: "on xyz" (Hyperliquid xyz), "on Hyperliquid and Lighter".
- No em or en dashes, no hashtags, no links (a link goes in a reply he writes), at most one emoji.
- The post ends with punctuation, on the last fact. No moral, no summary, no forecast, no "we'll check",
  no "we'll see", no two-sided kicker.
- Psychological hooks are allowed and wanted: stakes (a liquidation price, a big number), specificity (one
  wallet, one price), a real question the reader can answer for himself (A4). Every hook pays off in line 2
  with a number. No bait, no threat ("if it breaks X they get wrecked").
- Never tell anyone to buy or sell.

## B: pre-open board (every US trading day, about an hour before the open)

Bias line first (dollars, the % and 24h ago), then one row per ticker: wallets long and short, the dollar side,
leverage only when it is the story. Adds in the last 24h with the price move as the last rows.
**No open PnL, no "under water", no losing totals** on the board (owner: it does not read well).

> Whales on xyz go into the US open $70.8M net long. 54% long-biased, 56% 24h ago.
>
> $NVDA 20 long, 2 short. $27.1M long
> $SP500 4 long, 2 short. $13.1M long at 48.7x
> $GOOGL 10 long, 2 short. $9.5M long
> $ANT 10 short, 2 long. $9.6M short
> $EWY 2 wallets added $2.2M of shorts in 24h, price -2.3%
> $CL 2 wallets added $387k of longs, price +1.1%

The board in the facts now covers Hyperliquid xyz and Lighter together (`board`, `bias`), so the opening line
says "on Hyperliquid and Lighter" (or "the whales we track"), not "on xyz". Adds are HL xyz only
(`adds_24h_hl_xyz`): say "on xyz" there. Pick the 4 to 6 rows with the most money or the clearest one-sidedness.

## A: one position near liquidation (pre-open, a story variant)

From `stories.A`. Two shapes he liked, write both when the facts allow it:

A1, straight:
> One whale is long $12.9M of $SP500 on xyz.
> A 3.8% drop liquidates it at 6,842. Mark is 7,114 now.
> The $SP500 longs we track are heavily levered, 48.7x on average.

(His wording for the liquidation line: "A 3.8% price drop will liquidate the position at 6,842. Mark now is
7,114." Keep the drop first, then the price, then the mark.)

"4 whales" and "$13.1M" in A4 are `wallets_same_side_hl_xyz` and `same_side_usd_hl_xyz` (HL xyz only, so "on xyz").

A4, question hook:
> Would you hold 48x on an index into the US open?
> 4 whales on xyz do. $13.1M long $SP500, and the biggest $12.9M position liquidates at 6,842.
> Price is 7,114.

## C: one wallet's story (pre-open, a story variant)

From `stories.C`: one wallet, several stock legs, each with entry, now and open PnL (open PnL is fine here, it is
the story). Hook on the theme of the legs when the legs share one and `meaning` confirms it (his favourite was
the memory-chip hook: $DRAM, $SKHX, $MU). A crypto leg of the same wallet goes last, only when
`crypto_legs_same_wallet` has it.

> One whale has $15.6M riding on memory chips and $7.1M short crypto.
> Long $DRAM from 60.25, now 40.05. -$3.35M.
> Long $SKHX (SK hynix) from 1,104.6, now 906.0. -$976k.
> Long $MU from 752.6, now 758.3. +$34k.

Alternative opener: "$15.6M on memory chips, -$4.3M open." **No closing line after the last leg** (the old
"We'll check both sides in tomorrow's brief" read as AI). A theme total ("$15.6M on memory chips") comes only
from `stories.C.themes` (verified tickers); without a theme, lead with the biggest leg. A leg without `meaning`
stays a bare cashtag and never joins a theme.

## D: intraday, when a new Dashboard moment appears

From `new_moments[0]`: the same moment the Dashboard shows (`dashboard_head`, `dashboard_sub` are the site's
own words, rewrite them in his voice), with the ticker's book row for context. 2 to 3 lines.

> 2 wallets shorted $2.2M of $EWY in the last 24h, price -2.3%.
> Next biggest add on xyz today is $CL, $387k of new longs.

> $NVDA: 20 whales long, 2 short, $27.1M.

Set `moment_key` on the post to the moment's `key`, so the next run does not post it again.
