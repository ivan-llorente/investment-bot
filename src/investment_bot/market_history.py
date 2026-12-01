"""Download Kraken's public market history: daily candles and funding rates.

The data feeds story 1 (validate a strategy on history, net of costs). Every
download writes a manifest with a hash per file, so a validation report can
name exactly the data it used.
"""

import csv
import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Callable

BASE_URL = "https://futures.kraken.com"
CANDLES_URL = BASE_URL + "/api/charts/v1/trade/{symbol}/1d"
FUNDING_URL = BASE_URL + "/derivatives/api/v3/historical-funding-rates"
DAY_SECONDS = 86_400

GetJson = Callable[[str, dict], dict]


@dataclass(frozen=True)
class Market:
    symbol: str
    first_trading: str  # ISO date of the market's first trading day on Kraken


def load_universe(path: Path) -> list[Market]:
    config = json.loads(Path(path).read_text())
    return [Market(**m) for m in config["markets"]]


def download_history(markets: list[Market], out_dir: Path, get_json: GetJson, now_ms: int) -> None:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    now_s = now_ms // 1000
    files = {}
    for market in markets:
        candles = _fetch_daily_candles(market, get_json, now_s)
        name = f"{market.symbol}_1d.csv"
        _write_csv(out_dir / name, ["time_utc", "open", "high", "low", "close", "volume"], candles)
        files[name] = _describe(out_dir / name, len(candles))

        funding = _fetch_funding(market, get_json)
        name = f"{market.symbol}_funding.csv"
        _write_csv(out_dir / name, ["timestamp_utc", "funding_rate", "relative_funding_rate"], funding)
        files[name] = _describe(out_dir / name, len(funding))

    manifest = {
        "source": "Kraken Futures public API",
        "downloaded_until_utc": _iso_from_seconds(now_s),
        "files": files,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


def _fetch_daily_candles(market: Market, get_json: GetJson, now_s: int) -> list[list[str]]:
    start = int(datetime.combine(date.fromisoformat(market.first_trading), datetime.min.time(), UTC).timestamp())
    rows = []
    while True:
        response = get_json(CANDLES_URL.format(symbol=market.symbol), {"from": start, "to": now_s})
        page = response.get("candles", [])
        for c in page:
            rows.append([_iso_from_seconds(c["time"] // 1000), c["open"], c["high"], c["low"], c["close"], c["volume"]])
        if not response.get("more_candles") or not page:
            return rows
        start = page[-1]["time"] // 1000 + DAY_SECONDS


def _fetch_funding(market: Market, get_json: GetJson) -> list[list[str]]:
    response = get_json(FUNDING_URL, {"symbol": market.symbol})
    return [[r["timestamp"], r["fundingRate"], r["relativeFundingRate"]] for r in response.get("rates", [])]


def _write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)


def _describe(path: Path, rows: int) -> dict:
    return {"rows": rows, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def _iso_from_seconds(seconds: int) -> str:
    return datetime.fromtimestamp(seconds, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _get_json_over_http(url: str, params: dict) -> dict:
    import time
    import urllib.error
    import urllib.parse
    import urllib.request

    query = urllib.parse.urlencode(params)
    request = urllib.request.Request(f"{url}?{query}", headers={"User-Agent": "investment-bot"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = json.loads(response.read())
    except urllib.error.HTTPError as error:
        detail = error.read()[:300].decode(errors="replace").replace("\n", " ")
        print(f"::error::GET {url}?{query} -> HTTP {error.code}: {detail}")
        raise
    time.sleep(1)  # stay well below Kraken's public rate limits
    return body


def main() -> None:
    import time

    universe = load_universe(Path("config/universe.json"))
    download_history(universe, Path("data/kraken"), _get_json_over_http, int(time.time() * 1000))


if __name__ == "__main__":
    main()
