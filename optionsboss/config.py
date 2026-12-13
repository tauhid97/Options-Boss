"""All the settings for Options Boss. Everything is PRACTICE - no real money."""

BRAND_NAME = "Options Boss"
TIMEZONE = "America/New_York"

STOCKS_FILE = "stocks.txt"
TICKETS_FILE = "data/tickets.csv"
COMMANDS_STATE_FILE = "data/commands_state.json"
NIGHT_STATE_FILE = "data/night_state.json"
REPORT_FILE = "docs/index.html"
MARKET_TICKER = "SPY"          # the whole market's mood; it can also get a ticket

# --- Timing (US/Eastern) ---
OPENING_RANGE_END = "10:00"    # the first 30 minutes set the "morning box"
SCAN_START = "10:15"           # look for tickets from here...
SCAN_END = "11:30"             # ...until here (once a day)
SELL_BY = "15:30"              # sell anything still open at 3:30 pm
NIGHT_REPORT_AFTER = "16:15"   # nightly report card

# --- How it picks (the "Morning Breakout" skill) ---
MIN_MOVE_PCT = 0.5             # stock must be up/down at least 0.5% from yesterday's close
MIN_RVOL = 1.0                 # and trading at least as busy as usual
MAX_BREAKOUT_TICKETS = 3       # Morning Breakout gives at most 3 tickets a day
MAX_PER_SKILL = 3              # each skill: at most 3 practice tickets a day (more practice = learns faster)
MAX_TICKETS_PER_DAY = 12       # all skills together: at most 12 practice tickets a day
FULL_TICKETS_PER_DAY = 4       # only the first 4 get the full Robinhood steps; the rest are short one-liners

# --- ⏩ Early Breakout (2026-12-12, Boss's "trade at market open" test): its OWN skill, PRACTICE only ---
# Same rules as Morning Breakout, but a smaller 15-minute box (9:30-9:45) and it looks from 10:00
# instead of 10:15. Past test (45 days, estimated prices): 18 tickets, won 67%, about +$1,690,
# vs Morning Breakout's 28 tickets, won 39%, +$328 on the same days. Few tickets - could be luck.
EARLY_ON = True
EARLY_NAME = "Early Breakout"
EARLY_BOX_END = "09:45"
EARLY_SCAN_START = "10:00"
EARLY_SCAN_END = "11:30"

# --- The day-trade bot's skills (Options Boss copies its daily picks) ---
PICKS_URL = "https://raw.githubusercontent.com/tauhid97/day-trade-picks/main/data/picks.csv"
COPY_FROM = "11:00"            # look for the day-trade bot's picks from here...
COPY_UNTIL = "13:00"           # ...until here
MAX_COPIED_PICKS = 15          # watch at most 15 of its picks a day (3 per skill, "live" ones first)
BUY_BY = "14:00"               # if a stock never reaches its buy price by 2 pm, skip it

# --- Which ticket (option) to choose ---
MIN_DAYS_LEFT = 2              # skip tickets ending today/tomorrow (they melt too fast)
MAX_DAYS_LEFT = 10
MAX_SPREAD_PCT = 10.0          # skip tickets where buy and sell prices are far apart
MIN_OPEN_INTEREST = 500        # only popular tickets
MAX_TICKET_COST = 1000         # skip tickets costing more than $1,000 for 1 contract

# --- Option safety skills ---
MAX_PRICEY = 1.8               # "Too pricey": skip if the ticket is priced for 1.8x more jumping than the stock really does
SKIP_EARNINGS = True           # "Earnings day": skip if the company reports earnings before the ticket ends

# --- When to sell ---
TARGET_PCT = 40                # sell when the ticket grows 40%
STOP_PCT = 25                  # sell if it shrinks 25%
FEE_PER_CONTRACT = 0.04        # Robinhood's small per-contract fees, each way (about)

# --- Rules learned from YouTube (2026-11-04). All OFF: on the 2-month past test none of them
# helped (each one lost the same or more per ticket). Switch one on (True / 1) to re-test it later. ---
TREND_FILTER = False           # "Truth line": Calls only above the 200-day average line, Puts only below
TREND_DAYS = 200
NO_TRADE_ZONE = False          # skip a breakout still stuck inside yesterday's high-low range
WAIT_FOR_RETEST = False        # wait for it to break out, come back to the box edge, and go again
RETEST_NEAR_PCT = 0.15         # "came back" = within 0.15% of the box edge
ITM_STEPS = 0                  # 1 = pick the strike one step "in the money" (melts slower, costs more)

# --- 🧑‍🏫 Coach: quick to bench, slow to trust (same idea as the day-trade bot, 2026-11-05) ---
# Score = R: 1R = what the stop would lose (25% of the ticket + fees). Looks at each skill's last 10 tickets.
COACH_LAST = 10
BENCH_AFTER = 3                # after just 3 tickets averaging below -0.10R -> 🪑 benched
BENCH_BELOW = -0.10            #   (benched tickets are still tracked, but sent as short one-liners, never first)
TRUST_AFTER = 5                # needs 5 tickets averaging above +0.10R -> ⭐ trusted (still PRACTICE!)
TRUST_ABOVE = 0.10

# --- 🧠 Pattern Notebook (2026-11-18): every ticket saves pattern notes; on Fridays the Coach looks for
# patterns that keep losing. A pattern only counts if the past ~2 months of prices show the same thing.
# The Coach only SUGGESTS a rule; Boss types /yes or /no in Telegram. Everything stays PRACTICE. ---
LEARN_DAY = 4                  # Friday (Monday = 0), after the report card
LEARN_MIN_TICKETS = 20         # finished tickets with notes before looking for any pattern
LEARN_MIN_GROUP = 8            # a pattern needs at least 8 live tickets
LEARN_WORSE_BY = 0.30          # ...that lost, and did at least 0.30R worse than all the other tickets
LEARN_PAST_MIN = 15            # ...and the same pattern needs 15+ past tickets that also lost
LEARNED_RULES_FILE = "data/learned_rules.json"
# ⏰ Daily buy-time learning (Boss's choice 2026-11-29): EVERY night, no /yes needed
LEARN_DAILY_ON = True
LEARN_KEEP_OPEN = 3            # never skip so many buy hours that fewer than 3 stay open
LEARN_HOURS = {"main": ["10", "11", "12", "13"],                     # Morning Breakout + copied picks
               "lottery": ["9", "10", "11", "12", "13", "14", "15"]}  # 🎰 judged on their own

# --- 🎰 Lottery Ticket (2026-11-29, Boss's idea): its OWN separate skill, PRACTICE only ---
# Every 15-minute check, 9:30 am-4 pm: 1 cheap SPY ticket ($5 or less) that ends THE SAME DAY,
# the same way SPY is moving, numbered #1, #2, ... Sell at 5x, otherwise ride to 3:45 pm (usually $0).
# 2-year past test (estimated prices): every buy time lost every year (all slots together about -$12,600).
# Kept apart: not in the main scoreboard total, the 12-a-day limit, or the Pattern Notebook.
LOTTERY_ON = True
LOTTERY_NAME = "Lottery Ticket"
LOTTERY_TICKER = "SPY"
LOTTERY_MAX_ASK = 0.05         # $0.05 a share = $5 for 1 contract
LOTTERY_TARGET_X = 5           # sell when it's worth 5x what we paid
LOTTERY_SELL_BY = "15:45"      # sell whatever is left at 3:45 pm (no safety sell: all-or-nothing)
LOTTERY_FROM = "09:30"         # buy a new lottery ticket at EVERY 15-minute check from 9:30 am...
LOTTERY_UNTIL = "16:00"        # ...until 4 pm (about 25 a day; Boss's choice 2026-11-29)
LOTTERY_SETTLE = "16:15"       # tickets bought after 3:45 ride to the 4 pm close, settled here
