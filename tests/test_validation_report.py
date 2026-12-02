"""Acceptance test of story 1: Ivan opens a report that answers the decision, and re-running gives the same report."""

import csv
import json
import math
import random
from datetime import date, timedelta

from investment_bot.report import load_markets, run_validation


def write_csv(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def synthetic_data(root):
    """Two markets: history from the other venue first, then Kraken; funding from both."""
    random.seed(7)
    start = date(2021, 1, 1)
    universe = {"markets": [
        {"symbol": "PF_AAAUSD", "first_trading": "2022-06-01", "history_symbol": "AAAUSDT"},
        {"symbol": "PF_BBBUSD", "first_trading": "2022-06-01", "history_symbol": "BBBUSDT"},
    ]}
    (root / "config").mkdir(parents=True)
    (root / "config/universe.json").write_text(json.dumps(universe))
    for k, b, drift in (("PF_AAAUSD", "AAAUSDT", 0.002), ("PF_BBBUSD", "BBBUSDT", -0.001)):
        price, kraken, binance, kfund, bfund, mark, spot = 100.0, [], [], [], [], [], []
        for i in range(900):
            d = start + timedelta(days=i)
            o = price
            price = price * math.exp(drift + random.gauss(0, 0.02))
            row = [f"{d}T00:00:00Z", o, max(o, price) * 1.01, min(o, price) * 0.99, price, 10]
            (kraken if d >= date(2022, 6, 1) else binance).append(row if d >= date(2022, 6, 1) else row + ["binance-usdm"])
            bfund.append([f"{d}T00:00:00Z", 0.0001, 8, "binance-usdm"])
            if d >= date(2023, 3, 1):
                kfund.append([f"{d}T00:00:00Z", 0.1, 0.000004])
            mark.append([f"{d}T00:00:00Z", o, o, o, price * 1.0001, 0])
            spot.append([f"{d}T00:00:00Z", o, o, o, price, 0])
        write_csv(root / f"data/kraken/{k}_1d.csv", ["time_utc", "open", "high", "low", "close", "volume"], kraken)
        write_csv(root / f"data/kraken/{k}_mark_1d.csv", ["time_utc", "open", "high", "low", "close", "volume"], mark)
        write_csv(root / f"data/kraken/{k}_spot_1d.csv", ["time_utc", "open", "high", "low", "close", "volume"], spot)
        write_csv(root / f"data/kraken/{k}_funding.csv", ["timestamp_utc", "funding_rate", "relative_funding_rate"], kfund)
        write_csv(root / f"data/binance/{b}_1d.csv", ["time_utc", "open", "high", "low", "close", "volume", "source"], binance)
        write_csv(root / f"data/binance/{b}_funding.csv", ["timestamp_utc", "funding_rate", "interval_hours", "source"], bfund)
    (root / "data/kraken/manifest.json").write_text('{"source": "Kraken Futures public API"}')
    (root / "data/binance/manifest.json").write_text('{"source": "Binance public data archive"}')
    return root


def test_the_report_answers_the_decision_for_the_portfolio_and_each_market(tmp_path):
    root = synthetic_data(tmp_path)
    markets = load_markets(root, funding_from_reconstruction={"PF_BBBUSD"})

    report = run_validation(markets, root=root)

    portfolio = report["portfolio"]
    assert portfolio["verdict"] in {"passes", "inconclusive", "does not pass"}
    for key in ("net_profit_unseen", "max_drawdown_unseen", "deflated_sharpe", "pbo", "trades", "trades_per_month",
                "costs", "period"):
        assert key in portfolio
    assert set(report["markets"]) == {"PF_AAAUSD", "PF_BBBUSD"}
    for figures in report["markets"].values():
        for key in ("net_profit", "trades", "trades_per_month", "costs", "period", "price_sources", "funding_sources"):
            assert key in figures
    assert report["settings"]["variants_tried"] == 12


def test_every_period_says_where_its_data_comes_from(tmp_path):
    root = synthetic_data(tmp_path)
    markets = load_markets(root, funding_from_reconstruction={"PF_BBBUSD"})

    report = run_validation(markets, root=root)

    aaa = report["markets"]["PF_AAAUSD"]
    assert aaa["price_sources"] == {"binance-usdm": "2021-01-01 to 2022-05-31", "kraken": "2022-06-01 to 2023-06-19"}
    assert aaa["funding_sources"] == {"binance-usdm": "2021-01-01 to 2023-02-28", "kraken": "2023-03-01 to 2023-06-19"}
    assert report["markets"]["PF_BBBUSD"]["funding_sources"]["kraken mark/spot reconstruction"] == "2021-01-01 to 2023-02-28"


def test_re_running_gives_the_same_report_and_records_what_produced_it(tmp_path):
    root = synthetic_data(tmp_path)
    markets = load_markets(root, funding_from_reconstruction={"PF_BBBUSD"})

    first = run_validation(markets, root=root)
    second = run_validation(load_markets(root, funding_from_reconstruction={"PF_BBBUSD"}), root=root)

    assert first == second
    assert len(first["provenance"]["data_manifests_sha256"]) == 2
    assert len(first["provenance"]["code_sha256"]) == 64


def test_the_candle_of_the_download_day_is_left_out_because_that_day_has_not_closed(tmp_path):
    root = synthetic_data(tmp_path)
    (root / "data/kraken/manifest.json").write_text(
        '{"source": "Kraken Futures public API", "downloaded_until_utc": "2023-06-19T14:19:26Z"}')

    markets = load_markets(root, funding_from_reconstruction={"PF_BBBUSD"})

    assert markets["PF_AAAUSD"].bars[-1].day == "2023-06-18"
