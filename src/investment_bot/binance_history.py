"""Extend market history with Binance's public data archive (USD-M futures).

Kraken remains the venue whose costs are simulated; Binance's archive only
lengthens the price history and provides funding before Kraken's public
funding starts. Every row records its source.
"""

import csv
import io
import json
import zipfile
from datetime import date, timedelta
from pathlib import Path
from typing import Callable

from investment_bot.market_history import CANDLE_HEADER, Market, describe, iso_from_seconds, load_universe, write_csv

BASE_URL = "https://data.binance.vision/data/futures/um/monthly"
SOURCE = "binance-usdm"

GetBytes = Callable[[str], bytes | None]


def download_binance_history(markets: list[Market], out_dir: Path, get_bytes: GetBytes, first_month: str, last_month: str) -> None:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = {}
    for market in markets:
        symbol = market.history_symbol
        if not symbol:
            continue
        candles, funding = [], []
        for month in _months(first_month, last_month):
            candles += _candles(get_bytes(f"{BASE_URL}/klines/{symbol}/1d/{symbol}-1d-{month}.zip"))
            funding += _funding(get_bytes(f"{BASE_URL}/fundingRate/{symbol}/{symbol}-fundingRate-{month}.zip"))
        name = f"{symbol}_1d.csv"
        write_csv(out_dir / name, CANDLE_HEADER + ["source"], candles)
        files[name] = describe(out_dir / name, len(candles))
        name = f"{symbol}_funding.csv"
        write_csv(out_dir / name, ["timestamp_utc", "funding_rate", "interval_hours", "source"], funding)
        files[name] = describe(out_dir / name, len(funding))
    manifest = {"source": "Binance public data archive (USD-M futures)", "months": f"{first_month} to {last_month}", "files": files}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


def _months(first: str, last: str):
    year, month = map(int, first.split("-"))
    end = tuple(map(int, last.split("-")))
    while (year, month) <= end:
        yield f"{year:04d}-{month:02d}"
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def _rows(archive: bytes | None) -> list[list[str]]:
    if archive is None:
        return []
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        text = z.read(z.namelist()[0]).decode()
    return [row for row in csv.reader(io.StringIO(text)) if row and row[0][:1].isdigit()]


def _seconds(timestamp: str) -> int:
    value = int(timestamp)
    return value // 1_000_000 if value > 10**14 else value // 1000  # the archive moved to microseconds in 2025


def _candles(archive: bytes | None) -> list[list[str]]:
    return [[iso_from_seconds(_seconds(r[0])), r[1], r[2], r[3], r[4], r[5], SOURCE] for r in _rows(archive)]


def _funding(archive: bytes | None) -> list[list[str]]:
    return [[iso_from_seconds(_seconds(r[0])), r[2], r[1], SOURCE] for r in _rows(archive)]


def _get_bytes_over_http(url: str) -> bytes | None:
    import urllib.error
    import urllib.request

    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "investment-bot"}), timeout=60) as r:
            return r.read()
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        print(f"::error::GET {url} -> HTTP {error.code}")
        raise


def main() -> None:
    previous = (date.today().replace(day=1) - timedelta(days=1)).strftime("%Y-%m")  # last complete month
    universe = load_universe(Path("config/universe.json"))
    download_binance_history(universe, Path("data/binance"), _get_bytes_over_http, first_month="2019-09", last_month=previous)


if __name__ == "__main__":
    main()
