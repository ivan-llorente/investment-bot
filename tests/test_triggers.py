"""Entry triggers on 4-hour candles (story 2: the design document's setup, trigger and filters)."""

from investment_bot.triggers import Candle, breakout, pullback, resample


def hour(i):
    return f"2024-01-{1 + i // 24:02d}T{i % 24:02d}:00:00Z"


def candles(closes, spread=0.5):
    out, previous = [], closes[0]
    for i, c in enumerate(closes):
        out.append(Candle(hour(i), previous, max(previous, c) + spread, min(previous, c) - spread, c))
        previous = c
    return out


def test_four_hour_candles_join_hourly_candles_from_midnight_utc():
    hourly = candles([1, 2, 3, 4, 5, 6, 7, 8])

    four = resample(hourly, 4)

    assert [c.time for c in four] == ["2024-01-01T00:00:00Z", "2024-01-01T04:00:00Z"]
    assert (four[0].open, four[0].close, four[0].high, four[0].low) == (1, 4, 4.5, 0.5)


def test_a_long_pullback_fires_when_a_rising_market_dips_to_its_average_and_closes_back_above():
    rising = [100 + i for i in range(30)]
    bars = candles(rising)
    dip = Candle("2024-01-02T06:00:00Z", 129, 130, 110, 131)

    flags = pullback(bars + [dip])

    assert flags[-1].long_trigger and not flags[-1].short_trigger
    assert not any(f.long_trigger for f in flags[:-1])
    assert flags[-1].swing_low == 110


def test_a_long_breakout_needs_compressed_volatility_before_the_break():
    calm = [100 + (0.1 if i % 2 else -0.1) for i in range(140)]
    bars = candles(calm, spread=0.05)
    break_up = Candle("2024-01-06T20:00:00Z", 100, 104, 100, 103)

    assert breakout(bars + [break_up])[-1].long_trigger



def test_no_breakout_when_volatility_was_not_compressed():
    swings = [100 + (5 if i % 2 else -5) * (1 + i / 140) for i in range(140)]
    big_break = Candle("2024-01-06T20:00:00Z", 100, 120, 100, 119)

    assert not breakout(candles(swings) + [big_break])[-1].long_trigger


def test_confirmations_volume_rsi_and_a_one_hour_higher_high_are_recorded_on_each_pullback():
    from investment_bot.triggers import confirm, rsi

    assert rsi([100 + i for i in range(30)])[-1] == 100.0
    assert rsi([100 - i for i in range(30)])[-1] == 0.0

    quiet = [Candle(hour(i), 100, 101, 99, 100, volume=10) for i in range(25)]
    loud = Candle(hour(25), 100, 101, 99, 100, volume=50)
    bars = confirm(pullback(quiet + [loud]), quiet + [loud], hourly=None)
    assert bars[-1].confirmations["volume"] == (True, True)
    assert "one_hour" not in bars[-1].confirmations


def test_a_trigger_can_require_a_number_of_confirmations():
    from investment_bot.triggers import IntradayBar, require

    c = Candle(hour(0), 1, 1, 1, 1)
    bar = IntradayBar(c, True, False, 1, 1, {"volume": (True, False), "rsi": (False, False), "one_hour": (True, True)})

    assert require([bar], ["volume"], 1)[0].long_trigger
    assert not require([bar], ["rsi"], 1)[0].long_trigger
    assert require([bar], ["volume", "rsi", "one_hour"], 2)[0].long_trigger
    assert not require([bar], ["volume", "rsi", "one_hour"], 2)[0].short_trigger
