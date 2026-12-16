# TradFi brief: how these posts read (owner, 2026-12-15)

Read this after `prompts/voice/SKILL.md` (his voice) and `prompts/humanizer/SKILL.md` (AI tells). Where they
disagree, this file wins for TradFi posts. Numbers in the examples are from the day they were written and are
never reused: every number in a post comes from today's `out/facts.json`.

## What a post is

A read of the market from DexiScan's data, the way a trader tells a friend what he sees. Not a report.

His verdict on the first drafts (tables of tickers, wallet counts and dollars on every line): "data hezky, ale
uživatele to nechytne". This is the post he wrote himself the same day, and the target:

> Some bullish bias for the stock market from last week, measured from Hyperliquid xyz. The majority of longs
> went to $NVDA long positions. And as we look, last 24h were longed also $XYZ100, $SKHX, $SP500, $SNDK and $ANT.
>
> On Dexi, we prioritize measurement for stocks and commodities for now. Crypto is in good shape if we're
> speaking about our data and success rate. Price action is something totally different .)

What makes it work:
- Line 1 is a take: where the whales lean and since when. The data is the proof behind it, not the post.
- One or two numbers in the whole post. Tickers can come as a plain list.
- It sounds like him: loose, a bit rough, a light joke.

## Rules

- One idea per post. Line 1 is the read, lines 2-3 the proof (one or two numbers, the tickers). At most two
  dollar figures and one percentage per post; more numbers turn it back into a report.
- The read must follow from the facts. `market_read` gives you the material:
  - `week_bias` and `bias` (now vs 24h ago): which way the book leans and whether it moved.
  - `week_flows` / `day_flows`: where the money went. `read` says when the flow went against the price
    ("buying into a falling price" = dip buying) or with it. `mostly` says when a "long" flow is really shorts
    covering, or a "short" flow is longs closing. Never claim dip buying, profit taking or capitulation that
    these fields do not show.
  - `adds_24h`: the plain list of what they added in 24h and on which side. A short add is a short: never list
    it among the longs.
- His own read in first person is fine when the data carries it: "I read it as dip buying", "Looks like they
  trust $NVDA more than the chart does". Never his trades or positions, never a forecast, never buy or sell advice.
  Never a line about DexiScan's plans or priorities: that line is his, he adds it himself.
- Say where it is measured once: "on Hyperliquid xyz" for `market_read` and the stories, "on Hyperliquid and
  Lighter" for `bias` and `board`.
- Tickers as uppercase cashtags. Name what a ticker is only from `meaning`, once: "$SKHX (SK hynix)".
- No em or en dashes, no hashtags, no links, at most one emoji (his: ":)", ".)", 😄, 🙂).
- Endings: the last fact, a light joke that is true, or a real question the reader can answer. Never a moral, a
  summary, a forecast, "we'll see" or a two-sided kicker.
- No open PnL of the whole book, no "everyone is under water" (owner 2026-12-14). One wallet's PnL in a story is
  fine, it is the story.
- Hooks: weigh at least two hook types from the voice skill. What works: a take with a direction ("Whales keep
  buying the $NVDA dip"), a contrast the data shows ("$NVDA -7.2% this week. Whales added $6.3M of longs"),
  something absurd that is true ("16 wallets short $ANT. The only long holds $30 :)"), stakes (a liquidation
  price), identity ("If you're long $NVDA here..."). The hook pays off in line 2.

## Pre-open: one TAKE, and at most one STORY

**TAKE** (always, type `TAKE`): the day's read from `market_read` + `bias`. Lead with the strongest angle,
usually the flow that goes against the price, or the bias moving over the week. A second angle may follow in
the same post when it is a flow against the price too, or something absurd that is true; then the post may run
past 280 characters, and the first two lines still carry the main read.

Approved by the owner (2026-12-15, "tohle je dobrý, něco takového"):

> Whales keep buying the $NVDA dip on Hyperliquid xyz.
> $NVDA is -7.2% this week and they added $6.3M of longs.
> Last 24h more of the same, plus new longs on $XYZ100 and $SNDK and fresh shorts on $ANT.
> $ANT ran 11.7% this week and whales shorted into it. $730k of new shorts on Hyperliquid xyz.
> 16 wallets are short now with $10.9M. The only long holds $30 :)

Why it works: line 1 is a take with a direction ("keep buying the dip"), line 2 proves it with the price and the
money, line 3 lists the rest of the day plainly, and the $ANT angle ends on a true joke. Each claim is in the
facts: "keep" holds because the 7d and the 24h flow on $NVDA both went into a falling price.

Approved and posted by the owner on his account (2026-12-16). The cloud draft that day was a report again: three
numbers in a row (a dollar figure and the book going 61% to 47%), a line with no fact ("A few wallets still
added..."), and a STORY line nobody could confirm. This is what he posted instead:

> Whales are getting out of $NVDA on Hyperliquid xyz.
> $21.8M of longs closed in 24h, almost no new shorts.
> The $ANT pump keeps getting shorted. 15 wallets short, the 2 longs hold $34k between them :)

Why it works: one read per angle, one or two numbers each, every line carries a fact, the $ANT joke is true.

Rules that came out of it:
- Each angle carries at most two numbers. The bias move goes into the post only when it is the angle itself.
- Every line has a fact (a number, a ticker with what was done, a count). A line that only says "some wallets
  did something too" goes.
- A post never carries a claim you could not confirm from facts.json, with or without a check in the note.

Another shape for a quieter day:

> Still a bullish lean on stocks. 58% long on Hyperliquid xyz, it was 61% a week ago.
> Most of the money keeps going into $NVDA longs.
> Overnight they added $XYZ100 and $SNDK longs and more $ANT shorts.

**STORY** (only when it is strong, type `STORY`): one position or one wallet told as a moment.
- From `stories.A`, when `drop_to_liq` is under 5%: stakes first.
  > 6,751. That's where a $13.4M $SP500 long on Hyperliquid xyz gets liquidated.
  > Mark is 6,927, 176 points away. At 49.5x.
- From `stories.C`, when a theme or a leg moved hard (`price_since_entry`): pain or conviction, told plainly.
  > A whale went 20x long a memory chip ETF at 60.25. It trades at 39.09 now.
  > -$3.5M on $DRAM (Roundhill Memory ETF), and the wallet still holds $36.7M of stocks.

  No closing line after the story.

  A STORY uses only the fields of its own `stories` entry. Never join it with a dashboard moment or another
  wallet's numbers: `stories.A` carries no wallet address, so "the wallet added $2.4M" cannot be confirmed and
  stays out (2026-12-16).

If nothing in `stories` clears that bar, send only the TAKE. One good post beats four average ones.

## Intraday: FLOW, only when it changes the read

From `new_moments[0]` (already filtered: at least $250k, no hedge pairs). Type `FLOW`, `moment_key` set to the
moment's `key`. Two lines: what happened, and where the book stands (`book_row`).

> One wallet flipped $XYZ100 from $163k short to $1.1M long in a day.
> 7 whales are long it now, 4 short. The money is on the long side, $4.5M.
