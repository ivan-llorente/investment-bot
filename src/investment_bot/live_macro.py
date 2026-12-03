"""The cross-market values for the live service: VIX and VIX3M from Cboe, the S&P 500 from FRED.

The same sources and the same calculation as the backtest (`report.load_macro`), so the specialists and the AI
agent see in live what they were tested with. The series change once a day, so they are downloaded at most every
six hours and kept in the state folder; when a download fails, the last good copy is used, and a series whose last
day is more than four days old (a weekend plus a holiday) is reported as stale.
"""

import csv
import io
import json
from datetime import date
from pathlib import Path
from typing import Callable

from investment_bot.macro_history import SERIES
from investment_bot.report import macro_from_rows
from investment_bot.simulation import Bar
from investment_bot.specialists import MacroData

REFRESH_SECONDS = 6 * 3600
STALE_DAYS = 4


def fetch_macro(folder: Path, get_text: Callable[[str], str | None], now: int) -> dict[str, str]:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    meta_path = folder / "fetched.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    texts = {}
    for name, url in SERIES.items():
        path = folder / f"{name}.csv"
        if now - meta.get(name, 0) >= REFRESH_SECONDS:
            try:
                text = get_text(url)
            except Exception:
                text = None
            if text:
                path.write_text(text)
                meta[name] = now
        if path.exists():
            texts[name] = path.read_text()
    meta_path.write_text(json.dumps(meta))
    return texts


def macro_from_texts(texts: dict[str, str], btc_bars: list[Bar]) -> MacroData:
    def rows(name):
        return list(csv.DictReader(io.StringIO(texts[name]))) if texts.get(name) else []
    return macro_from_rows(rows("vix"), rows("vix3m"), rows("sp500"), btc_bars)


def stale_macro(macro: MacroData, today: str) -> list[str]:
    def old(series):
        return not series or (date.fromisoformat(today) - date.fromisoformat(max(series))).days > STALE_DAYS
    return [name for name, series in (("VIX", macro.vix_ratio), ("S&P 500", macro.btc_equity_correlation)) if old(series)]
