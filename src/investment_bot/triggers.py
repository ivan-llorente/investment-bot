"""Entry triggers on a faster timeframe (design document, entries: setup, trigger and filters).

The daily setup says which direction the trend allows; a trigger on 4-hour candles picks the moment:
a pullback to the value zone, or a breakout after the volatility has compressed. Every flag is computed
from candles up to and including the one that has just closed, so an entry on it happens at the next open.
"""

import statistics
from dataclasses import dataclass, field, replace


@dataclass(frozen=True)
class Candle:
    time: str  # ISO time of the candle's open, UTC
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0

    @property
    def day(self) -> str:
        return self.time[:10]


@dataclass(frozen=True)
class IntradayBar:
    candle: Candle
    long_trigger: bool
    short_trigger: bool
    swing_low: float  # lowest low of the recent candles: the structure a long's stop goes behind
    swing_high: float
    # name -> (confirms a long, confirms a short), computed when the candle closes
    confirmations: dict[str, tuple[bool, bool]] = field(default_factory=dict)


EMA_PERIOD = 20  # value zone: the 20-candle exponential moving average
SWING_CANDLES = 6  # one day of 4-hour candles
BAND_PERIOD = 20
COMPRESSION_LOOKBACK = 120  # 20 days of 4-hour candles
COMPRESSION_QUANTILE = 0.2  # volatility in the lowest fifth of the last 20 days


def resample(hourly: list[Candle], hours: int) -> list[Candle]:
    """Join hourly candles into candles of `hours` hours aligned to midnight UTC."""
    groups: dict[str, list[Candle]] = {}
    for c in hourly:
        block = int(c.time[11:13]) // hours * hours
        groups.setdefault(f"{c.time[:11]}{block:02d}:00:00Z", []).append(c)
    return [Candle(t, g[0].open, max(x.high for x in g), min(x.low for x in g), g[-1].close, sum(x.volume for x in g))
            for t, g in sorted(groups.items())]


def _swings(candles: list[Candle], i: int) -> tuple[float, float]:
    window = candles[max(0, i - SWING_CANDLES + 1):i + 1]
    return min(c.low for c in window), max(c.high for c in window)


def pullback(candles: list[Candle]) -> list[IntradayBar]:
    """Long: the candle dips to the value zone and closes back above it. Short: the mirror image."""
    out, ema, k = [], None, 2 / (EMA_PERIOD + 1)
    for i, c in enumerate(candles):
        ema = c.close if ema is None else ema + k * (c.close - ema)
        ready = i >= EMA_PERIOD
        low, high = _swings(candles, i)
        out.append(IntradayBar(c, ready and c.low <= ema < c.close, ready and c.high >= ema > c.close, low, high))
    return out


def breakout(candles: list[Candle]) -> list[IntradayBar]:
    """Long: the close breaks the recent high right after a period of unusually low volatility. Short: the mirror."""
    out, widths = [], []
    for i, c in enumerate(candles):
        closes = [x.close for x in candles[max(0, i - BAND_PERIOD + 1):i + 1]]
        widths.append(statistics.pstdev(closes) / statistics.fmean(closes) if len(closes) == BAND_PERIOD else None)
        low, high = _swings(candles, i)
        long_ = short = False
        if i > COMPRESSION_LOOKBACK and widths[i - 1] is not None:
            history = sorted(w for w in widths[i - COMPRESSION_LOOKBACK:i] if w is not None)
            compressed = history and widths[i - 1] <= history[int(len(history) * COMPRESSION_QUANTILE)]
            previous = candles[i - BAND_PERIOD:i]
            long_ = bool(compressed) and c.close > max(x.high for x in previous)
            short = bool(compressed) and c.close < min(x.low for x in previous)
        out.append(IntradayBar(c, long_, short, low, high))
    return out


TRIGGERS = {"pullback": pullback, "breakout": breakout}

RSI_PERIOD = 14
RSI_LOW, RSI_HIGH = 40, 60  # in a trend, pullbacks usually stop around 40 (uptrend) or 60 (downtrend)
VOLUME_PERIOD = 20
HOURS_FOR_TURN = 3


def rsi(closes: list[float], period: int = RSI_PERIOD) -> list[float | None]:
    """Wilder's relative strength index, None until there is enough history."""
    out: list[float | None] = [None] * len(closes)
    gain = loss = 0.0
    for i in range(1, len(closes)):
        change = closes[i] - closes[i - 1]
        up, down = max(change, 0.0), max(-change, 0.0)
        if i <= period:
            gain, loss = gain + up / period, loss + down / period
        else:
            gain, loss = (gain * (period - 1) + up) / period, (loss * (period - 1) + down) / period
        if i >= period:
            out[i] = 100.0 if loss == 0 else 100 - 100 / (1 + gain / loss)
    return out


def confirm(bars: list[IntradayBar], candles: list[Candle], hourly: list[Candle] | None) -> list[IntradayBar]:
    """Record on each bar whether volume, RSI and the 1-hour structure confirm a long or a short."""
    values = rsi([c.close for c in candles])
    hour_index = {}
    if hourly:
        for k, h in enumerate(hourly):
            block = int(h.time[11:13]) // 4 * 4
            hour_index[f"{h.time[:11]}{block:02d}:00:00Z"] = k  # last hourly candle of each 4-hour block
    out = []
    for i, (bar, c) in enumerate(zip(bars, candles)):
        found = {}
        previous = candles[max(0, i - VOLUME_PERIOD):i]
        if len(previous) == VOLUME_PERIOD:
            loud = c.volume > statistics.fmean(x.volume for x in previous)
            found["volume"] = (loud, loud)
        if i >= 2 and None not in values[i - 2:i + 1]:
            recent = values[i - 2:i + 1]
            found["rsi"] = (min(recent) <= RSI_LOW and recent[-1] > recent[-2],
                            max(recent) >= RSI_HIGH and recent[-1] < recent[-2])
        k = hour_index.get(c.time)
        if k is not None and k >= HOURS_FOR_TURN:
            last, before = hourly[k], hourly[k - HOURS_FOR_TURN:k]
            found["one_hour"] = (last.close > max(x.high for x in before), last.close < min(x.low for x in before))
        out.append(replace(bar, confirmations=found))
    return out


def require(bars: list[IntradayBar], names: list[str], at_least: int) -> list[IntradayBar]:
    """Keep a trigger only when at least `at_least` of the named confirmations agree with its direction."""
    def count(bar, side):
        return sum(1 for n in names if bar.confirmations.get(n, (False, False))[side])
    return [replace(b, long_trigger=b.long_trigger and count(b, 0) >= at_least,
                    short_trigger=b.short_trigger and count(b, 1) >= at_least) for b in bars]
