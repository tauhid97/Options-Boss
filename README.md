# Options Boss: Boss's practice options bot

## The big idea (explained like you're 5)

An **option** is a ticket that bets a stock goes **up** (a **Call**) or **down** (a **Put**) before
a certain day. Tickets are cheap, but they can drop to **$0** fast.

Options Boss has three ways to find tickets:

1. **Morning Breakout** (its own skill, ~10:30 am New York time): if a big, busy stock (SPY, QQQ,
   Apple, Tesla...) breaks out of its "morning box" (the first 30 minutes) with lots of people
   trading it, and the whole market is going the same way, it sends a **Call** (going up) or a
   **Put** (going down). At most 3 a day.
2. **Day-trade skills** (~11:30 am): it copies the picks of Boss's day-trade bot (all of its skills,
   and any new ones it learns). It **waits** until the stock reaches the pick's buy price, then sends
   a **Call** ticket. If the stock never gets there by 2 pm, it skips it.
3. **⏩ Early Breakout** (its own test skill since 2026-12-12, ~10:00 am): the same rules as Morning
   Breakout, but a smaller **15-minute** box (9:30-9:45), so it can pick 15 minutes sooner. Past test
   (45 days, estimated prices): 18 tickets, won 67%, vs Morning Breakout 28 tickets, won 39%. Few
   tickets, so it could be luck: live practice decides. Off switch: `EARLY_ON` in `config.py`.

At most **12 practice tickets a day** in total (3 per skill). The first 4 come with the exact buttons to tap in Robinhood.

### The option safety skills (every ticket must pass all 4)

| Skill | What it does |
|---|---|
| 🎯 Right ticket | Soonest end date 2-10 days away, strike price closest to the stock price |
| 👥 Busy enough | Only popular tickets with a small gap between the buy and sell price, under $1,000 |
| 🚫 Too pricey | Skips tickets priced for much bigger jumps than the stock really makes |
| 📅 Earnings day | Skips it if the company reports earnings before the ticket ends |

And the **🧑‍🏫 Coach** keeps a separate score for every skill (in the night report, on the page,
and with `/skills`).

### Learning faster (added 2026-11-05, same idea as the day-trade bot)

- **More practice:** each skill can make up to **3 tickets a day**, up to **12 a day** in total.
- **Telegram stays readable:** only the first **4** tickets come with the full Robinhood steps.
  The extra ones are **short one-liners** (⚡ Extra practice ...).
- **Quick to bench, slow to trust** (the Coach looks at each skill's last 10 tickets):
  - 🪑 **Benched:** after just **3** tickets that lost on average. It keeps practicing, but only as one-liners, last in line.
  - ⭐ **Trusted:** needs **5** tickets that won on average. Its tickets go first in line.
  - 🌱 **Learning:** everyone else.
- Trusted still means **PRACTICE**. Real money needs 2-3 months of good live results first.

**It never trades. It never uses real money.** Everything is PRACTICE: follow the steps, but
**stop at Review, don't swipe up.** We watch 2-3 months of live results before even thinking
about real money.

### 🧠 Pattern Notebook (added 2026-11-18)

Every ticket now saves a few **pattern notes** when it's bought: the time of day, Call or Put, whether
the whole market (SPY) was going our way, how far the stock had already moved, whether it opened with
a jump, how busy it was, and how much the ticket cost. (Older tickets get their notes filled in from
Yahoo's 5-minute prices, which go back about 60 days.)

**Every Friday after the report card** the Coach sends **🧠 What I learned this week**:
- It waits until there are **20 finished tickets** with notes.
- A pattern only counts with **8+ tickets** that lost, and did at least **0.30R worse** than the others.
- **One week can be luck**, so the same pattern must also lose on the **past ~2 months of prices**
  (estimated ticket prices, 15+ past tickets). If it doesn't, the Coach says "may be luck" and adds no rule.
- The Coach only **suggests** a rule. Boss types **/yes** or **/no**. `/rules` shows the learned rules,
  `/forget` undoes the newest one. A rule Boss said no to is never asked again.
- A learned rule skips matching tickets (they show as "🧠 learned rule: ..."). Everything stays **PRACTICE**.

Settings are in `optionsboss/config.py` (`LEARN_...`), and rules Boss said yes to are saved in `data/learned_rules.json`.

### ⏰ Best time to buy - learns EVERY night by itself (added 2026-11-29)

Every night after the report card the bot sends **⏰ Best time to buy**: its best and worst buy hour.
If one hour keeps losing (8+ finished tickets, below 0, and 0.30R+ worse than the hours it still buys at)
**and** the last ~2 months of past prices lost at that hour too, it **skips that hour from the next day on**,
with no /yes needed. Boss can type **/forget** to undo it (then it never learns that one again).
When the past prices stop losing at a skipped hour, it buys there again by itself.
Safety brakes: at most 1 new rule a night, and at least 3 buy hours always stay open.
🎰 Lottery tickets are judged on their own (their past check uses SPY + Yahoo's free VIX1D). Still **PRACTICE**.

**New skills tested on 2 years of hourly prices (2026-11-18), none added:** Gap & Go, Later breakout,
Strong vs a red market, Trend-day dip, Lunch breakout, Index first-hour trend. Each one did better than
random tickets, but all still lost money on estimated prices (buying same-day options fights the
daily price melt and the buy/sell gap).

### Lessons from YouTube (tested 2026-11-04)

We watched 9 popular options videos and tested their rules on the last 2 months (estimated prices).
None of them helped, so they are all **switched off** in `optionsboss/config.py`. We can re-test them
later, when there's more data:

| Rule | Setting | Past test |
|---|---|---|
| 📏 Trend line: Calls only above the 200-day average, Puts only below | `TREND_FILTER` | Lost more per ticket |
| 🚧 No trading zone: skip if still inside yesterday's high-low range | `NO_TRADE_ZONE` | Lost more per ticket |
| 🔁 Don't chase: wait for the come-back to the box edge | `WAIT_FOR_RETEST` | Lost more per ticket |
| 💪 Strike one step "in the money" | `ITM_STEPS` | Mixed, no clear help |

Good lessons the bot **already** follows: no cheap "lottery" tickets, skip earnings, small price gaps,
same small size every time, and lots of practice tickets before any real money.

## What you'll get on Telegram (from your "Options Boss" bot)

| When | Message |
|---|---|
| ~10:00 am ET | ⏩ Early Breakout tickets [PRACTICE] (or "none right now") |
| ~10:30 am ET | 🌞 Morning Breakout tickets (or "none right now") with the Robinhood steps |
| ~11:30 am ET | 👀 The day-trade bot's picks I'm watching (don't buy yet!) |
| When a pick reaches its price | 🚨 "reached its buy price!" + a Call ticket with the Robinhood steps |
| A ticket is sold | 🔔 "AAPL Call reached the win price 🎉 ... We won $84" |
| ~4:15 pm ET | 🌙 Report card + scoreboard + Coach |

**You can ask the bot things** (it answers within about 15 minutes, on market days): `/status`,
`/tickets` (still open or waiting), `/scoreboard`, `/skills` (the Coach). It only answers you.

## The fair rules

1. We "buy" at the **ask** price (the higher one), and "sell" at the **bid** (the lower one).
2. Robinhood's small per-contract fees are taken off.
3. Sell at **+40%** (win), **-25%** (stop), or at **3:30 pm** no matter what.
4. Prices are checked every ~15 minutes and come from Yahoo (about 15 minutes late).

## Files

| File | What it is |
|---|---|
| `stocks.txt` | The stocks it looks at. Add or remove freely. |
| `optionsboss/skill.py` | The Morning Breakout skill (when to pick). |
| `optionsboss/copycat.py` | Copies the day-trade bot's picks and waits for their buy price. |
| `optionsboss/ticket.py` | Chooses the exact ticket (date + strike price) and runs the safety skills. |
| `optionsboss/plain.py` | Every message, in plain words. |
| `optionsboss/config.py` | All the settings. |
| `data/tickets.csv` | Every practice ticket and how it ended (the bot writes this). |
| `docs/index.html` | The scoreboard page (the bot writes this). |

## Costs

**Free**, as long as this GitHub project is **public**. (A private project would use up GitHub's
free minutes and could start charging.)

## Commands (Actions tab, then "Options Boss", then "Run workflow")

- `hello`: sends a test message to your Telegram
- `backtest`: practice on the last ~2 months, for both ways (ticket prices are estimated)
- `scoreboard`: sends the scoreboard right now
- `run`: one normal check

## Not financial advice

This is a learning tool. Options are the riskiest kind of trade, and most short-term option
buyers lose money.
