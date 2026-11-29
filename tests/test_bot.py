"""Quick checks that run without the internet:  python -m pytest tests  (or python tests/test_bot.py)"""
import os
import sys
import tempfile

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from optionsboss import backtest, bot, coach, commands, copycat, data, learn, lottery, plain, skill, ticket
from optionsboss import config as C

_real_close_on = bot._close_on
C.LOTTERY_ON = False      # the older checks test the other skills alone; the 🎰 checks switch it on

NY = C.TIMEZONE


def fake_bars(moves, days=12):
    """days of flat 5-minute candles, then a last day that follows `moves` (one price per candle)."""
    rows = []
    for d in pd.bdate_range("2026-10-01", periods=days + 1):
        times = pd.date_range(d + pd.Timedelta(hours=9, minutes=30), periods=78, freq="5min", tz=NY)
        last = d == pd.bdate_range("2026-10-01", periods=days + 1)[-1]
        for i, t in enumerate(times):
            p = moves[min(i, len(moves) - 1)] if last else 100.0
            rows.append((t, p, p + 0.05, p - 0.05, p, 2000 if last else 1000))
    df = pd.DataFrame(rows, columns=["t", "Open", "High", "Low", "Close", "Volume"]).set_index("t")
    return df


def test_call_when_breaking_out_up():
    up = [100.0] * 6 + [100 + 0.2 * i for i in range(1, 40)]
    market = {"AAPL": fake_bars(up), "SPY": fake_bars(up)}
    ts = market["AAPL"].index[-1].normalize() + pd.Timedelta(hours=10, minutes=30)
    found = skill.find(market, ts)
    assert found and all(f["side"] == "call" for f in found)


def test_no_ticket_on_a_quiet_day():
    market = {"AAPL": fake_bars([100.0]), "SPY": fake_bars([100.0])}
    ts = market["AAPL"].index[-1].normalize() + pd.Timedelta(hours=10, minutes=30)
    assert skill.find(market, ts) == []


def test_never_against_the_market():
    up = [100.0] * 6 + [100 + 0.2 * i for i in range(1, 40)]
    down = [100.0] * 6 + [100 - 0.2 * i for i in range(1, 40)]
    market = {"AAPL": fake_bars(up), "SPY": fake_bars(down)}
    ts = market["AAPL"].index[-1].normalize() + pd.Timedelta(hours=10, minutes=30)
    assert all(f["ticker"] != "AAPL" for f in skill.find(market, ts))


def test_sell_rules():
    t = {"target": 1.40, "stop": 0.75}
    assert bot.check(t, {"bid": 1.45}, "11:00") == ("target", 1.45)
    assert bot.check(t, {"bid": 0.70}, "11:00") == ("stop", 0.70)
    assert bot.check(t, {"bid": 1.00}, "15:30") == ("time", 1.00)
    assert bot.check(t, {"bid": 1.00}, "11:00") is None
    assert bot.check(t, {"bid": 0}, "15:45") is None          # no price = don't guess


def test_strike_picker_skips_bad_tickets():
    df = pd.DataFrame({"contractSymbol": ["A", "B", "C"], "strike": [99, 100, 101],
                       "bid": [2.0, 1.0, 1.5], "ask": [2.1, 1.5, 1.55], "openInterest": [900, 900, 10]})
    # B is closest but has a wide gap; C is popular-ish? no (10) -> A wins
    assert ticket.pick_strike(df, 100.2)["contractSymbol"] == "A"


def test_expiry_picker():
    today = pd.Timestamp("2026-11-03 10:30", tz=NY)
    assert ticket.pick_expiry(["2026-11-03", "2026-11-04", "2026-11-06", "2026-11-13"], today) == "2026-11-06"
    assert ticket.pick_expiry(["2026-11-03", "2026-12-18"], today) is None


def test_money_after_fees():
    assert round(plain.pnl({"buy_price": 2.00, "sell_price": 2.80}), 2) == 79.92


def test_black_scholes_sane():
    c = backtest.fair_price("call", 100, 100, 5 / 365, 0.3)
    p = backtest.fair_price("put", 100, 100, 5 / 365, 0.3)
    assert 0.5 < c < 2 and abs(c - p) < 0.01
    assert backtest.fair_price("call", 105, 100, 0, 0.3) == 5


def test_message_is_kid_simple():
    t = {"ticker": "AAPL", "side": "put", "expiry": "2026-11-06", "strike": 230.0, "buy_price": 2.1,
         "target": 2.94, "stop": 1.58}
    text = "\n".join(plain.ticket_lines(1, t, "Apple is going DOWN today."))
    for must in ["Put", "Fri Nov 6", "$230", "Limit", "$2.10", "about $210", "don't swipe up", "Sell by 3:30"]:
        assert must in text, must


def test_full_day_on_paper(monkeypatch=None):
    """scan -> track -> night with fake prices, in a throwaway folder."""
    sent = []
    old = os.getcwd()
    with tempfile.TemporaryDirectory() as d:
        os.chdir(d)
        try:
            open("stocks.txt", "w").write("AAPL\n")
            up = [100.0] * 6 + [100 + 0.2 * i for i in range(1, 40)]
            bars = {"AAPL": fake_bars(up), "SPY": fake_bars(up)}
            day = bars["AAPL"].index[-1].normalize()
            bot.data.intraday = lambda tickers, **k: bars
            bot.data.expirations = lambda t: [f"{day + pd.Timedelta(days=3):%Y-%m-%d}"]
            bot.data.chain = lambda t, e, s: pd.DataFrame({"contractSymbol": ["X"], "strike": [104.0],
                                                           "bid": [1.95], "ask": [2.00], "openInterest": [5000]})
            bot.data.earnings_dates = lambda t: []
            bot.data.jumpiness = lambda t: 0.6
            bot.send = lambda text: sent.append(text) or True
            bot.scan(ts=day + pd.Timedelta(hours=10, minutes=30))
            assert "TICKET 1: AAPL Call" in sent[-1]
            bot.data.quote = lambda *a: {"bid": 2.85, "ask": 2.9, "last": 2.87}
            bot.track(ts=day + pd.Timedelta(hours=11))
            assert "reached the win price" in sent[-1]
            bot.night(ts=day + pd.Timedelta(hours=16, minutes=30))
            assert "Report card" in sent[-2] and "won" in sent[-2]
            assert "Best time to buy" in sent[-1] and "not enough finished tickets yet" in sent[-1]
            n = len(sent)
            bot.night(ts=day + pd.Timedelta(hours=16, minutes=45))   # only once a night
            assert len(sent) == n
        finally:
            os.chdir(old)


def test_copies_live_picks_first_and_skips_repeats():
    picks = pd.DataFrame({"date": ["2026-11-03"] * 4 + ["2026-11-02"],
                          "mode": ["practice", "live", "practice", "live", "live"],
                          "ticker": ["HUT", "NVDA", "NVDA", "ORCL", "OLD"],
                          "setup": ["Downtrend Reversal", "VWAP Pullback", "20-Day Breakout", "VWAP Pullback", "X"],
                          "order_type": ["buy_stop", "buy_limit", "buy_stop", "buy_limit", "buy_stop"],
                          "entry": [64.14, 208.04, 209.0, 124.96, 1.0]})
    got = copycat.todays_picks(picks, "2026-11-03", have={"ORCL"})
    assert [p["ticker"] for p in got] == ["NVDA", "HUT"]


def _wait_row(kind, price):
    return {"sent_at": "2026-11-03T11:30:00-05:00", "wait_type": kind, "wait_price": price}


def test_buy_price_reached():
    t = pd.date_range("2026-11-03 11:00", periods=8, freq="5min", tz=NY)
    bars = pd.DataFrame({"Open": 100.0, "High": [105, 100, 100, 100, 100, 100, 102, 100],
                         "Low": [95, 99, 99, 99, 99, 99, 99, 97], "Close": 100.0, "Volume": 1}, index=t)
    ts = pd.Timestamp("2026-11-03 11:50", tz=NY)
    assert copycat.reached(_wait_row("buy_stop", 101.5), bars, ts) == 100.0       # the 11:30 candle got there
    assert copycat.reached(_wait_row("buy_stop", 103), bars, ts) is None          # the 11:00 high was BEFORE the pick
    assert copycat.reached(_wait_row("buy_stop", 101.5), bars, pd.Timestamp("2026-11-03 11:30", tz=NY)) is None
    assert copycat.reached(_wait_row("buy_limit", 97.5), bars, pd.Timestamp("2026-11-03 11:38", tz=NY)) is None  # not finished
    assert copycat.reached(_wait_row("buy_limit", 97.5), bars, pd.Timestamp("2026-11-03 11:40", tz=NY)) == 100.0


def test_too_pricey_and_earnings():
    yrs = 5 / 365
    fair = ticket.fair_price("call", 100, 100, yrs, 0.30)
    assert abs(ticket.implied_jump("call", 100, 100, yrs, fair) - 0.30) < 0.001
    assert not ticket.too_pricey("call", 100, 100, yrs, fair, 0.30)
    assert ticket.too_pricey("call", 100, 100, yrs, ticket.fair_price("call", 100, 100, yrs, 0.80), 0.30)
    assert not ticket.too_pricey("call", 100, 100, yrs, fair * 3, None)          # unknown -> don't block
    today = pd.Timestamp("2026-11-03 11:00", tz=NY)
    assert ticket.earnings_before([pd.Timestamp("2026-11-05")], today, "2026-11-06")
    assert not ticket.earnings_before([pd.Timestamp("2026-11-09"), pd.Timestamp("2026-10-30")], today, "2026-11-06")


def test_coach_grades_each_skill():
    done = pd.DataFrame({"skill": ["VWAP Pullback", "VWAP Pullback", None],
                         "buy_price": [1.0, 1.0, 2.0], "sell_price": [1.4, 0.75, 1.5]})
    text = "\n".join(plain.coach(done))
    assert "VWAP Pullback: 2 tickets, 1 won, +$14.84" in text and "🔴 Morning Breakout: 1 ticket, 0 won" in text


def test_full_day_with_a_day_trade_pick():
    """Morning scan finds nothing -> copy the day-trade pick -> it reaches its price -> Call -> sold -> Coach."""
    sent = []
    old = os.getcwd()
    with tempfile.TemporaryDirectory() as d:
        os.chdir(d)
        try:
            open("stocks.txt", "w").write("AAPL\n")
            flat = {"AAPL": fake_bars([100.0]), "SPY": fake_bars([100.0])}
            day = flat["AAPL"].index[-1].normalize()
            nv = fake_bars([100.0] * 26 + [100.0 + 0.1 * i for i in range(1, 40)])   # climbs after 11:40
            bot.data.intraday = lambda tickers, **k: {**flat, "NVDA": nv}
            bot.data.day_trade_picks = lambda: pd.DataFrame({
                "date": [f"{day:%Y-%m-%d}"], "published_at": [(day + pd.Timedelta(hours=11, minutes=30)).isoformat()], "mode": ["live"],
                "ticker": ["NVDA"], "setup": ["VWAP Pullback"], "order_type": ["buy_stop"], "entry": [100.5],
                "reason": ["Up 3% on 4x volume"]})
            bot.data.expirations = lambda t: [f"{day + pd.Timedelta(days=3):%Y-%m-%d}"]
            bot.data.chain = lambda t, e, s: pd.DataFrame({"contractSymbol": ["NV"], "strike": [101.0],
                                                           "bid": [1.95], "ask": [2.00], "openInterest": [5000]})
            bot.data.earnings_dates = lambda t: []
            bot.data.jumpiness = lambda t: 0.6
            bot.send = lambda text: sent.append(text) or True
            at = lambda h, m: day + pd.Timedelta(hours=h, minutes=m)
            bot.scan(ts=at(10, 30))
            assert "No Morning Breakout tickets" in sent[-1]
            bot.copy_picks(ts=at(10, 50))                       # too early
            assert len(sent) == 1
            bot.copy_picks(ts=at(11, 45))
            assert "Nvidia (NVDA), if it climbs to $100.50" in sent[-1] and "Don't buy anything yet" in sent[-1]
            bot.copy_picks(ts=at(12, 0))                        # only once a day
            assert len(sent) == 2
            bot.watch(ts=at(11, 45))                            # hasn't reached it yet
            assert len(sent) == 2
            bot.watch(ts=at(12, 15))
            assert "reached its buy price" in sent[-1] and "TICKET 1: NVDA Call" in sent[-1] and "VWAP Pullback" in sent[-1]
            bot.data.quote = lambda *a: {"bid": 1.40, "ask": 1.45, "last": 1.42}
            bot.track(ts=at(13, 0))
            assert "hit the stop" in sent[-1]
            bot.night(ts=at(16, 30))
            assert "Coach" in sent[-2] and "VWAP Pullback: 1 ticket, 0 won" in sent[-2]
            df = bot.load_tickets()
            assert list(df["status"]) == ["stop"]
        finally:
            os.chdir(old)


def test_waiting_pick_missed_after_2pm():
    df = pd.DataFrame([{"date": "2026-11-03", "ticker": "X", "status": "waiting", "wait_type": "buy_stop",
                        "wait_price": 1.0, "sent_at": "2026-11-03T11:30:00-05:00", "skill": "Bull Flag", "note": None}])
    out = copycat.watch(df, pd.Timestamp("2026-11-03 14:05", tz=NY), send=lambda t: None)
    assert out.at[0, "status"] == "missed"


def test_youtube_rules_off_by_default_and_work_when_on():
    assert not (C.TREND_FILTER or C.NO_TRADE_ZONE or C.WAIT_FOR_RETEST or C.ITM_STEPS)
    s = {"rvol": 2, "price": 101, "box_high": 100.5, "box_low": 99, "vwap": 100.2, "move_pct": 1,
         "y_high": 102, "y_low": 98, "retest_up": False, "retest_down": False}
    assert skill.side_for(s, "down") == "call"                 # all off: same as before
    old = C.TREND_FILTER, C.NO_TRADE_ZONE, C.WAIT_FOR_RETEST
    try:
        C.TREND_FILTER = True
        assert skill.side_for(s, "down") is None and skill.side_for(s, "up") == "call"
        assert skill.side_for(s, None) == "call"               # unknown trend: don't block
        C.NO_TRADE_ZONE = True
        assert skill.side_for(s, "up") is None                 # still under yesterday's high
        s["y_high"] = 100.8
        assert skill.side_for(s, "up") == "call"
        C.WAIT_FOR_RETEST = True
        assert skill.side_for(s, "up") is None
        s["retest_up"] = True
        assert skill.side_for(s, "up") == "call"
    finally:
        C.TREND_FILTER, C.NO_TRADE_ZONE, C.WAIT_FOR_RETEST = old


def test_retest_and_trend_line():
    f = lambda closes, lows: pd.DataFrame({"Close": closes, "Low": lows, "High": [c + 0.1 for c in closes]})
    assert skill._retest(f([101, 100.1, 101.5], [100.8, 100.0, 101.2]), 100, 1)     # broke, came back, went again
    assert not skill._retest(f([101, 102, 103], [100.8, 101.5, 102.5]), 100, 1)     # never came back
    days = pd.bdate_range("2026-01-01", periods=210)
    up = pd.Series(range(210), index=days, dtype=float)
    assert data.trend_on(up, days[-1]) == "up"
    assert data.trend_on(up[::-1].set_axis(days), days[-1]) == "down"
    assert data.trend_on(up.head(50), days[49]) is None        # not enough days: unknown


def test_in_the_money_strike():
    df = pd.DataFrame({"contractSymbol": ["A", "B", "C"], "strike": [99, 100, 101],
                       "bid": [2.0, 1.4, 1.0], "ask": [2.1, 1.5, 1.05], "openInterest": [900] * 3})
    assert ticket.pick_strike(df, 100.2, "call")["contractSymbol"] == "B"
    old = C.ITM_STEPS
    try:
        C.ITM_STEPS = 1
        assert ticket.pick_strike(df, 100.2, "call")["contractSymbol"] == "B"   # 100 is just below 100.2
        assert ticket.pick_strike(df, 100.2, "put")["contractSymbol"] == "C"
    finally:
        C.ITM_STEPS = old


def _done(skill_name, sells, buy=1.0):
    return pd.DataFrame({"skill": [skill_name] * len(sells), "buy_price": [buy] * len(sells), "sell_price": sells,
                         "sold_at": [f"2026-11-0{i + 1}T12:00" for i in range(len(sells))]})


def test_coach_quick_to_bench_slow_to_trust():
    assert coach.grade(_done("A", [0.75, 0.75]), "A") == "learning"            # 2 losses: too early to judge
    assert coach.grade(_done("A", [0.75, 0.75, 1.10]), "A") == "benched"       # 3 tickets, average below -0.10R
    assert coach.grade(_done("A", [1.40, 1.40, 1.40, 1.40]), "A") == "learning"  # 4 wins: not trusted yet
    assert coach.grade(_done("A", [1.40, 1.40, 1.40, 1.40, 0.75]), "A") == "trusted"  # 5 tickets, above +0.10R
    assert round(coach.r_of({"buy_price": 1.0, "sell_price": 0.75}), 2) == -1.0  # the stop = about -1R
    assert coach.grade(_done("A", [0.75] * 5 + [1.40] * 10), "A") == "trusted"
    assert "🪑 benched" in "\n".join(plain.coach(_done("A", [0.75, 0.75, 0.75])))


def test_up_to_3_picks_per_skill_and_benched_last():
    picks = pd.DataFrame({"date": ["2026-11-03"] * 6, "mode": ["practice"] * 6,
                          "ticker": ["A", "B", "C", "D", "E", "F"],
                          "setup": ["Bull Flag"] * 4 + ["Gap & Go", "MA20 Reclaim"],
                          "order_type": ["buy_stop"] * 6, "entry": [1.0] * 6})
    got = copycat.todays_picks(picks, "2026-11-03", set(), {"Bull Flag": "benched", "MA20 Reclaim": "trusted"})
    assert [p["ticker"] for p in got] == ["F", "E", "A", "B", "C"]             # trusted, learning, then 3 benched


def test_extra_tickets_are_short_one_liners():
    sent = []
    day = "2026-11-03"
    rows = [{"date": day, "ticker": f"T{i}", "status": "waiting", "wait_type": "buy_stop", "wait_price": 1.0,
             "sent_at": "2026-11-03T11:30:00-05:00", "skill": f"Skill {i % 3}", "reason": "x", "note": None}
            for i in range(14)]
    df = pd.DataFrame(rows)
    t = pd.date_range("2026-11-03 11:30", periods=6, freq="5min", tz=NY)
    bars = pd.DataFrame({"Open": 1.0, "High": 1.2, "Low": 0.9, "Close": 1.1, "Volume": 1}, index=t)
    old = copycat.data.intraday, copycat.ticket.choose
    try:
        copycat.data.intraday = lambda tickers, **k: {x: bars for x in tickers}
        copycat.ticket.choose = lambda s, ts: ({"ticker": s["ticker"], "side": "call", "expiry": "2026-11-06",
                                                "strike": 1.0, "buy_price": 0.2, "target": 0.28, "stop": 0.15}, None)
        out = copycat.watch(df, pd.Timestamp("2026-11-03 12:15", tz=NY), sent.append)
    finally:
        copycat.data.intraday, copycat.ticket.choose = old
    opened = out[out["status"] == "open"]
    assert len(opened) == 9                                   # 3 skills x 3 tickets each
    assert (opened["style"] == "full").sum() == C.FULL_TICKETS_PER_DAY
    assert sum("TICKET 1" in m for m in sent) == 4 and sum(m.startswith("⚡ Extra practice") for m in sent) == 5
    assert set(out[out["status"] == "skipped"]["note"]) == {"this skill already has enough tickets today"}
    short = opened[opened["style"] == "short"].iloc[0].to_dict()
    short.update(status="target", sell_price=0.3)
    assert "(extra practice) reached the win price" in plain.closed(short)
    assert len(plain.closed(short).splitlines()) == 1


def test_pattern_notes_are_written():
    up = [100.0] * 6 + [100 + 0.2 * i for i in range(1, 40)]
    down = [100.0] * 6 + [100 - 0.05 * i for i in range(1, 40)]
    aapl, spy = fake_bars(up), fake_bars(down)
    ts = aapl.index[-1].normalize() + pd.Timedelta(hours=10, minutes=30)
    n = learn.parse(learn.notes(aapl, spy, "call", ts, 2.0))
    assert n == {"time": "early", "side": "call", "market": "against", "moved": "1-3%", "gap": "none",
                 "busy": "busy", "price": "$100-300", "hour": "10"}, n
    assert learn.parse(learn.notes(None, None, "put", ts + pd.Timedelta(hours=3))) == {"time": "afternoon", "side": "put",
                                                                                       "hour": "13"}


def _finished(pattern_rs):
    """Fake finished tickets: [(notes, R), ...] -> tickets table."""
    rows = []
    for i, (n, r) in enumerate(pattern_rs):
        risk = 1.0 * 100 * C.STOP_PCT / 100 + 2 * C.FEE_PER_CONTRACT
        # pnl = (sell - buy) * 100 - 2 * fee  ->  sell = buy + (r * risk + 2 * fee) / 100
        rows.append({"date": "2026-11-0%d" % (1 + i % 9), "skill": "Morning Breakout", "status": "target",
                     "buy_price": 1.0, "sell_price": 1.0 + (r * risk + 2 * C.FEE_PER_CONTRACT) / 100, "notes": n})
    return pd.DataFrame(rows)


def test_friday_lesson_needs_enough_tickets_and_past_proof():
    old = os.getcwd()
    with tempfile.TemporaryDirectory() as d:
        os.chdir(d)
        try:
            few = _finished([("time=early;side=call;market=with", 0.5)] * 5)
            text = learn.lesson(few)
            assert "What I learned this week" in text and "Only 5 finished tickets" in text
            bad, good = "time=early;side=call;market=against", "time=early;side=call;market=with"
            done = _finished([(bad, -0.8)] * 10 + [(good, 0.4)] * 15)
            assert abs(learn.table(done)["r"].iloc[0] + 0.8) < 1e-9
            # the past does NOT show the same thing -> no rule, just a "may be luck" line
            past_no = pd.DataFrame([{"market": "against", "r": 0.3}] * 20 + [{"market": "with", "r": 0.0}] * 20)
            text = learn.lesson(done, past=past_no)
            assert "may be luck" in text and "/yes" not in text
            # the past shows the same thing -> a rule idea, waiting for Boss
            past_yes = pd.DataFrame([{"market": "against", "r": -0.4}] * 20 + [{"market": "with", "r": 0.1}] * 20)
            text = learn.lesson(done, past=past_yes)
            assert "Idea: skip tickets when the whole market was going the other way" in text and "/yes" in text
            assert learn.blocked(bad) is None                      # not used until Boss says yes
            assert "From now on" in commands.answer("/yes", done, pd.Timestamp.now(tz="UTC"))
            assert learn.blocked(bad) and not learn.blocked(good)
            assert "market was going the other way" in commands.answer("/rules", done, pd.Timestamp.now(tz="UTC"))
            assert "No new rule" in learn.answer("/yes")
            assert "Forgot" in learn.answer("/forget") and learn.blocked(bad) is None
            # a declined idea is never asked again
            learn.lesson(done, past=past_yes)
            assert "won't" in learn.answer("/no")
            assert "/yes" not in learn.lesson(done, past=past_yes)
        finally:
            os.chdir(old)


def test_learned_rule_skips_a_ticket_in_the_scan():
    sent = []
    old = os.getcwd()
    with tempfile.TemporaryDirectory() as d:
        os.chdir(d)
        try:
            open("stocks.txt", "w").write("AAPL\n")
            os.makedirs("data")
            json_rules = {"rules": [{"key": "side", "value": "call"}], "waiting": None, "declined": []}
            import json
            json.dump(json_rules, open("data/learned_rules.json", "w"))
            up = [100.0] * 6 + [100 + 0.2 * i for i in range(1, 40)]
            bars = {"AAPL": fake_bars(up), "SPY": fake_bars(up)}
            day = bars["AAPL"].index[-1].normalize()
            bot.data.intraday = lambda tickers, **k: bars
            bot.data.expirations = lambda t: [f"{day + pd.Timedelta(days=3):%Y-%m-%d}"]
            bot.data.chain = lambda t, e, s: pd.DataFrame({"contractSymbol": ["X"], "strike": [104.0],
                                                           "bid": [1.95], "ask": [2.00], "openInterest": [5000]})
            bot.data.earnings_dates = lambda t: []
            bot.data.jumpiness = lambda t: 0.6
            bot.send = lambda text: sent.append(text) or True
            bot.scan(ts=day + pd.Timedelta(hours=10, minutes=30))
            df = bot.load_tickets()
            assert set(df["status"]) == {"skipped"} and "learned rule: skip Calls" in df["note"].iloc[0]
            assert "TICKET 1" not in sent[-1]
            assert "side=call" in df["notes"].iloc[0]
        finally:
            os.chdir(old)


def test_friday_lesson_runs_once_after_the_report_card():
    sent = []
    old = os.getcwd()
    with tempfile.TemporaryDirectory() as d:
        os.chdir(d)
        try:
            fri = pd.Timestamp("2026-11-20 16:30", tz=NY)
            bot._save_state({"scanned": "2026-11-20", "night": "2026-11-20"})
            up = [100.0] * 6 + [100 + 0.2 * i for i in range(1, 40)]
            bars = fake_bars(up)
            old_t = _finished([("", 0.5)]).assign(notes=None, ticker="AAPL", side="call",
                                                  date=f"{bars.index[-1]:%Y-%m-%d}",
                                                  sent_at=(bars.index[-1].normalize() + pd.Timedelta(hours=10, minutes=30)).isoformat())
            bot.save_tickets(old_t)
            learn.weekly(fri, sent.append, get_bars=lambda t: {x: bars for x in t})
            learn.weekly(fri + pd.Timedelta(minutes=30), sent.append)
            learn.weekly(fri - pd.Timedelta(days=1), sent.append)   # Thursday: no lesson
            assert len(sent) == 1 and "What I learned this week" in sent[0] and "Only 1 finished ticket " in sent[0]
            assert "side=call" in bot.load_tickets()["notes"].iloc[0]       # the older ticket got its notes
        finally:
            os.chdir(old)



# ---------- 🎰 Lottery Ticket (its own separate skill) ----------

def _cheap_chain(side):
    strikes = [101.0, 102.0, 103.0, 104.0] if side == "call" else [99.0, 98.0, 97.0, 96.0]
    return pd.DataFrame({"contractSymbol": [f"L{side[0]}{k:g}" for k in strikes], "strike": strikes,
                         "bid": [0.20, 0.07, 0.03, 0.0], "ask": [0.22, 0.08, 0.04, 0.01], "openInterest": [10] * 4})


def test_lottery_picks_the_closest_ticket_of_5_dollars_or_less():
    row = lottery.pick(_cheap_chain("call"), 100.0, "call")
    assert row["strike"] == 103.0 and row["ask"] == 0.04          # $101/$102 cost too much
    assert lottery.pick(_cheap_chain("put"), 100.0, "put")["strike"] == 97.0
    assert lottery.pick(_cheap_chain("call"), 105.0, "call") is None   # nothing above the price


def test_lottery_goes_the_same_way_as_spy_today():
    up = [100.0] * 6 + [100 + 0.2 * i for i in range(1, 40)]
    down = [100.0] * 6 + [100 - 0.2 * i for i in range(1, 40)]
    for moves, want in [(up, "call"), (down, "put")]:
        bars = fake_bars(moves)
        ts = bars.index[-1].normalize() + pd.Timedelta(hours=10, minutes=30)
        assert lottery.side_now(bars, ts)[0] == want


def test_lottery_sell_rules():
    t = {"strike": 103.0, "side": "call", "target": 0.20}
    assert lottery.check(t, {"bid": 0.21}, "12:00") == ("target", 0.21)      # 5x -> sell
    assert lottery.check(t, {"bid": 0.10}, "12:00") is None                  # no stop: keep holding
    assert lottery.check(t, {"bid": 0.0}, "12:00") is None
    assert lottery.check(t, {"bid": 0.0}, "15:45") == ("time", 0.0)          # ended at $0
    assert lottery.check(t, None, "23:59", late=True, close=104.5) == ("time", 1.5)   # day over: what it was worth
    assert lottery.check(t, None, "23:59", late=True, close=None) is None    # no price yet: try again later


def test_lottery_every_15_minutes_numbered_and_kept_separate():
    sent = []
    old = os.getcwd()
    C.LOTTERY_ON = True
    with tempfile.TemporaryDirectory() as d:
        os.chdir(d)
        try:
            spy = fake_bars([100.0] * 6 + [100 + 0.2 * i for i in range(1, 11)] + [102.0] * 60)  # up, then calm
            day = spy.index[-1].normalize()
            today = f"{day:%Y-%m-%d}"
            bot.data.intraday = lambda tickers, **k: {"SPY": spy}
            bot.send = lambda text: sent.append(text) or True
            dates, chain = (lambda t: [today]), (lambda t, e, s: _cheap_chain(s))
            bot.lottery_run(ts=day + pd.Timedelta(hours=9), get_dates=dates, get_chain=chain)   # 9 am: too early
            assert not sent
            for h, m in [(10, 0), (10, 5), (10, 15), (15, 50)]:      # 10:05 is the same 15 minutes as 10:00
                bot.lottery_run(ts=day + pd.Timedelta(hours=h, minutes=m), get_dates=dates, get_chain=chain)
            bot.lottery_run(ts=day + pd.Timedelta(hours=16), get_dates=dates, get_chain=chain)   # 4 pm: done
            df = bot.load_tickets()
            lot = df[df["skill"] == "Lottery Ticket"]
            assert list(lot["reason"]) == ["Lottery Ticket #1", "Lottery Ticket #2", "Lottery Ticket #3"]
            assert (lot["buy_price"] == 0.04).all() and (lot["target"] == 0.2).all()
            assert len(sent) == 3 and "#1 10:00 am" in sent[0] and "every 15 minutes" in sent[0]
            assert sent[1].startswith("🎰 #2 10:15 am") and "\n" not in sent[1]          # later ones are one-liners
            assert copycat.bought_today(df, today) == 0                     # doesn't use up the 12-a-day limit
            assert "3 lottery tickets open (#1, #2, #3)" in commands.tickets_text(df)
            # 12:00: ticket #2 hits 5x -> its own message saying WHICH one won
            bot.data.quote = lambda tk, e, side, sym: {"bid": 0.25, "ask": 0.26, "last": 0.25}
            df.loc[df["reason"] != "Lottery Ticket #2", "status"] = "hold"   # pretend only #2 jumped
            bot.save_tickets(df)
            bot.track(ts=day + pd.Timedelta(hours=12))
            assert "#2 (bought 10:15 am)" in sent[-1] and "hit 5x" in sent[-1]
            df = bot.load_tickets()
            df.loc[df["status"] == "hold", "status"] = "open"
            bot.save_tickets(df)
            # 3:46 pm: #1 is worth $0 and sells; #3 was bought after 3:45, so it rides to the close
            bot.data.quote = lambda tk, e, side, sym: {"bid": 0.0, "ask": 0.01, "last": 0.0}
            bot.track(ts=day + pd.Timedelta(hours=15, minutes=46))
            assert sent[-1].startswith("🎰 Lottery tickets sold at the end of the day: 1") and "(#1)" in sent[-1]
            df = bot.load_tickets()
            assert df.loc[df["reason"] == "Lottery Ticket #3", "status"].iloc[0] == "open"
            # 4:15 pm: #3 settles at what SPY closed at ($103.50 vs the $103 strike = $0.50)
            bot._close_on = lambda tk, dday: 103.5
            bot.track(ts=day + pd.Timedelta(hours=16, minutes=15))
            df = bot.load_tickets()
            t3 = df[df["reason"] == "Lottery Ticket #3"].iloc[0]
            assert t3["status"] == "time" and t3["sell_price"] == 0.5 and "#3 (bought 3:50 pm)" in sent[-1]
            done = df[df["status"].isin(bot.FINISHED)]
            lines = lottery.day_lines(done[done["date"] == today], plain.pnl)
            assert lines[0].startswith("🎰 Lottery Tickets today: 3, 2 won") and "#2 (bought 10:15 am)" in lines[1]
            board = plain.scoreboard(done)
            assert board[-1].startswith("🎰 Lottery Ticket (separate): 3 tickets, 1 hit 5x")
            assert round(coach.r_of(df[df["reason"] == "Lottery Ticket #1"].iloc[0]), 2) == -1.0
        finally:
            C.LOTTERY_ON = False
            bot._close_on = _real_close_on
            os.chdir(old)


def test_lottery_quiet_when_nothing_ends_today():
    sent = []
    old = os.getcwd()
    C.LOTTERY_ON = True
    with tempfile.TemporaryDirectory() as d:
        os.chdir(d)
        try:
            spy = fake_bars([100.0] * 6 + [100 + 0.2 * i for i in range(1, 40)])
            ts = spy.index[-1].normalize() + pd.Timedelta(hours=10, minutes=30)
            bot.data.intraday = lambda tickers, **k: {"SPY": spy}
            bot.send = lambda text: sent.append(text) or True
            bot.lottery_run(ts=ts, get_dates=lambda t: ["2099-01-01"], get_chain=lambda *a: _cheap_chain("call"))
            assert not sent and not len(bot.load_tickets())            # no spam: nothing sent, nothing saved
        finally:
            C.LOTTERY_ON = False
            os.chdir(old)



def _by_hour(hour_rs, skill="Morning Breakout"):
    """Fake finished tickets bought at given hours: [(hour, R), ...]."""
    rows = []
    stop = 100 if skill == C.LOTTERY_NAME else C.STOP_PCT
    for i, (h, r) in enumerate(hour_rs):
        risk = 1.0 * 100 * stop / 100 + 2 * C.FEE_PER_CONTRACT
        rows.append({"date": "2026-11-0%d" % (1 + i % 9), "skill": skill, "status": "time",
                     "sent_at": f"2026-11-0{1 + i % 9}T{int(h):02d}:15:00-05:00", "buy_price": 1.0,
                     "sell_price": 1.0 + (r * risk + 2 * C.FEE_PER_CONTRACT) / 100})
    return pd.DataFrame(rows)


def _past(bad_hour, bad_r, hours):
    return pd.DataFrame([{"hour": h, "r": bad_r if h == bad_hour else 0.1} for h in hours for _ in range(20)])


def test_daily_learns_the_losing_buy_hour_and_unlearns_it():
    old = os.getcwd()
    with tempfile.TemporaryDirectory() as d:
        os.chdir(d)
        try:
            main = ["10", "11", "12", "13"]
            lots = ["9", "10", "11", "12", "13", "14", "15"]
            # 1 pm tickets keep losing; 🎰 2 pm lottery tickets keep losing too
            done = pd.concat([_by_hour([("13", -0.8)] * 10 + [(h, 0.4) for h in ["10", "11", "12"] for _ in range(6)]),
                              _by_hour([("14", -1.0)] * 10 + [(h, 0.2) for h in ["10", "11"] for _ in range(6)],
                                       C.LOTTERY_NAME)], ignore_index=True)
            past = {"main": _past("13", -0.5, main), "lottery": _past("14", -0.9, lots)}
            # night 1: learns ONE rule only (1 pm), the lottery one waits
            text = "\n".join(learn.daily(pd.Timestamp("2026-11-09 16:30", tz=NY), done, past))
            assert "⏰ Tickets best buy time: 10-11 am" in text and "Worst: 1-2 pm" in text, text
            assert "Today I learned: Tickets bought at 1-2 pm keep losing" in text
            assert "Starting tomorrow I skip 1-2 pm. (/forget to undo)" in text
            assert "Lottery tickets bought" not in text
            assert learn.blocked("side=call;hour=13") and not learn.blocked("side=call;hour=12")
            assert not learn.blocked("hour=13", "lottery")              # main rule doesn't touch 🎰
            # night 2: now the lottery's 2 pm gets its rule
            text = "\n".join(learn.daily(pd.Timestamp("2026-11-10 16:30", tz=NY), done, past))
            assert "Today I learned: 🎰 Lottery tickets bought at 2-3 pm keep losing" in text, text
            assert learn.blocked("hour=14", "lottery") and not learn.blocked("hour=14")
            # night 3: 12 pm starts losing too, but 3 hours must stay open -> no new main rule
            worse = pd.concat([done, _by_hour([("12", -2.0)] * 20)], ignore_index=True)
            past["main"] = pd.concat([past["main"], _past("12", -0.8, ["12"])], ignore_index=True)
            text = "\n".join(learn.daily(pd.Timestamp("2026-11-11 16:30", tz=NY), worse, past))
            assert "Today I learned" not in text and not learn.blocked("hour=12"), text
            rules = learn._load()["rules"]
            assert len([r for r in rules if r.get("group", "main") == "main"]) == 1
            # /rules shows them
            assert "learned by itself" in learn.answer("/rules") and "skip buying tickets at 1-2 pm" in learn.answer("/rules")
            # night 4: past prices at 1 pm are fine again -> buys at 1 pm again by itself
            past["main"] = _past("13", 0.3, main)
            text = "\n".join(learn.daily(pd.Timestamp("2026-11-12 16:30", tz=NY), done, past))
            assert "🔓 1-2 pm isn't losing on the past prices anymore" in text, text
            assert not learn.blocked("hour=13") and learn.blocked("hour=14", "lottery")
            # /forget the lottery rule -> never learned again
            assert "Forgot the newest rule: skip buying 🎰 Lottery tickets at 2-3 pm" in learn.answer("/forget")
            text = "\n".join(learn.daily(pd.Timestamp("2026-11-13 16:30", tz=NY), done, past))
            assert not learn.blocked("hour=14", "lottery") and "Lottery tickets bought" not in text, text
            # no download when the past check isn't needed: few tickets -> just the ⏰ lines
            os.remove(C.LEARNED_RULES_FILE)
            learn.PAST["main"] = learn.PAST["lottery"] = lambda: 1 / 0
            text = "\n".join(learn.daily(pd.Timestamp("2026-11-13 16:30", tz=NY), done.head(3), {}))
            assert "not enough finished tickets yet" in text and "Today I learned" not in text
        finally:
            learn.PAST = {"main": learn.past_hours_main, "lottery": learn.past_hours_lottery}
            os.chdir(old)


def test_never_closes_every_hour():
    old = os.getcwd()
    with tempfile.TemporaryDirectory() as d:
        os.chdir(d)
        try:
            lots = C.LEARN_HOURS["lottery"]
            past = {"main": pd.DataFrame(columns=["hour", "r"]), "lottery": pd.DataFrame(
                [{"hour": h, "r": -0.2 - 0.1 * i} for i, h in enumerate(lots) for _ in range(20)])}
            done = _by_hour([(h, -0.1 - 0.4 * i) for i, h in enumerate(lots) for _ in range(10)], C.LOTTERY_NAME)
            for night in range(10):        # 10 nights in a row, every hour looks bad
                learn.daily(pd.Timestamp("2026-11-09 16:30", tz=NY) + pd.Timedelta(days=night), done, past)
            skipped = [r["value"] for r in learn._load()["rules"]]
            assert len(lots) - len(skipped) == C.LEARN_KEEP_OPEN, skipped
            assert all(not learn.blocked(f"hour={h}", "lottery") for h in lots if h not in skipped)
        finally:
            os.chdir(old)


def test_lottery_skips_a_learned_hour_and_saves_notes():
    sent = []
    old = os.getcwd()
    C.LOTTERY_ON = True
    with tempfile.TemporaryDirectory() as d:
        os.chdir(d)
        try:
            spy = fake_bars([100.0] * 6 + [100 + 0.2 * i for i in range(1, 40)])
            day = spy.index[-1].normalize()
            bot.data.intraday = lambda tickers, **k: {"SPY": spy}
            bot.send = lambda text: sent.append(text) or True
            learn._save({"rules": [{"key": "hour", "value": "10", "group": "lottery", "auto": True}],
                         "waiting": None, "declined": []})
            args = dict(get_dates=lambda t: [f"{day:%Y-%m-%d}"], get_chain=lambda t, e, s: _cheap_chain(s))
            bot.lottery_run(ts=day + pd.Timedelta(hours=10, minutes=30), **args)
            assert not sent and not len(bot.load_tickets())             # 10 am is skipped, quietly
            bot.lottery_run(ts=day + pd.Timedelta(hours=11, minutes=0), **args)
            df = bot.load_tickets()
            assert len(sent) == 1 and len(df) == 1 and "hour=11" in df["notes"].iloc[0]
        finally:
            C.LOTTERY_ON = False
            os.chdir(old)


def test_lottery_past_prices_give_hours_and_scores():
    spy = fake_bars([100.0] * 6 + [100 + 0.1 * i for i in range(1, 80)], days=2)
    vix = spy.copy()
    vix[["Open", "High", "Low", "Close"]] = 15.0
    tab = backtest.lottery_past(spy, vix)
    assert set(tab["hour"]) == set(C.LEARN_HOURS["lottery"]), set(tab["hour"])
    assert len(tab) == 3 * 26 and tab["r"].min() >= -1.1 and tab["r"].max() > 0   # the rising day wins some


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
