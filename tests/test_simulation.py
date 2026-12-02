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
