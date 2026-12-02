"""Judging a strategy only on data it never saw, and only if it is unlikely to be luck (story 1, rules 2, 3 and 3b)."""

import random

import pytest

from investment_bot.validation import (
    Verdict,
    cpcv_paths,
    cpcv_splits,
    deflated_sharpe,
    judge,
    max_drawdown,
    probability_of_overfitting,
)


def test_max_drawdown_is_the_largest_fall_from_a_previous_peak():
    assert max_drawdown([100, 110, 99, 120, 108]) == pytest.approx(0.10)


def test_combinatorial_splits_test_every_pair_of_groups_and_keep_purged_days_out_of_tuning():
    splits = cpcv_splits(n=600, groups=6, test_groups=2, purge=10, embargo=5)

    assert len(splits) == 15
    for train, test in splits:
        assert not set(train) & set(test)
        for t in test:
            assert all(abs(t - i) > 0 for i in train)
    first_train, first_test = splits[0]  # groups 0 and 1 are tested
    assert 200 not in first_train  # embargoed: right after the tested days
    assert 204 not in first_train
    assert 205 in first_train


def test_the_unseen_periods_form_complete_paths_through_history():
    splits = cpcv_splits(n=600, groups=6, test_groups=2, purge=0, embargo=0)
    paths = cpcv_paths(n=600, groups=6, splits=splits)

    assert len(paths) == 5
    for path in paths:
        assert sorted(i for i, _ in path) == list(range(600))


def test_the_more_variants_tried_the_harder_it_is_to_pass():
    random.seed(1)
    returns = [random.gauss(0.001, 0.01) for _ in range(1000)]
    trial_sharpes_few = [0.05, 0.06, 0.04]
    trial_sharpes_many = [0.05, 0.06, 0.04, 0.0, 0.08, -0.02, 0.03, 0.07, 0.01, 0.09]

    few = deflated_sharpe(returns, trial_sharpes_few)
    many = deflated_sharpe(returns, trial_sharpes_many)

    assert many < few


def test_a_strong_and_steady_strategy_is_unlikely_to_be_luck():
    random.seed(2)
    returns = [random.gauss(0.003, 0.01) for _ in range(1500)]
    assert deflated_sharpe(returns, [0.30, 0.28, 0.29]) > 0.95


def test_overfitting_is_likely_when_the_best_variant_in_tuning_is_the_worst_unseen():
    random.seed(3)
    noise = [[random.gauss(0, 0.01) for _ in range(400)] for _ in range(8)]
    assert probability_of_overfitting(noise, blocks=8) > 0.3


def test_overfitting_is_unlikely_when_one_variant_dominates_everywhere():
    random.seed(4)
    variants = [[random.gauss(0, 0.01) for _ in range(400)] for _ in range(7)]
    variants.append([random.gauss(0.004, 0.01) for _ in range(400)])
    assert probability_of_overfitting(variants, blocks=8) < 0.05


# Scenarios of story 1


def judge_with(**overrides):
    values = dict(unseen_return=0.08, tuning_return=0.10, max_drawdown=0.07, deflated_sharpe=0.97, pbo=0.10)
    values.update(overrides)
    return judge(**values)


def test_a_strategy_that_loses_after_costs_does_not_pass():
    verdict = judge_with(unseen_return=-0.02)
    assert verdict.outcome == "does not pass"
    assert "loses money after costs" in verdict.reasons


def test_a_strategy_tuned_to_the_past_is_caught():
    verdict = judge_with(tuning_return=0.30, unseen_return=-0.05)
    assert verdict.outcome == "does not pass"
    assert "fits the past only" in verdict.reasons


def test_a_profit_that_could_be_luck_is_inconclusive():
    assert judge_with(deflated_sharpe=0.90).outcome == "inconclusive"


def test_likely_overfitting_does_not_pass():
    assert judge_with(pbo=0.25).outcome == "does not pass"


def test_a_profitable_strategy_beyond_the_live_loss_limit_does_not_pass():
    verdict = judge_with(unseen_return=0.30, max_drawdown=0.22)
    assert verdict.outcome == "does not pass"
    assert "drawdown above the 20% live loss limit" in verdict.reasons


def test_a_drawdown_within_the_20_percent_limit_is_accepted():
    assert judge_with(unseen_return=0.25, max_drawdown=0.18).outcome == "passes"


def test_a_strategy_within_every_limit_passes():
    assert judge_with() == Verdict("passes", [])
