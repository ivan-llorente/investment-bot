"""Computed values as specialists (story 2).

Each family of computed values from the design document gives a deterministic
opinion on a trade the baseline proposes. An opinion can only reduce the trade
(a multiplier between 0 and 1) or veto it (multiplier 0); it never creates one.
"""

import math
import statistics
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class ReviewContext:
    symbol: str
    wanted: int  # direction the baseline proposes: 1 long, -1 short
    highs: list[float]
    lows: list[float]
    closes: list[float]
    funding: list[float]  # daily funding up to and including today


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


def review_with(er_threshold: float | None = None, z_threshold: float | None = None) -> Review | None:
    """The specialists active in a step of story 2."""
    if er_threshold is None and z_threshold is None:
        return None

    def review(ctx: ReviewContext) -> list[Opinion]:
        opinions = []
        if er_threshold is not None:
            opinions.append(regime_opinion(ctx, er_threshold))
        if z_threshold is not None:
            opinions.append(funding_opinion(ctx, z_threshold))
        return opinions

    return review
