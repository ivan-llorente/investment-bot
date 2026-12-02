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


def test_every_variant_tried_is_kept_with_its_settings_and_results(tmp_path):
    root = synthetic_data(tmp_path)
    markets = load_markets(root, funding_from_reconstruction={"PF_BBBUSD"})

    trials = run_progression(markets, root=root, steps_to_run=STEPS[:3])["trials"]

    assert [t["trial"] for t in trials] == list(range(1, 85))
    assert trials[12]["step"] == "+ regime" and trials[12]["settings"] == {"er_threshold": 0.25}
    for key in ("horizons", "stop_atr", "trail_atr", "full_history_return", "full_history_max_drawdown", "daily_sharpe",
                "trades", "times_chosen_by_cross_validation"):
        assert key in trials[0]


def test_the_progression_is_reproducible(tmp_path):
    root = synthetic_data(tmp_path)
    first = run_progression(load_markets(root, funding_from_reconstruction={"PF_BBBUSD"}), root=root, steps_to_run=STEPS[:3])
    second = run_progression(load_markets(root, funding_from_reconstruction={"PF_BBBUSD"}), root=root, steps_to_run=STEPS[:3])
    assert first == second


def test_the_full_progression_adds_open_interest_and_cross_market_families():
    assert [name for name, _ in STEPS] == ["baseline", "+ regime", "+ funding", "+ open interest", "+ cross-market",
                                           "baseline + funding only", "baseline + open interest only",
                                           "baseline + cross-market only", "baseline + BTC exposure limit",
                                           "baseline + open interest + BTC exposure limit",
                                           "baseline + entry trigger", "baseline + entry trigger + open interest",
                                           "baseline + pullback trigger (ATR stop)",
                                           "baseline + pullback trigger (ATR stop) + open interest",
                                           "baseline + breakout trigger (ATR stop)",
                                           "pullback + open interest + BTC bull/bear regime",
                                           "pullback + volume + open interest", "pullback + rsi + open interest",
                                           "pullback + one-hour turn + open interest",
                                           "pullback + 2 of 3 confirmations + open interest",
                                           "baseline + pullback trigger on 1-hour candles",
                                           "baseline + pullback trigger on 1-hour candles + open interest",
                                           "pullback (4 hours) + open interest, limit entry",
                                           "pullback on 1-hour candles + open interest, limit entry"]
    assert [len(settings) * 12 for _, settings in STEPS] == [12, 24, 48, 96, 192, 24, 24, 24, 24, 48, 48, 96, 12, 24, 12,
                                                             48, 24, 24, 24, 24, 12, 24, 24, 24]


def test_hourly_candles_become_four_hour_trigger_bars_by_day_leaving_out_the_unclosed_day(tmp_path):
    import gzip
    import json as json_

    from investment_bot.report import load_intraday

    root = synthetic_data(tmp_path)
    (root / "data/intraday").mkdir(parents=True)
    with gzip.open(root / "data/intraday/PF_AAAUSD_1h.csv.gz", "wt") as f:
        f.write("time_utc,open,high,low,close,volume,source\n")
        for d in ("2023-06-18", "2023-06-19"):
            for h in range(24):
                f.write(f"{d}T{h:02d}:00:00Z,100,101,99,100,1,kraken\n")
    (root / "data/intraday/manifest.json").write_text(json_.dumps({"downloaded_until_utc": "2023-06-19T10:00:00Z"}))

    intraday = load_intraday(root, load_markets(root, funding_from_reconstruction={"PF_BBBUSD"}))

    by_day = intraday["pullback"]["PF_AAAUSD"]
    assert list(by_day) == ["2023-06-18"]
    assert [b.candle.time[11:13] for b in by_day["2023-06-18"]] == ["00", "04", "08", "12", "16", "20"]
    assert {"pullback", "breakout", "pullback + 2 of 3 confirmations", "pullback on 1-hour candles"} <= set(intraday)
    assert len(intraday["pullback on 1-hour candles"]["PF_AAAUSD"]["2023-06-18"]) == 24
