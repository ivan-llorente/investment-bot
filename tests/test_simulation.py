"""Replaying history with Kraken's costs (story 1, rule 1)."""

import pytest

from investment_bot.simulation import Bar, KrakenCosts, MarketHistory, simulate
from investment_bot.strategy import RiskRules, TrendParams

PARAMS = TrendParams(horizons=(1,), stop_atr=2.0, trail_atr=3.0, atr_period=2, time_exit_days=1000)
NO_COSTS = KrakenCosts(taker_fee=0.0, slippage=0.0)


def day(i):
    return f"2024-01-{i + 1:02d}" if i < 31 else f"2024-02-{i - 30:02d}"


def flat_bars(n, price=100.0, spread=1.0):
    return [Bar(day(i), price, price + spread, price - spread, price) for i in range(n)]


def market(bars, funding=None):
    return MarketHistory(symbol="TEST", bars=bars, funding=funding or {}, sources={b.day: "test" for b in bars})


class Always:
    """A strategy stub that always wants the same direction."""

    def __init__(self, side):
        self.side = side

    def __call__(self, closes, horizons):
        return self.side if len(closes) > 3 else 0


def test_a_round_trip_pays_the_taker_fee_and_slippage_on_both_sides():
    bars = flat_bars(10)
    costs = KrakenCosts(taker_fee=0.0005, slippage=0.001)

    result = simulate({"TEST": market(bars)}, PARAMS, RiskRules(), costs, initial_equity=100.0, signal=Always(1))

    trade = result.trades[0]
    assert trade.fees == pytest.approx(trade.quantity * 100.0 * 0.0005 * 2, rel=1e-2)
    assert trade.slippage == pytest.approx(trade.quantity * 100.0 * 0.001 * 2, rel=1e-2)
    assert result.final_equity == pytest.approx(100.0 - trade.fees - trade.slippage, rel=1e-6)


def test_holding_a_long_position_pays_positive_funding_every_day():
    bars = flat_bars(20)
    funding = {b.day: 0.0001 for b in bars}  # 0.01% per day, longs pay

    result = simulate({"TEST": market(bars, funding)}, PARAMS, RiskRules(), NO_COSTS, initial_equity=100.0, signal=Always(1))

    trade = result.trades[0]
    assert trade.funding == pytest.approx(trade.quantity * 100.0 * 0.0001 * trade.days_held)
    assert result.final_equity == pytest.approx(100.0 - trade.funding)


def test_a_short_position_receives_positive_funding():
    bars = flat_bars(20)
    funding = {b.day: 0.0001 for b in bars}

    result = simulate({"TEST": market(bars, funding)}, PARAMS, RiskRules(), NO_COSTS, initial_equity=100.0, signal=Always(-1))

    assert result.trades[0].funding < 0
    assert result.final_equity > 100.0


def test_a_stop_reached_during_the_day_is_filled_at_its_level():
    bars = flat_bars(6) + [Bar(day(6), 100.0, 100.5, 90.0, 92.0)] + flat_bars(3, price=92.0)

    result = simulate({"TEST": market(bars)}, PARAMS, RiskRules(), NO_COSTS, initial_equity=100.0, signal=Always(1))

    trade = result.trades[0]
    assert trade.exit_reason == "stop"
    assert trade.exit_price == pytest.approx(trade.stop_at_exit)
    assert trade.exit_price > 90.0


def test_a_price_gap_through_the_stop_is_filled_at_the_open():
    bars = flat_bars(6) + [Bar(day(6), 80.0, 81.0, 79.0, 80.0)] + flat_bars(3, price=80.0)

    result = simulate({"TEST": market(bars)}, PARAMS, RiskRules(), NO_COSTS, initial_equity=100.0, signal=Always(1))

    trade = result.trades[0]
    assert trade.exit_reason == "stop"
    assert trade.exit_price == pytest.approx(80.0)


def test_the_trailing_stop_only_moves_in_favour_of_the_position():
    up = [Bar(day(6 + i), 100.0 + 5 * i, 101.0 + 5 * i, 99.0 + 5 * i, 100.0 + 5 * i) for i in range(5)]
    down = [Bar(day(11 + i), 118.0 - i, 119.0 - i, 117.0 - i, 118.0 - i) for i in range(2)]
    bars = flat_bars(6) + up + down

    result = simulate({"TEST": market(bars)}, PARAMS, RiskRules(), NO_COSTS, initial_equity=100.0, signal=Always(1))

    stops = result.trades[0].stop_history
    assert stops == sorted(stops)


def test_a_gap_beyond_the_liquidation_level_loses_the_position_margin():
    bars = flat_bars(6) + [Bar(day(6), 30.0, 31.0, 29.0, 30.0)] + flat_bars(3, price=30.0)
    rules = RiskRules(risk_per_trade=0.5)  # oversized on purpose so that the leverage cap binds

    result = simulate({"TEST": market(bars)}, PARAMS, rules, NO_COSTS, initial_equity=100.0, signal=Always(1))

    trade = result.trades[0]
    assert trade.exit_reason == "liquidation"
    margin = trade.quantity * trade.entry_price / rules.max_leverage
    assert trade.pnl == pytest.approx(-margin)


def test_daily_equity_is_recorded_for_every_day():
    bars = flat_bars(10)

    result = simulate({"TEST": market(bars)}, PARAMS, RiskRules(), NO_COSTS, initial_equity=100.0, signal=Always(0))

    assert [d for d, _ in result.equity] == [b.day for b in bars]
    assert all(e == 100.0 for _, e in result.equity)


def zigzag(n, scale=1.0):
    """Prices that move together: every day the same return, alternating up and down around a slow rise."""
    price, bars = 100.0 * scale, []
    for i in range(n):
        o = price
        price = price * (1.03 if i % 2 else 0.98)
        bars.append(Bar(day(i), o, max(o, price) * 1.001, min(o, price) * 0.999, price))
    return bars


def btc_and_alt(alt_bars):
    return {
        "PF_XBTUSD": MarketHistory("PF_XBTUSD", zigzag(40), {}, {}),
        "ALT": MarketHistory("ALT", alt_bars, {}, {}),
    }


def entry_exposure(result):
    first = {}
    for t in sorted(result.trades, key=lambda t: t.entry_day):
        first.setdefault(t.symbol, t)
    return {s: t.side * t.quantity * t.entry_price for s, t in first.items()}


def test_without_a_btc_limit_two_markets_that_move_with_btc_add_up_their_exposure():
    result = simulate(btc_and_alt(zigzag(40, 0.5)), PARAMS, RiskRules(), NO_COSTS, 100.0, signal=Always(1))

    assert sum(entry_exposure(result).values()) > 30.0


def test_the_btc_limit_shrinks_a_new_position_so_the_exposure_to_btc_stays_within_it():
    rules = RiskRules(btc_exposure_limit=0.3, beta_window=5)

    result = simulate(btc_and_alt(zigzag(40, 0.5)), PARAMS, rules, NO_COSTS, 100.0, signal=Always(1))

    exposure = entry_exposure(result)
    assert set(exposure) == {"PF_XBTUSD", "ALT"}
    assert sum(exposure.values()) == pytest.approx(30.0, rel=0.05)


class LongBtcShortAlt:

    def __call__(self, closes, horizons):
        return 0 if len(closes) <= 3 else (1 if closes[0] > 60 else -1)


def test_a_position_that_offsets_the_exposure_to_btc_is_not_shrunk():
    rules = RiskRules(btc_exposure_limit=0.3, beta_window=5)
    unlimited = simulate(btc_and_alt(zigzag(40, 0.5)), PARAMS, RiskRules(), NO_COSTS, 100.0, signal=LongBtcShortAlt())

    result = simulate(btc_and_alt(zigzag(40, 0.5)), PARAMS, rules, NO_COSTS, 100.0, signal=LongBtcShortAlt())

    assert entry_exposure(result)["ALT"] == pytest.approx(entry_exposure(unlimited)["ALT"])


from investment_bot.triggers import Candle, IntradayBar  # noqa: E402


def intraday_day(d, opens, fire_at=None, swing_low=95.0, lows=None):
    """Six 4-hour bars for day d; the trigger fires on bar `fire_at` (long)."""
    bars = []
    for k, o in enumerate(opens):
        low = (lows or {}).get(k, o - 0.5)
        bars.append(IntradayBar(Candle(f"{d}T{4 * k:02d}:00:00Z", o, o + 0.5, low, o), k == fire_at, False,
                                swing_low, o + 0.5))
    return bars


def triggered(bars, schedule):
    """schedule: day index -> (fire_at, lows)"""
    out = {}
    for i, b in enumerate(bars):
        fire_at, lows = schedule.get(i, (None, None))
        out[b.day] = intraday_day(b.day, [b.open] * 6, fire_at, lows=lows)
    return {"TEST": out}


def test_with_a_trigger_the_entry_waits_for_it_and_fills_at_the_next_four_hour_open():
    bars = flat_bars(20)

    result = simulate({"TEST": market(bars)}, PARAMS, RiskRules(), NO_COSTS, 100.0, signal=Always(1),
                      intraday=triggered(bars, {8: (2, None)}))

    trade = result.trades[0]
    assert trade.entry_day == day(8)
    assert trade.entry_time == f"{day(8)}T12:00:00Z"


def test_without_a_trigger_there_is_no_trade():
    bars = flat_bars(20)

    result = simulate({"TEST": market(bars)}, PARAMS, RiskRules(), NO_COSTS, 100.0, signal=Always(1),
                      intraday=triggered(bars, {}))

    assert result.trades == []


def test_a_trigger_on_the_last_candle_of_the_day_fills_at_the_next_day_open():
    bars = flat_bars(20)

    result = simulate({"TEST": market(bars)}, PARAMS, RiskRules(), NO_COSTS, 100.0, signal=Always(1),
                      intraday=triggered(bars, {8: (5, None)}))

    assert result.trades[0].entry_day == day(9)


def test_the_structural_stop_goes_behind_the_recent_low_but_never_closer_than_half_an_atr():
    bars = flat_bars(20)  # daily ATR is 2 (high - low)

    far = simulate({"TEST": market(bars)}, PARAMS, RiskRules(), NO_COSTS, 100.0, signal=Always(1),
                   intraday=triggered(bars, {8: (2, None)}), structural_stop=True)
    assert far.trades[0].stop_history[0] == 95.0

    near = {"TEST": {d: [IntradayBar(b.candle, b.long_trigger, b.short_trigger, 99.9, b.swing_high) for b in day_bars]
                     for d, day_bars in triggered(bars, {8: (2, None)})["TEST"].items()}}
    close_stop = simulate({"TEST": market(bars)}, PARAMS, RiskRules(), NO_COSTS, 100.0, signal=Always(1),
                          intraday=near, structural_stop=True)
    assert close_stop.trades[0].stop_history[0] == 99.0


def test_on_the_entry_day_only_the_candles_after_the_entry_can_hit_the_stop():
    bars = [Bar(day(i), 100, 101, 80 if i == 8 else 99, 100) for i in range(20)]  # day 8 dips to 80...
    lows = {0: 80.0}  # ...but before the entry, in its first 4-hour candle

    result = simulate({"TEST": market(bars)}, PARAMS, RiskRules(), NO_COSTS, 100.0, signal=Always(1),
                      intraday=triggered(bars, {8: (2, lows)}))

    assert result.trades[0].exit_reason != "stop" or result.trades[0].exit_day != day(8)


def test_entries_are_sized_so_the_forecast_volatility_of_the_portfolio_stays_on_its_annual_target():
    bars, price = [], 100.0
    for i in range(50):
        o = price
        price = price * (1.02 if i % 2 else 1 / 1.02)
        bars.append(Bar(day(i), o, max(o, price), min(o, price), price))
    late = type("Late", (), {"__call__": lambda self, closes, horizons: 1 if len(closes) > 30 else 0})()
    wide = TrendParams(horizons=(1,), stop_atr=50.0, trail_atr=50.0, atr_period=2, time_exit_days=1000)

    generous = RiskRules(risk_per_trade=0.5)  # so that only the volatility target limits the size

    result = simulate({"TEST": market(bars)}, wide, generous, NO_COSTS, 100.0, signal=late)

    trade = result.trades[0]
    daily_vol = 0.0198  # returns of +2% and -1.96%
    assert trade.quantity * trade.entry_price / 100.0 * daily_vol == pytest.approx(0.10 / 365 ** 0.5, rel=0.05)


def test_a_simulation_that_starts_on_a_date_uses_the_earlier_history_only_to_warm_up():
    bars = flat_bars(30)

    result = simulate({"TEST": market(bars)}, PARAMS, RiskRules(), NO_COSTS, 100.0, signal=Always(1), trade_from=day(20))

    assert result.trades and all(t.entry_day >= day(20) for t in result.trades)
    assert result.equity[0][0] == day(0)


def limit_day(d, closes, lows, fire_at):
    """Six 4-hour bars that open at 100; the trigger fires (long) on bar `fire_at`."""
    return [IntradayBar(Candle(f"{d}T{4 * k:02d}:00:00Z", 100.0, 100.5, lows[k], closes[k]), k == fire_at, False,
                        95.0, 100.5) for k in range(6)]


def limit_market(day8_lows, day8_opens=None):
    bars = flat_bars(20)
    out = {b.day: intraday_day(b.day, [b.open] * 6) for b in bars}
    lows = day8_lows
    out[day(8)] = [IntradayBar(Candle(f"{day(8)}T{4 * k:02d}:00:00Z", (day8_opens or [100.0] * 6)[k], 100.5, lows[k],
                                      100.2), k == 1, False, 95.0, 100.5) for k in range(6)]
    return bars, {"TEST": out}


MAKER = KrakenCosts(taker_fee=0.0005, slippage=0.001, maker_fee=0.0002)


def test_a_limit_entry_rests_at_the_trigger_close_and_pays_the_maker_fee_without_slippage():
    # trigger on bar 1 (close 100.2); bar 2 opens above the limit and then trades below it
    bars, intraday = limit_market([99.5, 99.5, 100.0, 99.5, 99.5, 99.5], day8_opens=[100.0, 100.0, 100.4, 100.0, 100.0, 100.0])

    result = simulate({"TEST": market(bars)}, PARAMS, RiskRules(), MAKER, 100.0, signal=Always(1),
                      intraday=intraday, entry_order="limit")

    t = result.trades[0]
    assert t.entry_time == f"{day(8)}T08:00:00Z" and t.entry_price == 100.2
    assert t.slippage == pytest.approx(t.quantity * t.exit_price * 0.001)  # only the exit slips
    assert t.fees == pytest.approx(t.quantity * 100.2 * 0.0002 + t.quantity * t.exit_price * 0.0005)


def test_a_limit_entry_that_the_price_never_reaches_is_cancelled():
    bars, intraday = limit_market([99.5, 99.5, 100.3, 100.3, 100.3, 100.3], day8_opens=[100.0, 100.0] + [100.4] * 4)

    result = simulate({"TEST": market(bars)}, PARAMS, RiskRules(), MAKER, 100.0, signal=Always(1),
                      intraday={"TEST": {d: v for d, v in intraday["TEST"].items() if d <= day(8)}}, entry_order="limit")

    assert result.trades == []


def test_when_the_market_opens_through_the_limit_it_fills_at_once_as_a_taker():
    bars, intraday = limit_market([99.5] * 6, day8_opens=[100.0, 100.0, 100.0, 100.0, 100.0, 100.0])

    result = simulate({"TEST": market(bars)}, PARAMS, RiskRules(), MAKER, 100.0, signal=Always(1),
                      intraday=intraday, entry_order="limit")

    t = result.trades[0]
    assert t.entry_price == 100.0 and t.entry_time == f"{day(8)}T08:00:00Z"
    assert t.slippage > t.quantity * t.exit_price * 0.001 * 0.99  # entry and exit both slip


def test_a_stopped_configuration_closes_its_positions_and_opens_no_more():
    bars = flat_bars(30)

    result = simulate({"TEST": market(bars)}, PARAMS, RiskRules(), NO_COSTS, 100.0, signal=Always(1),
                      halt_from=day(15), halt_policy="close")

    assert any(t.exit_reason == "stopped" and t.exit_day == day(15) for t in result.trades)
    assert all(t.entry_day < day(15) for t in result.trades)


def test_a_frozen_configuration_keeps_its_positions_with_their_stops_but_opens_no_more():
    bars = flat_bars(30)

    result = simulate({"TEST": market(bars)}, PARAMS, RiskRules(), NO_COSTS, 100.0, signal=Always(1),
                      halt_from=day(15), halt_policy="freeze")

    assert not any(t.exit_reason == "stopped" for t in result.trades)
    assert all(t.entry_day < day(15) for t in result.trades)
