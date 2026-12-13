"""The daily routine: morning scan -> watch the tickets -> sell -> nightly report card."""
import json
import os

import pandas as pd

from . import config as C
from . import coach, copycat, data, learn, lottery, plain, skill, ticket
from .notify import send

COLS = ["date", "sent_at", "skill", "ticker", "side", "wait_type", "wait_price", "expiry", "strike", "symbol",
        "stock_price", "buy_price", "target", "stop", "reason", "status", "sell_price", "sold_at", "note", "style",
        "notes"]
FINISHED = ["target", "stop", "time"]
# other statuses: "waiting" (stock hasn't reached its buy price yet), "open" (bought, on paper),
# "skipped" (a safety skill said no), "missed" (never reached its buy price by 2 pm)


def now():
    return pd.Timestamp.now(tz=C.TIMEZONE)


def load_tickets():
    if os.path.exists(C.TICKETS_FILE):
        df = pd.read_csv(C.TICKETS_FILE, dtype={c: "object" for c in
                         ["status", "sold_at", "note", "skill", "wait_type", "symbol", "expiry", "sent_at", "style", "notes"]})
        df["skill"] = df["skill"].fillna(skill.NAME)
        return df
    return pd.DataFrame(columns=COLS)


def save_tickets(df):
    os.makedirs(os.path.dirname(C.TICKETS_FILE), exist_ok=True)
    for c in COLS:
        if c not in df:
            df[c] = None
    df[COLS].to_csv(C.TICKETS_FILE, index=False)


def scan(ts=None, force=False, name=skill.NAME, box_end=None, window=None, key="scanned"):
    """Once a day (10:15-11:30 ET): find setups, choose the tickets, send them to Boss.
    ⏩ early_scan() uses the same steps with its own name, a 15-minute box and its own once-a-day mark."""
    ts = (ts or now()).floor("min")
    hm = ts.strftime("%H:%M")
    window = window or (C.SCAN_START, C.SCAN_END)
    if not force and (ts.weekday() >= 5 or not (window[0] <= hm <= window[1])):
        print(f"{name}: outside the ticket window ({hm} ET).")
        return
    df = load_tickets()
    state = _state()
    if not force and state.get(key) == ts.strftime("%Y-%m-%d"):
        print(f"{name}: already looked for tickets today.")
        return
    market = data.intraday(data.load_stocks() + [C.MARKET_TICKER])
    if not market or max(b.index.max() for b in market.values()).normalize() != ts.normalize():
        print("No market data for today (holiday or data down).")
        return
    picked, short, rows = [], [], []
    grade = coach.grade(df[df["status"].isin(FINISHED)] if len(df) else df, name)
    trend = data.trend(list(market), ts) if C.TREND_FILTER else None
    for setup in skill.find(market, ts, trend, box_end):
        t, why = ticket.choose(setup, ts)
        base = {"date": ts.strftime("%Y-%m-%d"), "sent_at": ts.isoformat(), "skill": name,
                "ticker": setup["ticker"], "side": setup["side"], "reason": skill.reason(setup)}
        if t:
            base["notes"] = learn.notes(market.get(setup["ticker"]), market.get(C.MARKET_TICKER), setup["side"],
                                        ts, t["buy_price"])
            rule = learn.blocked(base["notes"])
            if rule:
                rows.append({**base, "status": "skipped", "note": learn.skip_note(rule)})
                continue
            full = grade != coach.BENCHED and len(picked) < C.FULL_TICKETS_PER_DAY
            if full:
                picked.append((t, base["reason"]))
            else:
                short.append((t, coach.BADGE[grade] if grade != coach.LEARNING else ""))
            rows.append({**base, "status": "open", "style": "full" if full else "short", **t})
        else:
            rows.append({**base, "status": "skipped", "note": ticket.WHY[why]})
    text = plain.morning(picked, ts, [r for r in rows if r["status"] == "skipped"], short, name)
    print(text)
    send(text)
    if rows:
        df = pd.concat([df, pd.DataFrame(rows)], ignore_index=True) if len(df) else pd.DataFrame(rows)
        save_tickets(df)
    state[key] = ts.strftime("%Y-%m-%d")
    _save_state(state)


def early_scan(ts=None):
    """⏩ Early Breakout (its own PRACTICE skill): once a day from 10:00 ET, a 15-minute morning box."""
    if C.EARLY_ON:
        scan(ts, name=C.EARLY_NAME, box_end=C.EARLY_BOX_END, window=(C.EARLY_SCAN_START, C.EARLY_SCAN_END),
             key="early_scanned")


def lottery_run(ts=None, get_dates=None, get_chain=None):
    """🎰 Every 15-minute check, 9:30 am-4 pm ET: pretend-buy one cheap SPY ticket ending today (its own skill)."""
    ts = (ts or now()).floor("min")
    hm, day = ts.strftime("%H:%M"), ts.strftime("%Y-%m-%d")
    if not C.LOTTERY_ON or ts.weekday() >= 5 or not (C.LOTTERY_FROM <= hm < C.LOTTERY_UNTIL):
        return
    state = _state()
    slot = f"{day} {ts.floor('15min'):%H:%M}"
    if state.get("lottery_slot") == slot:
        return                                       # already bought one in this 15 minutes
    rule = learn.blocked(f"hour={learn.hour_of(ts)}", "lottery")
    if rule:
        print(f"Lottery Ticket {hm}: skipped, {learn.skip_note(rule)}.")
        return                                       # ⏰ the bot learned this hour keeps losing
    bars = data.intraday([C.LOTTERY_TICKER]).get(C.LOTTERY_TICKER)
    if bars is None or not len(bars) or bars.index.max().normalize() != ts.normalize():
        print("Lottery Ticket: no SPY data for today (holiday or data down).")
        return
    state["lottery_slot"] = slot
    _save_state(state)
    try:
        t, why = lottery.choose(bars, ts, (get_dates or data.expirations)(C.LOTTERY_TICKER), get_chain or data.chain)
    except Exception as e:
        t, why = None, "no_cheap"
        print("Lottery Ticket skipped:", e)
    if not t:
        print(f"Lottery Ticket {hm}: none, {lottery.WHY[why]}.")
        return
    df = load_tickets()
    n = int(((df["skill"] == lottery.NAME) & (df["date"] == day)).sum()) + 1 if len(df) else 1
    row = {"date": day, "sent_at": ts.isoformat(), "skill": lottery.NAME, "ticker": C.LOTTERY_TICKER,
           "reason": f"Lottery Ticket #{n}", "style": "lottery", "status": "open", **t,
           "notes": learn.notes(bars, bars, t["side"], ts, t["buy_price"])}
    df = pd.concat([df, pd.DataFrame([row])], ignore_index=True) if len(df) else pd.DataFrame([row])
    save_tickets(df)
    send(lottery.message(t, ts, n))


def copy_picks(ts=None):
    """11:00 am-1 pm ET, once a day: copy the day-trade bot's picks and start watching them."""
    ts = (ts or now()).floor("min")
    day, hm = ts.strftime("%Y-%m-%d"), ts.strftime("%H:%M")
    state = _state()
    if (ts.weekday() >= 5 or not (C.COPY_FROM <= hm <= C.COPY_UNTIL) or state.get("copied") == day
            or state.get("scanned") != day):           # no morning scan = market closed
        return
    df, rows = copycat.copy(load_tickets(), ts)
    if not rows:
        print("No day-trade picks for today yet.")
        return
    save_tickets(df)
    send(plain.watching(rows))
    state["copied"] = day
    _save_state(state)


def watch(ts=None):
    """Every ~15 minutes: buy (on paper) waiting picks that reached their buy price."""
    ts = (ts or now()).floor("min")
    if ts.weekday() >= 5:
        return
    df = load_tickets()
    if len(df) and (df["status"] == "waiting").any():
        save_tickets(copycat.watch(df, ts, send))


def check(t, q, hm):
    """What to do with one open ticket, given its price now: (status, sell price) or None to keep holding."""
    bid = q["bid"]
    if bid <= 0:
        return None                                  # no real price right now
    if bid >= t["target"]:
        return "target", bid
    if bid <= t["stop"]:
        return "stop", bid
    if hm >= C.SELL_BY:
        return "time", bid
    return None


def track(ts=None):
    """Every ~15 minutes: check the open tickets and sell (on paper) when a rule says so."""
    ts = ts or now()
    df = load_tickets()
    open_ = df[df["status"] == "open"] if len(df) else df
    if not len(open_):
        return
    hm = ts.strftime("%H:%M")
    lotto_done = []                                     # 🎰 end-of-day sells go out together in one message
    for i, t in open_.iterrows():
        if hm < "09:45" or ts.weekday() >= 5:
            continue
        late = t["date"] < ts.strftime("%Y-%m-%d")      # a ticket from an earlier day never stays open
        if lottery.is_lottery(t):
            late = late or hm >= C.LOTTERY_SETTLE       # after the 4 pm close: worth what SPY closed at
            q = None if late else data.quote(t["ticker"], t["expiry"], t["side"], t["symbol"])
            res = lottery.check(t, q, hm, late, _close_on(t["ticker"], t["date"]) if late else None)
        else:
            q = data.quote(t["ticker"], t["expiry"], t["side"], t["symbol"])
            res = check(t, q, "23:59" if late else hm) if q else None
        if res:
            df.at[i, "status"], df.at[i, "sell_price"] = res[0], round(res[1], 2)
            df.at[i, "sold_at"] = ts.isoformat()
            if not lottery.is_lottery(t):
                send(plain.closed(df.loc[i]))
            elif res[0] == "target":
                send(lottery.closed(df.loc[i], plain.pnl(df.loc[i])))
            else:
                lotto_done.append(df.loc[i])
    if lotto_done:
        send(lottery.closed_batch(lotto_done, plain.pnl))
    save_tickets(df)


def night(ts=None):
    """After the close: the report card (once a day, only on market days)."""
    ts = ts or now()
    state = _state()
    today = ts.strftime("%Y-%m-%d")
    if (state.get("night") == today or state.get("scanned") != today    # no scan = market was closed
            or ts.strftime("%H:%M") < C.NIGHT_REPORT_AFTER):
        return
    df = load_tickets()
    done = df[df["status"].isin(FINISHED)] if len(df) else df
    todays = done[done["date"] == today] if len(done) else done
    other = df[(df["date"] == today) & df["status"].isin(["skipped", "missed"])] if len(df) else df
    no_buys = [f"{t['ticker']} ({t['skill']}): {t['note']}" for _, t in other.iterrows()]
    lotto = lottery.day_lines(todays, plain.pnl)
    todays = todays[todays["skill"] != lottery.NAME] if len(todays) else todays
    send(plain.night(todays, done, no_buys, lotto))
    state["night"] = today
    _save_state(state)
    if C.LEARN_DAILY_ON:                       # ⏰ every night: best time to buy (learns by itself)
        try:
            send("\n".join(["⏰ Best time to buy", ""] + learn.daily(ts, done)))
        except Exception as e:
            print("Daily buy-time check skipped:", e)
    learn.weekly(ts, send)                     # Fridays: 🧠 What I learned this week


def _close_on(ticker, day):
    """The stock's closing price on one day (for a lottery ticket the bot didn't sell in time), or None."""
    c = data.daily([ticker], period="1mo").get(ticker)
    if c is None:
        return None
    c = c[c.index == pd.Timestamp(day).normalize()]
    return float(c.iloc[0]) if len(c) else None


def _state():
    return json.load(open(C.NIGHT_STATE_FILE)) if os.path.exists(C.NIGHT_STATE_FILE) else {}


def _save_state(s):
    os.makedirs(os.path.dirname(C.NIGHT_STATE_FILE), exist_ok=True)
    json.dump(s, open(C.NIGHT_STATE_FILE, "w"), indent=1)
