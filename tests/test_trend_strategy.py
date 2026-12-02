"""The baseline strategy: multi-horizon trend following with the design's risk rules."""

import pytest

from investment_bot.strategy import RiskRules, TrendParams, direction, position_size


def rising(n):
    return [100 + i for i in range(n)]


def test_goes_long_when_every_horizon_has_been_rising():
    assert direction(rising(300), (21, 63, 252)) == 1


def test_goes_short_when_every_horizon_has_been_falling():
    assert direction(list(reversed(rising(300))), (21, 63, 252)) == -1


def test_stays_out_when_the_horizons_disagree():
    closes = rising(280) + [380 - 3 * i for i in range(25)]  # long uptrend, recent month down
    assert direction(closes, (21, 63, 252)) == 0


def test_stays_out_without_enough_history():
    assert direction(rising(100), (21, 63, 252)) == 0


def test_each_trade_risks_at_most_one_percent():
    # Story 1: capital EUR 100 and a stop 5% away -> position EUR 20, hitting the stop loses EUR 1.
    qty = position_size(equity=100, entry=100.0, stop=95.0, rules=RiskRules())
    assert qty * 100.0 == pytest.approx(20.0)
    assert qty * (100.0 - 95.0) == pytest.approx(1.0)


def test_position_never_exceeds_the_eu_retail_leverage_cap():
    qty = position_size(equity=100, entry=100.0, stop=99.9, rules=RiskRules())
    assert qty * 100.0 == pytest.approx(200.0)  # 2:1


def test_twelve_variants_are_tried():
    from investment_bot.strategy import variants

    all_variants = variants()
    assert len(all_variants) == 12
    assert len(set(all_variants)) == 12
    assert TrendParams() in all_variants


SWINGS = [0.02 if i % 2 else -0.02 for i in range(60)]  # daily volatility of 2%
DAILY_TARGET = 0.10 / 365 ** 0.5


def test_a_new_position_is_capped_so_the_forecast_volatility_of_the_portfolio_stays_on_target():
    from investment_bot.strategy import volatility_room

    units = volatility_room({}, {"A": SWINGS}, "A", weight_per_unit=0.01, rules=RiskRules())

    assert units * 0.01 * 0.02 == pytest.approx(DAILY_TARGET)


def test_no_room_when_a_position_that_moves_the_same_way_already_uses_the_target():
    from investment_bot.strategy import volatility_room

    held = DAILY_TARGET / 0.02
    units = volatility_room({"B": held}, {"A": SWINGS, "B": SWINGS}, "A", weight_per_unit=0.01, rules=RiskRules())

    assert units == pytest.approx(0.0, abs=1e-6)


def test_a_position_that_offsets_the_portfolio_gets_more_room():
    from investment_bot.strategy import volatility_room

    held = DAILY_TARGET / 0.02
    opposite = [-r for r in SWINGS]
    units = volatility_room({"B": held}, {"A": SWINGS, "B": opposite}, "A", weight_per_unit=0.01, rules=RiskRules())

    assert units * 0.01 == pytest.approx(2 * held)


def test_the_volatility_target_follows_from_the_live_loss_limit():
    assert RiskRules().volatility_target == 0.10  # Ivan, 2026-12-02: 20% loss limit
