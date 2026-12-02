"""Baseline strategy of the design document: multi-horizon trend following.

Long when prices have risen over every horizon, short when they have fallen
over every horizon, out when the horizons disagree. Exits and sizing follow
the design's trend layer and risk rules.
"""

import math
import statistics
from dataclasses import dataclass
from itertools import product


@dataclass(frozen=True)
class TrendParams:
    horizons: tuple[int, ...] = (21, 63, 252)  # 1, 3 and 12 months of trading days
    stop_atr: float = 3.0  # initial stop distance, in ATRs
    trail_atr: float = 3.0  # trailing stop distance, in ATRs
    atr_period: int = 20
    time_exit_days: int = 20  # close if it has not gained one ATR after this many days


@dataclass(frozen=True)
class RiskRules:
    risk_per_trade: float = 0.01  # at most 1% of capital lost if the stop is hit
    max_leverage: float = 2.0  # EU retail cap on crypto derivatives
    # Annual volatility target of the whole portfolio, fixed in advance (not tuned) from the live loss
    # limit: a trend portfolio's drawdowns commonly reach about twice its annual volatility. Ivan raised
    # the limit from 10% to 20% on 2026-12-02, so the target went from 5% to 10%.
    volatility_target: float = 0.10
    volatility_window: int = 60  # trading days used to measure the portfolio's recent volatility
    # Limit on the portfolio's exposure to BTC (design document, portfolio risk): the sum of every position's
    # notional times its beta to BTC, as a multiple of equity. None means no limit (story 1's baseline).
    btc_exposure_limit: float | None = None
    beta_window: int = 60  # trading days used to measure each market's beta to BTC
    btc_symbol: str = "PF_XBTUSD"


def beta(returns: list[float], btc_returns: list[float]) -> float:
    """Slope of a market's daily returns on BTC's. With too little history, assume it moves one to one."""
    n = min(len(returns), len(btc_returns))
    if n < 3:
        return 1.0
    a, b = returns[-n:], btc_returns[-n:]
    mean_a, mean_b = sum(a) / n, sum(b) / n
    var = sum((x - mean_b) ** 2 for x in b)
    if var == 0:
        return 1.0
    return sum((x - mean_a) * (y - mean_b) for x, y in zip(a, b)) / var


def variants() -> list[TrendParams]:
    """The 12 variants tried; all of them count as trials in the Deflated Sharpe and the PBO."""
    return [
        TrendParams(horizons=h, stop_atr=s, trail_atr=t)
        for h, s, t in product([(21, 63, 252), (10, 42, 126)], [2.0, 3.0, 4.0], [3.0, 4.0])
    ]


def direction(closes: list[float], horizons: tuple[int, ...]) -> int:
    if len(closes) <= max(horizons):
        return 0
    last = closes[-1]
    signs = {1 if last > closes[-1 - h] else -1 if last < closes[-1 - h] else 0 for h in horizons}
    return signs.pop() if len(signs) == 1 else 0


def average_true_range(highs: list[float], lows: list[float], closes: list[float], period: int) -> float | None:
    if len(closes) <= period:
        return None
    ranges = [
        max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
        for i in range(len(closes) - period, len(closes))
    ]
    return sum(ranges) / period


def position_size(equity: float, entry: float, stop: float, rules: RiskRules) -> float:
    """Units to trade so that hitting the stop loses at most the risk per trade, within the leverage cap."""
    by_risk = equity * rules.risk_per_trade / abs(entry - stop)
    by_leverage = equity * rules.max_leverage / entry
    return min(by_risk, by_leverage)


def volatility_room(existing: dict[str, float], returns: dict[str, list[float]], candidate: str,
                    weight_per_unit: float, rules: RiskRules) -> float:
    """Largest quantity of a new position that keeps the portfolio's forecast volatility within its target.

    `existing` holds each open position's signed notional as a fraction of equity, `returns` each market's
    recent daily returns aligned by day, and `weight_per_unit` the signed fraction of equity one unit of the
    new position adds. The forecast is the portfolio's volatility over those recent returns; crypto trades
    every day, so the annual target is spread over 365 days.
    """
    def cov(a: str, b: str) -> float:
        x, y = returns[a], returns[b]
        mx, my = statistics.fmean(x), statistics.fmean(y)
        return statistics.fmean((p - mx) * (q - my) for p, q in zip(x, y))

    target = (rules.volatility_target / math.sqrt(365)) ** 2
    held = list(existing)
    now = sum(existing[a] * existing[b] * cov(a, b) for a in held for b in held)
    a = weight_per_unit ** 2 * cov(candidate, candidate)
    b = 2 * weight_per_unit * sum(existing[h] * cov(h, candidate) for h in held)
    c = now - target
    if a <= 0:
        return math.inf if b <= 0 and c <= 0 else 0.0
    disc = b * b - 4 * a * c
    if disc < 0:
        return 0.0
    return max(0.0, (-b + math.sqrt(disc)) / (2 * a))
