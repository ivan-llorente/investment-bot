"""Computed values as specialists (story 2).

Each family of computed values from the design document gives a deterministic
opinion on a trade the baseline proposes. An opinion can only reduce the trade
(a multiplier between 0 and 1) or veto it (multiplier 0); it never creates one.
"""

import bisect
import math
import statistics
from dataclasses import dataclass, field
from typing import Callable


@dataclass(frozen=True)
class ReviewContext:
    symbol: str
    wanted: int  # direction the baseline proposes: 1 long, -1 short
    highs: list[float]
    lows: list[float]
    closes: list[float]
    funding: list[float]  # daily funding up to and including today
    day: str = ""  # the decision day (close)
    open_interest: list[float | None] = field(default_factory=list)  # daily open interest up to today, None if unknown


@dataclass(frozen=True)
class Opinion:
    specialist: str
    values: dict
    multiplier: float  # 1 agrees, between 0 and 1 reduces, 0 vetoes
    verdict: str  # "agree", "reduce" or "veto"


Review = Callable[[ReviewContext], list[Opinion]]


def efficiency_ratio(closes: list[float], period: int = 20) -> float:
    """Kaufman: net move over the period divided by the sum of daily moves. 1 is a clean trend, 0 pure noise."""
    if len(closes) <= period:
        return 0.0
    window = closes[-period - 1:]
    path = sum(abs(window[i] - window[i - 1]) for i in range(1, len(window)))
    return abs(window[-1] - window[0]) / path if path else 0.0


def volatility_ratio(closes: list[float], short: int = 7, long: int = 90) -> float:
    """Volatility of the last week relative to the last quarter. Above 1, volatility is expanding."""
    if len(closes) <= long:
        return 1.0
    returns = [math.log(closes[i] / closes[i - 1]) for i in range(len(closes) - long, len(closes))]
    long_vol = statistics.pstdev(returns)
    short_vol = statistics.pstdev(returns[-short:])
    return short_vol / long_vol if long_vol else 1.0


def funding_zscore(funding: list[float], window: int = 90) -> float:
    """How unusual today's funding is against the previous window (positive: longs crowded)."""
    if len(funding) < 30:
        return 0.0
    history = funding[-window - 1:-1]
    sd = statistics.pstdev(history)
    return (funding[-1] - statistics.fmean(history)) / sd if sd else 0.0


def regime_opinion(ctx: ReviewContext, er_threshold: float) -> Opinion:
    er = efficiency_ratio(ctx.closes)
    vr = volatility_ratio(ctx.closes)
    values = {"efficiency_ratio": round(er, 4), "threshold": er_threshold, "volatility_ratio": round(vr, 4)}
    if er < er_threshold:
        return Opinion("regime", values, 0.0, "veto")
    multiplier = min(1.0, 1.0 / vr) if vr > 1 else 1.0
    return Opinion("regime", values, multiplier, "reduce" if multiplier < 1 else "agree")


def funding_opinion(ctx: ReviewContext, z_threshold: float) -> Opinion:
    z = funding_zscore(ctx.funding)
    values = {"funding_zscore": round(z, 4), "threshold": z_threshold}
    crowded_same_side = (ctx.wanted > 0 and z >= z_threshold) or (ctx.wanted < 0 and z <= -z_threshold)
    if crowded_same_side:
        return Opinion("funding", values, 0.0, "veto")
    return Opinion("funding", values, 1.0, "agree")


def open_interest_opinion(ctx: ReviewContext, lookback: int) -> Opinion:
    """Open interest and price change quadrant: is the move driven by new positions or by positions closing?"""
    oi = ctx.open_interest
    if len(oi) <= lookback or oi[-1] is None or oi[-1 - lookback] is None or len(ctx.closes) <= lookback:
        return Opinion("open_interest", {"quadrant": "unknown", "lookback": lookback}, 1.0, "agree")
    price_up = ctx.closes[-1] > ctx.closes[-1 - lookback]
    oi_up = oi[-1] > oi[-1 - lookback]
    quadrant = {
        (True, True): "new longs", (True, False): "short squeeze",
        (False, True): "new shorts", (False, False): "long liquidation",
    }[(price_up, oi_up)]
    against_closing = (ctx.wanted > 0 and quadrant == "short squeeze") or (ctx.wanted < 0 and quadrant == "long liquidation")
    values = {"quadrant": quadrant, "lookback": lookback}
    if against_closing:
        return Opinion("open_interest", values, 0.5, "reduce")
    return Opinion("open_interest", values, 1.0, "agree")


@dataclass(frozen=True)
class MacroData:
    vix_ratio: dict[str, float]  # day -> VIX / VIX3M at the US close
    btc_equity_correlation: dict[str, float]  # day -> 60-day correlation of BTC and S&P 500 daily returns
    btc_regime: dict[str, float] = field(default_factory=dict)  # day -> 1 bull, -1 bear (BTC vs its 200-day average)

    def __post_init__(self):
        object.__setattr__(self, "_days", {id(s): sorted(s) for s in
                                           (self.vix_ratio, self.btc_equity_correlation, self.btc_regime)})

    def last_known(self, series: dict[str, float], day: str) -> float | None:
        days = self._days[id(series)]
        i = bisect.bisect_right(days, day)
        return series[days[i - 1]] if i else None


def cross_market_opinion(ctx: ReviewContext, vix_threshold: float, macro: MacroData) -> Opinion:
    """Global risk switch: when the VIX curve is in backwardation (stress), no new longs."""
    ratio = macro.last_known(macro.vix_ratio, ctx.day)
    correlation = macro.last_known(macro.btc_equity_correlation, ctx.day)
    values = {"vix_ratio": ratio, "threshold": vix_threshold, "btc_equity_correlation": correlation}
    if ratio is not None and ratio > vix_threshold and ctx.wanted > 0:
        return Opinion("cross_market", values, 0.0, "veto")
    return Opinion("cross_market", values, 1.0, "agree")


REGIME_DAYS = 200


def btc_market_regime(days: list[str], closes: list[float]) -> dict[str, float]:
    """Bull (1) when BTC closes above its 200-day average, bear (-1) below; known at each day's close."""
    out, total = {}, 0.0
    for i, c in enumerate(closes):
        total += c
        if i >= REGIME_DAYS:
            total -= closes[i - REGIME_DAYS]
        if i >= REGIME_DAYS - 1:
            out[days[i]] = 1 if c > total / REGIME_DAYS else -1
    return out


def market_regime_opinion(ctx: ReviewContext, rule: str, macro: MacroData) -> Opinion:
    """Bull or bear market for the whole portfolio, read from BTC.

    "no shorts in bull": shorts only when BTC is in a bear market. "follow the regime": also no longs in a bear market.
    """
    regime = macro.last_known(macro.btc_regime, ctx.day)
    values = {"btc_regime": {1: "bull", -1: "bear"}.get(regime, "unknown"), "rule": rule}
    against = regime is not None and ((ctx.wanted < 0 and regime > 0) or
                                      (rule == "follow the regime" and ctx.wanted > 0 and regime < 0))
    return Opinion("market_regime", values, 0.0 if against else 1.0, "veto" if against else "agree")


def review_with(
    er_threshold: float | None = None,
    z_threshold: float | None = None,
    oi_lookback: int | None = None,
    vix_threshold: float | None = None,
    market_regime: str | None = None,
    macro: MacroData | None = None,
) -> Review | None:
    """The specialists active in a step of story 2."""
    if all(x is None for x in (er_threshold, z_threshold, oi_lookback, vix_threshold, market_regime)):
        return None

    def review(ctx: ReviewContext) -> list[Opinion]:
        opinions = []
        if er_threshold is not None:
            opinions.append(regime_opinion(ctx, er_threshold))
        if z_threshold is not None:
            opinions.append(funding_opinion(ctx, z_threshold))
        if oi_lookback is not None:
            opinions.append(open_interest_opinion(ctx, oi_lookback))
        if vix_threshold is not None and macro is not None:
            opinions.append(cross_market_opinion(ctx, vix_threshold, macro))
        if market_regime is not None and macro is not None:
            opinions.append(market_regime_opinion(ctx, market_regime, macro))
        return opinions

    return review
