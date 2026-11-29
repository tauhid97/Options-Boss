"""🎰 LOTTERY TICKET - its own separate PRACTICE skill (Boss's idea, 2026-11-29).

Explained like you're 5:
  At EVERY 15-minute check from 9:30 am to 4 pm (about 25 a day) we pretend-buy ONE super cheap
  SPY ticket, $5 or less, that ends THE SAME DAY. Each one gets a number (#1, #2, ...) so Boss can
  see which one won. If SPY is up since the open we pick a Call, if down a Put.
  It only pays if SPY makes a big, fast move after we buy. Most end at $0.
  ✅ Sell when it's worth 5x what we paid.  ⏰ Otherwise sell what's left at 3:45 pm
  (tickets bought after 3:45 ride to the 4 pm close). No safety sell - all-or-nothing.
"""
import pandas as pd

from . import config as C

NAME = C.LOTTERY_NAME
WHY = {"no_today": "there was no SPY ticket ending today",
       "no_cheap": "no SPY ticket ending today cost $5 or less"}


def side_now(bars, ts):
    """'call' if SPY is above today's opening price, else 'put'. None if no data for today."""
    if bars is None or not len(bars):
        return None, None
    done = bars[bars.index + pd.Timedelta(minutes=5) <= ts]
    today = done[done.index.normalize() == ts.normalize()]
    if today.empty:
        return None, None
    price, open_ = float(today["Close"].iloc[-1]), float(today["Open"].iloc[0])
    return ("call" if price >= open_ else "put"), price


def pick(df, price, side):
    """The cheap ticket closest to the price (best odds) among those 'out of the money' with ask <= $0.05."""
    if df is None or not len(df):
        return None
    df = df[(df["ask"] > 0) & (df["ask"] <= C.LOTTERY_MAX_ASK)]
    df = df[df["strike"] > price] if side == "call" else df[df["strike"] < price]
    if not len(df):
        return None
    return df.loc[(df["strike"] - price).abs().idxmin()]


def choose(bars, ts, expirations, get_chain):
    """Returns (ticket, None) or (None, why)."""
    side, price = side_now(bars, ts)
    if not side:
        return None, "no_today"
    today = ts.strftime("%Y-%m-%d")
    if today not in expirations:
        return None, "no_today"
    row = pick(get_chain(C.LOTTERY_TICKER, today, side), price, side)
    if row is None:
        return None, "no_cheap"
    buy = round(float(row["ask"]), 2)
    return {"ticker": C.LOTTERY_TICKER, "side": side, "expiry": today, "strike": float(row["strike"]),
            "symbol": row["contractSymbol"], "buy_price": buy,
            "target": round(buy * C.LOTTERY_TARGET_X, 2), "stop": 0.0, "stock_price": round(price, 2)}, None


def end_value(t, close):
    """What the ticket is worth when it ends: how far SPY finished past the strike (or $0)."""
    k = float(t["strike"])
    return max(0.0, close - k) if t["side"] == "call" else max(0.0, k - close)


def check(t, q, hm, late=False, close=None):
    """(status, sell price) or None to keep holding. late = the ticket's day is over."""
    bid = float(q["bid"]) if q else 0.0
    if not late and bid > 0 and bid >= float(t["target"]):
        return "target", bid
    if late:
        if close is not None:
            return "time", round(end_value(t, close), 2)
        return ("time", bid) if q else None
    if hm >= C.LOTTERY_SELL_BY and bought_at(t) < C.LOTTERY_SELL_BY:
        return "time", bid                       # bid 0 = it ended worthless
    return None


def bought_at(t):
    """'HH:MM' New York time when this ticket was bought."""
    try:
        return pd.Timestamp(t["sent_at"]).strftime("%H:%M")
    except Exception:
        return "00:00"


def num(t):
    """The ticket's number for the day (#1, #2, ...)."""
    m = str(t.get("reason", "")).rsplit("#", 1)
    return int(m[1]) if len(m) == 2 and m[1].isdigit() else 0


def clock(hm):
    h, m = int(hm[:2]), hm[3:]
    return f"{h % 12 or 12}:{m} {'am' if h < 12 else 'pm'}"


def label(t):
    return f"#{num(t)} (bought {clock(bought_at(t))})"


def is_lottery(t):
    return str(t.get("skill")) == NAME


def message(t, ts, n):
    kind = "Call" if t["side"] == "call" else "Put"
    short = (f"🎰 #{n} {clock(ts.strftime('%H:%M'))}: SPY {kind} ${t['strike']:g}, "
             f"${t['buy_price'] * 100:.0f} (sell at ${t['target']:.2f} = 5x)")
    if n > 1:
        return short
    way = "UP" if kind == "Call" else "DOWN"
    return (f"🎰 Lottery Tickets (PRACTICE - pretend money): one cheap SPY ticket every 15 minutes today, "
            "each with a number so you can see which one wins.\n"
            f"{short}\nSPY is going {way} right now, so we bet it keeps going. Ends TODAY.\n"
            "⏰ What's left sells at 3:45 pm. ⚠️ Most of these end at $0. Practice only!")


def _one(t, pnl):
    kind = "Call" if t["side"] == "call" else "Put"
    return f"{label(t)} SPY {kind} ${float(t['strike']):g}: {'won' if pnl > 0 else 'lost'} ${abs(pnl):,.2f}"


def closed(t, pnl):
    """A ticket that hit 5x (sent right away)."""
    return f"🎰🎉 Lottery Ticket {_one(t, pnl)}! It hit 5x (pretend money)."


def closed_batch(rows, pnl):
    """All the tickets sold at 3:45 pm (or the close) in ONE message: who had money left, how many hit $0."""
    good = [t for t in rows if float(t["sell_price"]) > 0]
    zero = len(rows) - len(good)
    lines = [f"🎰 Lottery tickets sold at the end of the day: {len(rows)}"]
    lines += [f"   {_one(t, pnl(t))}" for t in good]
    if zero:
        nums = ", ".join(f"#{num(t)}" for t in rows if float(t["sell_price"]) <= 0)
        lines.append(f"   😢 {zero} ended at $0 ({nums})")
    return "\n".join(lines)


def day_lines(today, pnl):
    """For the nightly report card: today's lottery tickets, and which ones won."""
    g = today[today["skill"] == NAME] if len(today) else today
    if not len(g):
        return []
    rows = [t for _, t in g.iterrows()]
    won = [t for t in rows if pnl(t) > 0]
    total = sum(pnl(t) for t in rows)
    lines = [f"🎰 Lottery Tickets today: {len(rows)}, {len(won)} won, total {'+' if total >= 0 else '-'}${abs(total):,.2f}"]
    lines += [f"   🎉 {_one(t, pnl(t))}" for t in sorted(won, key=num)]
    if not won:
        lines.append("   No winner today.")
    return lines


def score_line(done):
    """One line for the scoreboard, kept apart from the other skills."""
    from . import plain
    g = done[done["skill"] == NAME] if len(done) else done
    if not len(g):
        return "🎰 Lottery Ticket (separate): no finished tickets yet."
    total = plain.today_total(g)
    hits = int((g["status"] == "target").sum())
    return (f"🎰 Lottery Ticket (separate): {len(g)} ticket{'s' if len(g) > 1 else ''}, {hits} hit 5x, "
            f"{'+' if total >= 0 else '-'}{plain.money(abs(total))}")
