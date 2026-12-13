"""Checks for the ⏩ Early Breakout skill (no internet):  python tests/test_early_breakout.py"""
import os
import sys
import tempfile

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_bot import C, bot, fake_bars, skill  # noqa: E402


def test_early_breakout_15_minute_box_at_10am():
    """⏩ Early Breakout (2026-12-12, PRACTICE): same rules as Morning Breakout, but a 15-minute box
    (9:30-9:45) and it looks from 10:00. Its own skill: own name, own score, runs once a day."""
    assert C.EARLY_ON and C.EARLY_NAME == "Early Breakout" and C.EARLY_BOX_END == "09:45"
    assert (C.EARLY_SCAN_START, C.EARLY_SCAN_END) == ("10:00", "11:30")
    up = [100.0] * 3 + [100 + 0.2 * i for i in range(1, 40)]
    market = {"AAPL": fake_bars(up), "SPY": fake_bars(up)}
    day = market["AAPL"].index[-1].normalize()
    at = lambda h, m: day + pd.Timedelta(hours=h, minutes=m)
    s = skill.look(market["AAPL"], at(10, 0), C.EARLY_BOX_END)
    assert s and s["box_high"] == 100.05 and s["price"] > s["box_high"], s
    assert skill.look(market["AAPL"], at(9, 40), C.EARLY_BOX_END) is None        # box not finished yet
    found = skill.find(market, at(10, 0), box_end=C.EARLY_BOX_END)
    assert found and all(f["side"] == "call" for f in found)
    assert skill.find(market, at(10, 0)) == []                                    # the normal 30-min box: too early
    assert skill.look(market["AAPL"], at(10, 30))["box_high"] == skill.look(market["AAPL"], at(10, 30), "10:00")["box_high"]
    sent = []
    old = os.getcwd()
    with tempfile.TemporaryDirectory() as d:
        os.chdir(d)
        try:
            open("stocks.txt", "w").write("AAPL\n")
            bot.data.intraday = lambda tickers, **k: market
            bot.data.expirations = lambda t: [f"{day + pd.Timedelta(days=3):%Y-%m-%d}"]
            bot.data.chain = lambda t, e, s: pd.DataFrame({"contractSymbol": ["X"], "strike": [101.0],
                                                           "bid": [1.95], "ask": [2.00], "openInterest": [5000]})
            bot.data.earnings_dates = lambda t: []
            bot.data.jumpiness = lambda t: 0.6
            bot.send = lambda text: sent.append(text) or True
            bot.early_scan(ts=at(9, 45))                                          # too early: nothing
            assert sent == []
            bot.early_scan(ts=at(10, 0))
            assert len(sent) == 1 and "Early Breakout" in sent[0] and "TICKET 1: AAPL Call" in sent[0], sent
            assert "PRACTICE" in sent[0] and "Morning Breakout" not in sent[0], sent[0]
            bot.early_scan(ts=at(10, 15))                                         # only once a day
            assert len(sent) == 1
            df = bot.load_tickets()
            assert len(df) and set(df["skill"]) == {"Early Breakout"} and set(df["status"]) == {"open"}, df
            assert bot._state().get("scanned") is None                            # the 10:15 Morning Breakout still runs
            bot.scan(ts=at(10, 30))
            assert len(sent) == 2 and "Morning Breakout" in sent[1] and "Early Breakout" not in sent[1], sent[1]
            C.EARLY_ON = False                                                    # the off switch works
            bot._save_state({})
            bot.early_scan(ts=at(10, 0))
            assert len(sent) == 2
        finally:
            C.EARLY_ON = True
            os.chdir(old)


if __name__ == "__main__":
    test_early_breakout_15_minute_box_at_10am()
    print("ok early breakout")
