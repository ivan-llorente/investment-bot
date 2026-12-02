"""Computed values as specialists that can only reduce or veto a baseline trade (story 2)."""

import pytest

from investment_bot.simulation import Bar, KrakenCosts, MarketHistory, simulate
from investment_bot.specialists import (
    ReviewContext,
    efficiency_ratio,
    funding_opinion,
    funding_zscore,
    regime_opinion,
    volatility_ratio,
)
from investment_bot.strategy import RiskRules, TrendParams


def context(wanted=1, closes=None, funding=None):
    closes = closes or [100 + i for i in range(120)]
    return ReviewContext(
        symbol="PF_XBTUSD",
        wanted=wanted,
        highs=[c + 1 for c in closes],
        lows=[c - 1 for c in closes],
        closes=closes,
        funding=funding or [0.0001] * 120,
    )


def test_a_clean_trend_has_an_efficiency_ratio_of_one():
    assert efficiency_ratio([100 + i for i in range(30)], 20) == pytest.approx(1.0)


def test_noise_has_a_low_efficiency_ratio():
    zigzag = [100 + (i % 2) * 2 for i in range(30)]
    assert efficiency_ratio(zigzag, 20) < 0.1


def test_noise_vetoes_an_entry():
    # Story 2: efficiency ratio over 20 days of 0.15 (mostly noise) -> not opened.
    closes = [100 + (i % 2) * 2 + i * 0.01 for i in range(120)]
    opinion = regime_opinion(context(closes=closes), er_threshold=0.25)
    assert efficiency_ratio(closes, 20) < 0.25
    assert opinion.multiplier == 0.0
    assert opinion.verdict == "veto"


def test_a_volatility_spike_reduces_the_size():
    calm = [100 + i * 0.5 for i in range(110)]
    spike = calm + [calm[-1] + (8 if i % 2 else -6) + i for i in range(10)]
    assert volatility_ratio(spike) > 1
    opinion = regime_opinion(context(closes=spike), er_threshold=0.0)
    assert 0 < opinion.multiplier < 1


def test_euphoria_vetoes_a_long():
    # Story 2: funding 2.8 standard deviations above its 90-day average -> long not opened.
    funding = [0.0001 + (0.00001 if i % 2 else -0.00001) for i in range(119)] + [0.0001 + 2.8 * 0.00001]
    assert funding_zscore(funding) == pytest.approx(2.8, rel=0.05)
    assert funding_opinion(context(wanted=1, funding=funding), z_threshold=2.5).verdict == "veto"


def test_euphoria_does_not_veto_a_short():
    funding = [0.0001 + (0.00001 if i % 2 else -0.00001) for i in range(119)] + [0.00013]
    assert funding_opinion(context(wanted=-1, funding=funding), z_threshold=2.5).multiplier == 1.0


def test_the_funding_score_only_uses_what_was_known_at_the_close():
    funding = [0.0001] * 89 + [0.0002]
    later = funding + [0.05]  # a future value must not change today's score
    assert funding_zscore(funding) == funding_zscore(later[: len(funding)])


# The review inside the simulation


def flat_bars(n):
    return [Bar(f"2024-{1 + i // 28:02d}-{1 + i % 28:02d}", 100.0, 101.0, 99.0, 100.0) for i in range(n)]


def always_long(closes, horizons):
    return 1 if len(closes) > 3 else 0


def run(review):
    bars = flat_bars(10)
    m = MarketHistory("TEST", bars, {}, {b.day: "test" for b in bars})
    params = TrendParams(horizons=(1,), stop_atr=2.0, trail_atr=3.0, atr_period=2, time_exit_days=1000)
    return simulate({"TEST": m}, params, RiskRules(), KrakenCosts(0.0, 0.0), 100.0, signal=always_long, review=review)


def test_a_veto_means_no_trade_is_opened():
    from investment_bot.specialists import Opinion

    result = run(lambda ctx: [Opinion("funding", {"z": 2.8}, 0.0, "veto")])
    assert result.trades == []


def test_the_trade_records_the_opinions_behind_its_size():
    from investment_bot.specialists import Opinion

    opinions = [Opinion("regime", {"efficiency_ratio": 0.6}, 1.0, "agree"), Opinion("funding", {"z": 1.0}, 0.6, "reduce")]
    reduced = run(lambda ctx: opinions)
    full = run(None)

    assert reduced.trades[0].quantity == pytest.approx(full.trades[0].quantity * 0.6)
    assert reduced.trades[0].opinions == opinions


def test_no_specialist_creates_a_trade():
    from investment_bot.specialists import Opinion

    bars = flat_bars(10)
    m = MarketHistory("TEST", bars, {}, {b.day: "test" for b in bars})
    params = TrendParams(horizons=(1,), atr_period=2)
    result = simulate({"TEST": m}, params, RiskRules(), KrakenCosts(0.0, 0.0), 100.0,
                      signal=lambda c, h: 0, review=lambda ctx: [Opinion("regime", {}, 1.0, "agree")])
    assert result.trades == []
