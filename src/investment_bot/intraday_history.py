"""Hourly candles for the entry trigger (story 2).

Binance's public archive (USD-M futures) before Kraken's first hourly candle, Kraken's public charts API from
then on. Every row records its source. Files are gzip-compressed CSV because hourly history is large; 4-hour
candles are built from these when needed.
"""

import csv
import gzip
import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from investment_bot.binance_history import BASE_URL as BINANCE_URL, SOURCE as BINANCE, GetBytes, _candles, _months
from investment_bot.market_history import (BASE_URL, CANDLE_HEADER, GetJson, Market, describe, iso_from_seconds,
                                           load_universe)

HOUR_SECONDS = 3600
CANDLES_URL = BASE_URL + "/api/charts/v1/trade/{symbol}/1h"


def download_intraday(markets: list[Market], out_dir: Path, get_json: GetJson, get_bytes: GetBytes, now_s: int,
                      first_month: str) -> None:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = {}
    for market in markets:
        kraken = _kraken_hours(market, get_json, now_s)
        switch = kraken[0][0] if kraken else "9999"
        earlier = []
        if market.history_symbol:
            last_month = switch[:7] if kraken else iso_from_seconds(now_s)[:7]
            for month in _months(first_month, last_month):
                url = f"{BINANCE_URL}/klines/{market.history_symbol}/1h/{market.history_symbol}-1h-{month}.zip"
                earlier += [r for r in _candles(get_bytes(url)) if r[0] < switch]
        candles = earlier + kraken
        name = f"{market.symbol}_1h.csv.gz"
        with gzip.open(out_dir / name, "wt", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(CANDLE_HEADER + ["source"])
            writer.writerows(candles)
        files[name] = describe(out_dir / name, len(candles))
    manifest = {"source": f"Binance public data archive ({BINANCE}) before Kraken; Kraken Futures public API",
                "downloaded_until_utc": iso_from_seconds(now_s), "files": files}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


def _kraken_hours(market: Market, get_json: GetJson, now_s: int) -> list[list[str]]:
    start = int(datetime.combine(date.fromisoformat(market.first_trading), datetime.min.time(), UTC).timestamp())
    rows = []
    while True:
        response = get_json(CANDLES_URL.format(symbol=market.symbol), {"from": start, "to": now_s})
        page = response.get("candles", [])
        for c in page:
            rows.append([iso_from_seconds(c["time"] // 1000), c["open"], c["high"], c["low"], c["close"], c["volume"],
                         "kraken"])
        if not response.get("more_candles") or not page:
            return rows
        start = page[-1]["time"] // 1000 + HOUR_SECONDS


def main() -> None:
    import time

    from investment_bot.binance_history import _get_bytes_over_http
    from investment_bot.market_history import _get_json_over_http

    universe = load_universe(Path("config/universe.json"))
    download_intraday(universe, Path("data/intraday"), _get_json_over_http, _get_bytes_over_http, int(time.time()),
                      first_month="2019-09")


if __name__ == "__main__":
    main()

