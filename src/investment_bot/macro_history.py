"""Download data for story 2's next families of computed values.

- Cross-market: VIX and VIX3M daily history from Cboe, S&P 500 from FRED, kept as published.
- Open interest: Kraken's analytics answers, kept raw until their format is known and parsed.
"""

import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Callable

from investment_bot.market_history import BASE_URL, Market, describe, load_universe

SERIES = {
    "vix": "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv",
    "vix3m": "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX3M_History.csv",
    "sp500": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=SP500",
}
OPEN_INTEREST_URL = BASE_URL + "/api/charts/v1/analytics/{symbol}/open-interest"


def download_macro(out_dir: Path, get_text: Callable[[str], str | None]) -> None:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = {}
    for name, url in SERIES.items():
        text = get_text(url)
        if text is None:
            continue
        (out_dir / f"{name}.csv").write_text(text)
        files[f"{name}.csv"] = {**describe(out_dir / f"{name}.csv", text.count("\n") - 1), "url": url}
    (out_dir / "manifest.json").write_text(json.dumps({"source": "Cboe and FRED", "files": files}, indent=2) + "\n")


def download_open_interest_raw(markets: list[Market], out_dir: Path, get_json, now_s: int) -> None:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for m in markets:
        since = int(datetime.combine(date.fromisoformat(m.first_trading), datetime.min.time(), UTC).timestamp())
        try:
            answer = get_json(OPEN_INTEREST_URL.format(symbol=m.symbol), {"since": since, "to": now_s, "interval": 86400})
            (out_dir / f"{m.symbol}_open_interest_raw.json").write_text(json.dumps(answer)[:2_000_000])
        except Exception as error:  # keep going: the format and availability are being discovered
            (out_dir / f"{m.symbol}_open_interest_error.txt").write_text(str(error))


def _get_text_over_http(url: str) -> str | None:
    import urllib.request

    request = urllib.request.Request(url, headers={"User-Agent": "investment-bot"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode()


INSTRUMENTS_URL = BASE_URL + "/derivatives/api/v3/instruments"


def download_instruments_raw(markets: list[Market], out_dir: Path, get_json) -> None:
    """Kraken's contract specifications for the universe (minimum order and size steps), kept as Kraken sends them."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    symbols = {m.symbol for m in markets}
    answer = get_json(INSTRUMENTS_URL, {})
    kept = [i for i in answer.get("instruments", []) if i.get("symbol") in symbols]
    (out_dir / "instruments.json").write_text(json.dumps({"instruments": kept}, indent=1) + "\n")


def main() -> None:
    import time

    from investment_bot.market_history import _get_json_over_http

    download_macro(Path("data/macro"), _get_text_over_http)
    download_open_interest_raw(load_universe(Path("config/universe.json")), Path("data/kraken_raw"),
                               _get_json_over_http, int(time.time()))
    download_instruments_raw(load_universe(Path("config/universe.json")), Path("data/kraken_raw"), _get_json_over_http)


if __name__ == "__main__":
    main()
