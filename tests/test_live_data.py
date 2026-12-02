"""Live data for the simulation (story 3, rules 1 and 3): only closed candles, and stale markets are spotted."""

from investment_bot.live_data import fetch_all, stale_markets

DAY, HOUR = 86_400, 3_600
MIDNIGHT = 1_764_633_600  # 2025-12-02T00:00:00Z
NOW = MIDNIGHT + 10 * HOUR + 30 * 60  # 10:30


def candle(seconds, close=100.0):
    return {"time": seconds * 1000, "open": 100, "high": 101, "low": 99, "close": close, "volume": 5}


class FakeKraken:
    def __init__(self, last_hour_open=MIDNIGHT + 8 * HOUR):
        self.last_hour_open = last_hour_open

    def get_json(self, url, params):
        if url.endswith("/1d"):
            day0 = (NOW // DAY) * DAY
            return {"candles": [candle(day0 - 2 * DAY), candle(day0 - DAY), candle(day0)], "more_candles": False}
        if url.endswith("/1h"):
            return {"candles": [candle(self.last_hour_open - HOUR), candle(self.last_hour_open),
                                candle(self.last_hour_open + HOUR)], "more_candles": False}
        if url.endswith("/historical-funding-rates"):
            return {"rates": [{"timestamp": "2025-12-01T08:00:00.000Z", "relativeFundingRate": 0.00001}]}
        if url.endswith("/open-interest"):
            return {"result": {"timestamp": [(NOW // DAY) * DAY - DAY], "data": [["1", "2", "0.5", "1.5"]]}}
        if url.endswith("/tickers"):
            return {"tickers": [{"symbol": "PF_XBTUSD", "bid": 99.9, "ask": 100.1}]}
        raise AssertionError(url)


def test_only_candles_whose_period_has_ended_are_used():
    m = fetch_all(["PF_XBTUSD"], FakeKraken().get_json, NOW, trade_from_s=NOW)["PF_XBTUSD"]

    assert [b.day for b in m.history.bars] == ["2025-11-30", "2025-12-01"]  # today's daily candle is still open
    assert [c.time[11:16] for c in m.hourly] == ["07:00", "08:00", "09:00"]  # 10:00 to 11:00 is still open
    assert m.last_hourly_close_utc == "2025-12-02T10:00:00Z"
    assert m.history.open_interest == {"2025-12-01": 1.5}
    assert (m.bid, m.ask) == (99.9, 100.1)


def test_a_market_whose_hourly_data_stopped_is_stale():
    fresh = fetch_all(["PF_XBTUSD"], FakeKraken().get_json, NOW, trade_from_s=NOW)
    late = fetch_all(["PF_XBTUSD"], FakeKraken(last_hour_open=MIDNIGHT + 5 * HOUR).get_json, NOW, trade_from_s=NOW)

    assert stale_markets(fresh, NOW) == {}
    assert stale_markets(late, NOW) == {"PF_XBTUSD": "2025-12-02T07:00:00Z"}
