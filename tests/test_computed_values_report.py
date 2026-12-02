"""Acceptance test of story 2: one row per step, with every variant ever tried counted."""

from investment_bot.report import STEPS, load_markets, run_progression
from tests.test_validation_report import synthetic_data


def test_the_report_shows_one_row_per_step_with_trials_accumulated(tmp_path):
    root = synthetic_data(tmp_path)
    markets = load_markets(root, funding_from_reconstruction={"PF_BBBUSD"})

    report = run_progression(markets, root=root, steps_to_run=STEPS[:3])

    steps = report["steps"]
    assert [s["step"] for s in steps] == ["baseline", "+ regime", "+ funding"]
    assert [s["variants"] for s in steps] == [12, 24, 48]
    assert [s["trials_so_far"] for s in steps] == [12, 36, 84]
    for step in steps:
        for key in ("verdict", "net_profit_unseen", "max_drawdown_unseen", "deflated_sharpe", "pbo", "trades_per_month"):
            assert key in step


def test_the_progression_is_reproducible(tmp_path):
    root = synthetic_data(tmp_path)
    first = run_progression(load_markets(root, funding_from_reconstruction={"PF_BBBUSD"}), root=root, steps_to_run=STEPS[:3])
    second = run_progression(load_markets(root, funding_from_reconstruction={"PF_BBBUSD"}), root=root, steps_to_run=STEPS[:3])
    assert first == second


def test_the_full_progression_adds_open_interest_and_cross_market_families():
    assert [name for name, _ in STEPS] == ["baseline", "+ regime", "+ funding", "+ open interest", "+ cross-market",
                                           "baseline + funding only", "baseline + open interest only",
                                           "baseline + cross-market only", "baseline + BTC exposure limit",
                                           "baseline + open interest + BTC exposure limit"]
    assert [len(settings) * 12 for _, settings in STEPS] == [12, 24, 48, 96, 192, 24, 24, 24, 24, 48]
