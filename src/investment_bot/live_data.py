"""Live market data for the simulation service (story 3), from Kraken's public API.

Each run fetches, for every market, the recent daily and hourly candles, open interest, funding and the
best bid and ask. Only closed candles are kept: a candle is used once its period has ended, never before.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime

from investment_bot.market_history import BASE_URL, FUNDING_URL, GetJson
from investment_bot.simulation import Bar, MarketHistory
from investment_bot.triggers import Candle

DAY, HOUR = 86_400, 3_600
CANDLES_URL = BASE_URL + "/api/charts/v1/trade/{symbol}/{resolution}"
OPEN_INTEREST_URL = BASE_URL + "/api/charts/v1/analytics/{symbol}/open-interest"
TICKERS_URL = BASE_URL + "/derivatives/api/v3/tickers"
DAILY_HISTORY_DAYS = 400  # enough for the 252-day trend horizon and the 200-day BTC regime
HOURLY_HISTORY_DAYS = 30  # enough to warm up the 1-hour value zone


@dataclass
class LiveMarket:
    history: MarketHistory
    hourly: list[Candle]
    bid: float | None = None
    ask: float | None = None
    last_hourly_close_utc: str | None = None  # when the newest closed hourly candle ended
    notes: list[str] = field(default_factory=list)


def iso(seconds: int) -> str:
    return datetime.fromtimestamp(seconds, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _candles(symbol: str, resolution: str, seconds: int, start: int, now: int, get_json: GetJson) -> list[dict]:
    rows = []
    while True:
        answer = get_json(CANDLES_URL.format(symbol=symbol, resolution=resolution), {"from": start, "to": now})
        page = answer.get("candles", [])
        rows += [c for c in page if c["time"] // 1000 + seconds <= now]  # closed candles only
        if not answer.get("more_candles") or not page:
            return rows
        start = page[-1]["time"] // 1000 + seconds


def fetch_market(symbol: str, get_json: GetJson, now: int, trade_from_s: int) -> LiveMarket:
    daily = _candles(symbol, "1d", DAY, now - DAILY_HISTORY_DAYS * DAY, now, get_json)
    hourly = _candles(symbol, "1h", HOUR, min(trade_from_s, now) - HOURLY_HISTORY_DAYS * DAY, now, get_json)
    bars = [Bar(iso(c["time"] // 1000)[:10], float(c["open"]), float(c["high"]), float(c["low"]), float(c["close"]))
            for c in daily]

    funding: dict[str, float] = {}
    for r in get_json(FUNDING_URL, {"symbol": symbol}).get("rates", []):
        day = r["timestamp"][:10]
        funding[day] = funding.get(day, 0.0) + float(r["relativeFundingRate"])

    open_interest = {}
    answer = get_json(OPEN_INTEREST_URL.format(symbol=symbol), {"since": now - DAILY_HISTORY_DAYS * DAY, "to": now,
                                                                "interval": DAY})
    result = answer.get("result", {})
    for t, ohlc in zip(result.get("timestamp", []), result.get("data", [])):
        if int(t) + DAY <= now:
            open_interest[iso(int(t))[:10]] = float(ohlc[3])

    candles = [Candle(iso(c["time"] // 1000), float(c["open"]), float(c["high"]), float(c["low"]), float(c["close"]),
                      float(c.get("volume") or 0)) for c in hourly]
    history = MarketHistory(symbol, bars, {d: f for d, f in funding.items() if d in {b.day for b in bars}},
                            {b.day: "kraken" for b in bars}, {}, open_interest)
    last = iso(hourly[-1]["time"] // 1000 + HOUR) if hourly else None
    return LiveMarket(history, candles, last_hourly_close_utc=last)


def fetch_all(symbols: list[str], get_json: GetJson, now: int, trade_from_s: int) -> dict[str, LiveMarket]:
    markets = {s: fetch_market(s, get_json, now, trade_from_s) for s in symbols}
    for t in get_json(TICKERS_URL, {}).get("tickers", []):
        if t.get("symbol") in markets:
            markets[t["symbol"]].bid, markets[t["symbol"]].ask = t.get("bid"), t.get("ask")
    return markets


def stale_markets(markets: dict[str, LiveMarket], now: int) -> dict[str, str | None]:
    """Markets whose newest closed hourly candle is more than one hour old: market -> when data stopped."""
    out = {}
    for symbol, m in markets.items():
        last = m.last_hourly_close_utc
        if last is None or now - int(datetime.strptime(last, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC).timestamp()) > HOUR:
            out[symbol] = last
    return out
