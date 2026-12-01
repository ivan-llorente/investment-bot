"""Extending history with Binance's public data archive.

Kraken's history starts in 2022 and its public funding only in late 2025.
Story 1 allows data from other venues to extend history, as long as every row
says where it comes from.
"""

import csv
import io
import json
import zipfile

from investment_bot.binance_history import download_binance_history
from investment_bot.market_history import Market


def zipped(name, text):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr(name, text)
    return buffer.getvalue()


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


class FakeArchive:
    def __init__(self, files):
        self.files = files
        self.requested = []

    def get_bytes(self, url):
        self.requested.append(url)
        return self.files.get(url)


BASE = "https://data.binance.vision/data/futures/um/monthly"
BTC = Market(symbol="PF_XBTUSD", first_trading="2022-03-22", history_symbol="BTCUSDT")


def test_joins_monthly_daily_candles_with_and_without_header_and_marks_the_source(tmp_path):
    archive = FakeArchive(
        {
            f"{BASE}/klines/BTCUSDT/1d/BTCUSDT-1d-2020-01.zip": zipped(
                "a.csv", "1577836800000,7189.43,7260.43,7170.15,7197.57,1000.5,1577923199999,0,0,0,0,0\n"
            ),
            f"{BASE}/klines/BTCUSDT/1d/BTCUSDT-1d-2020-02.zip": zipped(
                "b.csv",
                "open_time,open,high,low,close,volume,close_time,quote_volume,count,taker_buy_volume,taker_buy_quote_volume,ignore\n"
                "1580515200000000,9351.0,9500.0,9300.0,9389.0,2000.0,1580601599999999,0,0,0,0,0\n",
            ),
        }
    )

    download_binance_history([BTC], tmp_path, archive.get_bytes, first_month="2020-01", last_month="2020-03")

    rows = read_csv(tmp_path / "BTCUSDT_1d.csv")
    assert rows == [
        {"time_utc": "2020-01-01T00:00:00Z", "open": "7189.43", "high": "7260.43", "low": "7170.15",
         "close": "7197.57", "volume": "1000.5", "source": "binance-usdm"},
        {"time_utc": "2020-02-01T00:00:00Z", "open": "9351.0", "high": "9500.0", "low": "9300.0",
         "close": "9389.0", "volume": "2000.0", "source": "binance-usdm"},
    ]


def test_months_missing_from_the_archive_are_skipped(tmp_path):
    archive = FakeArchive({})

    download_binance_history([BTC], tmp_path, archive.get_bytes, first_month="2019-11", last_month="2020-01")

    assert read_csv(tmp_path / "BTCUSDT_1d.csv") == []
    assert sum("/klines/" in url for url in archive.requested) == 3


def test_writes_funding_rates_per_settlement_with_their_source(tmp_path):
    archive = FakeArchive(
        {
            f"{BASE}/fundingRate/BTCUSDT/BTCUSDT-fundingRate-2020-01.zip": zipped(
                "f.csv",
                "calc_time,funding_interval_hours,last_funding_rate\n"
                "1577836800000,8,0.00010000\n"
                "1577865600000,8,-0.00002500\n",
            ),
        }
    )

    download_binance_history([BTC], tmp_path, archive.get_bytes, first_month="2020-01", last_month="2020-01")

    assert read_csv(tmp_path / "BTCUSDT_funding.csv") == [
        {"timestamp_utc": "2020-01-01T00:00:00Z", "funding_rate": "0.00010000", "interval_hours": "8", "source": "binance-usdm"},
        {"timestamp_utc": "2020-01-01T08:00:00Z", "funding_rate": "-0.00002500", "interval_hours": "8", "source": "binance-usdm"},
    ]
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["source"] == "Binance public data archive (USD-M futures)"
    assert manifest["files"]["BTCUSDT_funding.csv"]["rows"] == 2


def test_markets_without_a_history_symbol_are_left_out(tmp_path):
    archive = FakeArchive({})
    kraken_only = Market(symbol="PF_PAXGUSD", first_trading="2023-08-16")

    download_binance_history([kraken_only], tmp_path, archive.get_bytes, first_month="2020-01", last_month="2020-01")

    assert archive.requested == []
