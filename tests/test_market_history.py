"""Downloading Kraken's public market history for the agreed universe.

Story 1 (validate a strategy on history, net of costs) needs daily candles and
funding rates for every market, and rule 5 requires that the data behind a
report can be identified exactly.
"""

import csv
import json
from pathlib import Path

from investment_bot.market_history import Market, download_history

DAY_MS = 86_400_000


class FakeKraken:
    """Answers like Kraken's public charts and funding endpoints."""

    def __init__(self, candle_pages, funding_rates):
        self.candle_pages = list(candle_pages)
        self.funding_rates = funding_rates
        self.requests = []

    def get_json(self, url, params):
        self.requests.append((url, dict(params)))
        if "/api/charts/v1/trade/" in url:
            page = self.candle_pages.pop(0)
            return {"candles": page, "more_candles": bool(self.candle_pages)}
        if "/api/charts/v1/mark/" in url or "/api/charts/v1/spot/" in url:
            return {"candles": [candle(19073)], "more_candles": False}
        if url.endswith("/historical-funding-rates"):
            return {"rates": self.funding_rates, "result": "success"}
        raise AssertionError(f"unexpected url {url}")


def candle(day):
    t = day * DAY_MS
    return {"time": t, "open": "100.0", "high": "110.0", "low": "95.0", "close": "105.5", "volume": "12.3"}


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def test_writes_daily_candles_across_pages_and_funding_for_each_market(tmp_path):
    kraken = FakeKraken(
        candle_pages=[[candle(19073), candle(19074)], [candle(19075)]],
        funding_rates=[
            {"timestamp": "2022-03-22T08:00:00.000Z", "fundingRate": 0.0001, "relativeFundingRate": 0.00001},
        ],
    )
    btc = Market(symbol="PF_XBTUSD", first_trading="2022-03-22")

    download_history([btc], out_dir=tmp_path, get_json=kraken.get_json, now_ms=19076 * DAY_MS)

    candles = read_csv(tmp_path / "PF_XBTUSD_1d.csv")
    assert [c["time_utc"] for c in candles] == ["2022-03-22T00:00:00Z", "2022-03-23T00:00:00Z", "2022-03-24T00:00:00Z"]
    assert candles[0] == {
        "time_utc": "2022-03-22T00:00:00Z",
        "open": "100.0",
        "high": "110.0",
        "low": "95.0",
        "close": "105.5",
        "volume": "12.3",
    }
    funding = read_csv(tmp_path / "PF_XBTUSD_funding.csv")
    assert funding == [
        {"timestamp_utc": "2022-03-22T08:00:00.000Z", "funding_rate": "0.0001", "relative_funding_rate": "1e-05"}
    ]


def test_the_second_page_starts_after_the_last_candle_received(tmp_path):
    kraken = FakeKraken(candle_pages=[[candle(19073), candle(19074)], [candle(19075)]], funding_rates=[])

    download_history(
        [Market(symbol="PF_SOLUSD", first_trading="2022-03-22")],
        out_dir=tmp_path,
        get_json=kraken.get_json,
        now_ms=19076 * DAY_MS,
    )

    candle_requests = [params for url, params in kraken.requests if "/charts/v1/trade/" in url]
    assert candle_requests[0]["from"] == 1647907200  # 2022-03-22, the market's first trading day
    assert candle_requests[1]["from"] == 19074 * 86_400 + 86_400


def test_the_manifest_identifies_exactly_the_data_downloaded(tmp_path):
    kraken = FakeKraken(candle_pages=[[candle(19073)]], funding_rates=[])

    download_history(
        [Market(symbol="PF_LINKUSD", first_trading="2022-03-22")],
        out_dir=tmp_path,
        get_json=kraken.get_json,
        now_ms=19074 * DAY_MS,
    )

    manifest = json.loads((tmp_path / "manifest.json").read_text())
    entry = manifest["files"]["PF_LINKUSD_1d.csv"]
    assert entry["rows"] == 1
    assert len(entry["sha256"]) == 64
    assert manifest["source"] == "Kraken Futures public API"
    assert manifest["downloaded_until_utc"] == "2022-03-23T00:00:00Z"


def test_the_agreed_universe_is_read_from_its_configuration_file():
    from investment_bot.market_history import load_universe

    universe = load_universe(Path("config/universe.json"))

    assert [m.symbol for m in universe] == [
        "PF_XBTUSD",
        "PF_SOLUSD",
        "PF_LINKUSD",
        "PF_NEARUSD",
        "PF_XRPUSD",
        "PF_XLMUSD",
        "PF_AAVEUSD",
        "PF_PAXGUSD",
    ]


def test_writes_mark_and_spot_candles_to_reconstruct_funding(tmp_path):
    kraken = FakeKraken(candle_pages=[[candle(19073)]], funding_rates=[])

    download_history(
        [Market(symbol="PF_XRPUSD", first_trading="2022-03-22")],
        out_dir=tmp_path,
        get_json=kraken.get_json,
        now_ms=19074 * DAY_MS,
    )

    assert read_csv(tmp_path / "PF_XRPUSD_mark_1d.csv")[0]["time_utc"] == "2022-03-22T00:00:00Z"
    assert read_csv(tmp_path / "PF_XRPUSD_spot_1d.csv")[0]["close"] == "105.5"
    assert "PF_XRPUSD_mark_1d.csv" in json.loads((tmp_path / "manifest.json").read_text())["files"]
