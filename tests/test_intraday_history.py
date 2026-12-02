"""Hourly candles for the entry trigger (story 2): Binance's archive before Kraken's first candle, Kraken after."""

import csv
import gzip
import io
import json
import zipfile

from investment_bot.intraday_history import download_intraday
from investment_bot.market_history import Market

HOUR = 3600
BASE = "https://data.binance.vision/data/futures/um/monthly"
BTC = Market(symbol="PF_XBTUSD", first_trading="2022-03-22", history_symbol="BTCUSDT")
T0 = 1647907200  # 2022-03-22T00:00:00Z


def zipped(rows):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("klines.csv", "\n".join(",".join(map(str, r)) for r in rows))
    return buffer.getvalue()


def kline(seconds):
    return [seconds * 1000, "1", "2", "0.5", "1.5", "10", 0, 0, 0, 0, 0, 0]


def kraken_candle(seconds):
    return {"time": seconds * 1000, "open": "100", "high": "110", "low": "95", "close": "105", "volume": "3"}


class Fake:
    def __init__(self):
        self.pages = [[kraken_candle(T0), kraken_candle(T0 + HOUR)], [kraken_candle(T0 + 2 * HOUR)]]
        self.requests = []

    def get_json(self, url, params):
        self.requests.append((url, dict(params)))
        assert url.endswith("/api/charts/v1/trade/PF_XBTUSD/1h")
        page = self.pages.pop(0)
        return {"candles": page, "more_candles": bool(self.pages)}

    def get_bytes(self, url):
        if url == f"{BASE}/klines/BTCUSDT/1h/BTCUSDT-1h-2022-03.zip":
            return zipped([kline(T0 - 2 * HOUR), kline(T0 - HOUR), kline(T0)])  # overlaps Kraken's first hour
        return None


def rows(path):
    with gzip.open(path, "rt", newline="") as f:
        return list(csv.DictReader(f))


def test_hourly_history_joins_binance_before_the_first_kraken_candle_and_kraken_after(tmp_path):
    fake = Fake()

    download_intraday([BTC], tmp_path, fake.get_json, fake.get_bytes, now_s=T0 + 3 * HOUR, first_month="2022-03")

    candles = rows(tmp_path / "PF_XBTUSD_1h.csv.gz")
    assert [(c["time_utc"], c["source"]) for c in candles] == [
        ("2022-03-21T22:00:00Z", "binance-usdm"),
        ("2022-03-21T23:00:00Z", "binance-usdm"),
        ("2022-03-22T00:00:00Z", "kraken"),
        ("2022-03-22T01:00:00Z", "kraken"),
        ("2022-03-22T02:00:00Z", "kraken"),
    ]
    assert candles[2]["close"] == "105"


def test_kraken_pages_continue_one_hour_after_the_last_candle_and_the_manifest_records_the_download(tmp_path):
    fake = Fake()

    download_intraday([BTC], tmp_path, fake.get_json, fake.get_bytes, now_s=T0 + 3 * HOUR, first_month="2022-03")

    assert fake.requests[1][1]["from"] == T0 + 2 * HOUR
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["downloaded_until_utc"] == "2022-03-22T03:00:00Z"
    assert manifest["files"]["PF_XBTUSD_1h.csv.gz"]["rows"] == 5
