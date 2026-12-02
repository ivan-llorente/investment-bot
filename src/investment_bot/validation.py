"""Statistics and verdict of story 1.

- Combinatorial purged cross-validation (CPCV): the history is cut into groups,
  every combination of test groups is held out, and the days around them are
  purged and embargoed from tuning.
- Deflated Sharpe ratio (Bailey and Lopez de Prado): the confidence that the
  Sharpe ratio is not luck, given how many variants were tried.
- Probability of backtest overfitting (PBO), by combinatorially symmetric
  cross-validation: how often the best variant in tuning ranks below the
  median on the unseen half.
"""

import math
import statistics
from dataclasses import dataclass, field
from itertools import combinations
from statistics import NormalDist

EULER_GAMMA = 0.5772156649
LIVE_LOSS_LIMIT = 0.20  # the live test stops for review at a 20% loss (Ivan, 2026-12-02; was 10%)
MIN_DEFLATED_SHARPE = 0.95
MAX_PBO = 0.20


def max_drawdown(equity: list[float]) -> float:
    peak, worst = equity[0], 0.0
    for value in equity:
        peak = max(peak, value)
        worst = max(worst, (peak - value) / peak if peak > 0 else 1.0)
    return worst


def sharpe(returns: list[float]) -> float:
    if len(returns) < 2:
        return 0.0
    sd = statistics.stdev(returns)
    return statistics.fmean(returns) / sd if sd > 0 else 0.0


def _bounds(n: int, groups: int) -> list[tuple[int, int]]:
    edges = [round(i * n / groups) for i in range(groups + 1)]
    return [(edges[i], edges[i + 1]) for i in range(groups)]


def cpcv_splits(n: int, groups: int, test_groups: int, purge: int, embargo: int) -> list[tuple[list[int], list[int]]]:
    bounds = _bounds(n, groups)
    splits = []
    for tested in combinations(range(groups), test_groups):
        test = [i for g in tested for i in range(*bounds[g])]
        excluded = set(test)
        for g in tested:
            start, end = bounds[g]
            excluded.update(range(max(0, start - purge), start))
            excluded.update(range(end, min(n, end + embargo)))
        train = [i for i in range(n) if i not in excluded]
        splits.append((train, test))
    return splits


def cpcv_paths(n: int, groups: int, splits: list[tuple[list[int], list[int]]]) -> list[list[tuple[int, int]]]:
    """Assemble complete unseen paths: each path walks the whole history, each group taken from one split."""
    bounds = _bounds(n, groups)
    used = {g: 0 for g in range(groups)}
    owners = {g: [] for g in range(groups)}
    for s, (_, test) in enumerate(splits):
        for g in range(groups):
            if bounds[g][0] in test:
                owners[g].append(s)
    n_paths = len(owners[0])
    paths = []
    for _ in range(n_paths):
        path = []
        for g in range(groups):
            split = owners[g][used[g]]
            used[g] += 1
            path += [(i, split) for i in range(*bounds[g])]
        paths.append(path)
    return paths


def deflated_sharpe(returns: list[float], trial_sharpes: list[float]) -> float:
    """Probability that the true Sharpe ratio is above what the best of the trials would show by luck."""
    n = len(returns)
    sr = sharpe(returns)
    skew = _moment(returns, 3)
    kurt = _moment(returns, 4)
    trials = len(trial_sharpes)
    variance = statistics.pvariance(trial_sharpes) if trials > 1 else 0.0
    z = NormalDist()
    expected_max = 0.0
    if trials > 1:
        expected_max = math.sqrt(variance) * (
            (1 - EULER_GAMMA) * z.inv_cdf(1 - 1 / trials) + EULER_GAMMA * z.inv_cdf(1 - 1 / (trials * math.e))
        )
    denominator = math.sqrt(max(1e-12, 1 - skew * sr + (kurt - 1) / 4 * sr**2))
    return z.cdf((sr - expected_max) * math.sqrt(n - 1) / denominator)


def _moment(values: list[float], order: int) -> float:
    mean = statistics.fmean(values)
    sd = statistics.pstdev(values)
    if sd == 0:
        return 0.0 if order == 3 else 3.0
    return statistics.fmean(((v - mean) / sd) ** order for v in values)


def probability_of_overfitting(variant_returns: list[list[float]], blocks: int) -> float:
    """PBO by combinatorially symmetric cross-validation over `blocks` equal slices of history."""
    n = len(variant_returns[0])
    bounds = _bounds(n, blocks)
    sums = [[(e - b, sum(r[b:e]), sum(x * x for x in r[b:e])) for b, e in bounds] for r in variant_returns]

    def sharpe_of(variant: int, chosen_blocks) -> float:
        count = sum(sums[variant][b][0] for b in chosen_blocks)
        total = sum(sums[variant][b][1] for b in chosen_blocks)
        squares = sum(sums[variant][b][2] for b in chosen_blocks)
        if count < 2:
            return 0.0
        variance = (squares - total * total / count) / (count - 1)
        return (total / count) / math.sqrt(variance) if variance > 1e-30 else 0.0

    logits = []
    variants_ = range(len(variant_returns))
    for tuning_blocks in combinations(range(blocks), blocks // 2):
        unseen_blocks = [b for b in range(blocks) if b not in tuning_blocks]
        tuned = [sharpe_of(v, tuning_blocks) for v in variants_]
        best = max(variants_, key=lambda v: tuned[v])
        outside = [sharpe_of(v, unseen_blocks) for v in variants_]
        rank = sorted(outside).index(outside[best]) + 1
        relative = rank / (len(variant_returns) + 1)
        logits.append(math.log(relative / (1 - relative)))
    return sum(1 for x in logits if x <= 0) / len(logits)


@dataclass(frozen=True)
class Verdict:
    outcome: str  # "passes", "inconclusive" or "does not pass"
    reasons: list[str] = field(default_factory=list)


def judge(unseen_return: float, tuning_return: float, max_drawdown: float, deflated_sharpe: float, pbo: float) -> Verdict:
    reasons = []
    if unseen_return <= 0:
        reasons.append("loses money after costs")
        if tuning_return > 0:
            reasons.append("fits the past only")
    if max_drawdown > LIVE_LOSS_LIMIT:
        reasons.append(f"drawdown above the {LIVE_LOSS_LIMIT:.0%} live loss limit")
    if pbo > MAX_PBO:
        reasons.append("overfitting is likely (PBO above 20%)")
    if reasons:
        return Verdict("does not pass", reasons)
    if deflated_sharpe < MIN_DEFLATED_SHARPE:
        return Verdict("inconclusive", ["the profit could be luck (Deflated Sharpe confidence below 95%)"])
    return Verdict("passes", [])
