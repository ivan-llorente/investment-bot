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


def test_new_positions_shrink_when_the_portfolio_has_been_more_volatile_than_its_target():
    from investment_bot.strategy import volatility_scale

    calm = [100.0 * (1.0001 ** i) for i in range(61)]
    swings = [100.0 * (1.02 if i % 2 else 0.98) for i in range(61)]
    rules = RiskRules()

    assert volatility_scale(calm, rules) == 1.0
    assert volatility_scale(swings, rules) < 0.2


def test_the_volatility_target_follows_from_the_live_loss_limit():
    assert RiskRules().volatility_target == 0.05
