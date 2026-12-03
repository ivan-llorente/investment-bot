"""The cross-market values in the live service: VIX/VIX3M (Cboe) and S&P 500 (FRED), the same sources as the backtest."""

from datetime import UTC, date, datetime, timedelta

from investment_bot.live_macro import fetch_macro, macro_from_texts, stale_macro
from investment_bot.simulation import Bar

NOW = int(datetime(2026, 12, 10, 1, 0, tzinfo=UTC).timestamp())


def cboe(days_values):
    return "DATE,OPEN,HIGH,LOW,CLOSE\n" + "".join(
        f"{d[5:7]}/{d[8:10]}/{d[:4]},0,0,0,{v}\n" for d, v in days_values)


def days(n, last="2026-12-09"):
    end = date.fromisoformat(last)
    return [(end - timedelta(days=n - 1 - i)).isoformat() for i in range(n)]


TEXTS = {
    "vix": cboe([("2026-12-08", 18.0), ("2026-12-09", 20.0)]),
    "vix3m": cboe([("2026-12-08", 20.0), ("2026-12-09", 20.0)]),
    "sp500": "observation_date,SP500\n" + "".join(f"{d},{5000 * (1 + 0.001 * (i % 7))}\n" for i, d in enumerate(days(80))) + "2026-11-25,.\n",
}


def btc_bars():
    return [Bar(d, 0, 0, 0, 90000 * (1 + 0.002 * (i % 5))) for i, d in enumerate(days(250))]


def test_the_texts_give_the_same_values_as_the_backtest_reads_from_files():
    macro = macro_from_texts(TEXTS, btc_bars())
    assert macro.vix_ratio == {"2026-12-08": 0.9, "2026-12-09": 1.0}
    assert macro.btc_equity_correlation and all(-1 <= v <= 1 for v in macro.btc_equity_correlation.values())
    assert macro.btc_regime  # the BTC regime keeps coming from Kraken's own candles


def test_without_the_texts_only_the_btc_regime_is_known():
    macro = macro_from_texts({}, btc_bars())
    assert macro.vix_ratio == {} and macro.btc_equity_correlation == {} and macro.btc_regime


def test_the_series_are_downloaded_at_most_every_six_hours(tmp_path):
    asked = []

    def get(url):
        asked.append(url)
        return TEXTS["vix"]

    fetch_macro(tmp_path, get, NOW)
    fetch_macro(tmp_path, get, NOW + 3600)
    assert len(asked) == 3
    fetch_macro(tmp_path, get, NOW + 7 * 3600)
    assert len(asked) == 6


def test_when_a_download_fails_the_last_good_copy_is_used(tmp_path):
    fetch_macro(tmp_path, lambda url: TEXTS["vix"], NOW)

    def down(url):
        raise TimeoutError("cboe down")

    texts = fetch_macro(tmp_path, down, NOW + 7 * 3600)
    assert texts["vix"] == TEXTS["vix"]


def test_without_any_copy_the_series_is_missing(tmp_path):
    texts = fetch_macro(tmp_path, lambda url: None, NOW)
    assert texts == {}


def test_a_series_is_stale_when_its_last_day_is_more_than_four_days_old():
    macro = macro_from_texts(TEXTS, btc_bars())
    assert stale_macro(macro, "2026-12-12") == []
    assert stale_macro(macro, "2026-12-14") == ["VIX", "S&P 500"]
    assert stale_macro(macro_from_texts({}, btc_bars()), "2026-12-12") == ["VIX", "S&P 500"]


def test_a_window_without_movement_has_no_correlation_and_does_not_break_the_service():
    flat = {**TEXTS, "sp500": "observation_date,SP500\n" + "".join(f"{d},5000\n" for d in days(250))}
    assert macro_from_texts(flat, btc_bars()).btc_equity_correlation == {}
