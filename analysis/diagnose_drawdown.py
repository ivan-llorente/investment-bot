"""Where does the maximum drawdown on unseen data come from?

Rebuilds the cross-validated unseen paths exactly as the report does, takes the path with the deepest
drawdown, and attributes the fall from peak to trough to markets, sides and exit reasons using each
trade's daily mark-to-market. Also lists the deepest drawdowns of every variant over the full history.

Run: PYTHONPATH=src python analysis/diagnose_drawdown.py [baseline|regime]
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

from investment_bot.report import (CPCV, INITIAL_EQUITY, _curve, _returns, load_markets)
from investment_bot.simulation import KrakenCosts, simulate
from investment_bot.specialists import review_with
from investment_bot.strategy import RiskRules, variants
from investment_bot.validation import cpcv_paths, cpcv_splits, sharpe

ROOT = Path(__file__).resolve().parent.parent


def daily_contributions(run, markets):
    """day -> {(symbol, side, exit_reason): change in mark-to-market value that day}."""
    closes = {s: {b.day: b.close for b in m.bars} for s, m in markets.items()}
    days = [d for d, _ in run.equity]
    out = defaultdict(lambda: defaultdict(float))
    for t in run.trades:
        key = (t.symbol, "long" if t.side > 0 else "short", t.exit_reason)
        previous = 0.0
        for d in days:
            if d < t.entry_day:
                continue
            if t.exit_day is not None and d >= t.exit_day:
                value = t.pnl
            else:
                c = closes[t.symbol].get(d)
                if c is None:
                    continue
                value = t.side * t.quantity * (c - t.entry_price)
            out[d][key] += value - previous
            previous = value
            if t.exit_day is not None and d >= t.exit_day:
                break
    return out


def drawdown_window(curve):
    peak_i, best = 0, (0.0, 0, 0)
    for i, v in enumerate(curve):
        if v > curve[peak_i]:
            peak_i = i
        dd = (curve[peak_i] - v) / curve[peak_i]
        if dd > best[0]:
            best = (dd, peak_i, i)
    return best


def main(step):
    markets = load_markets(ROOT, funding_from_reconstruction={"PF_PAXGUSD"})
    review = review_with(er_threshold=0.25) if step == "regime" else None
    rules, costs = RiskRules(), KrakenCosts()
    configs = variants()
    runs = [simulate(markets, p, rules, costs, INITIAL_EQUITY, review=review) for p in configs]
    returns = [_returns(r.equity) for r in runs]
    days = [d for d, _ in runs[0].equity][1:]
    n = len(returns[0])
    splits = cpcv_splits(n, CPCV["groups"], CPCV["test_groups"], CPCV["purge_days"], CPCV["embargo_days"])
    chosen = [max(range(len(configs)), key=lambda v: sharpe([returns[v][i] for i in train])) for train, _ in splits]
    paths = cpcv_paths(n, CPCV["groups"], splits)

    worst = max(((drawdown_window(_curve([returns[chosen[s]][i] for i, s in p])), k) for k, p in enumerate(paths)))
    (dd, peak, trough), k = worst
    path = paths[k]
    # curve index j is the value after returns[0..j-1]; the fall happens on returns peak..trough-1
    window = path[peak:trough]
    print(f"step={step}  worst path {k}: drawdown {dd:.1%} from {days[peak - 1] if peak else days[0]} to {days[trough - 1]}"
          f" ({trough - peak} days)")
    used = sorted({chosen[s] for _, s in window})
    print("variants used in the window:", [(v, configs[v].horizons, configs[v].stop_atr, configs[v].trail_atr) for v in used])

    contributions = {v: daily_contributions(runs[v], markets) for v in used}
    equity = {v: dict(runs[v].equity) for v in used}
    all_days = [d for d, _ in runs[0].equity]
    by_key = defaultdict(float)
    for i, s in window:
        v = chosen[s]
        day, prev_day = all_days[i + 1], all_days[i]
        for key, change in contributions[v][day].items():
            by_key[key] += change / equity[v][prev_day]
    total = sum(by_key.values())
    print(f"attributed fall: {total:.1%} (simple sum of daily returns; drawdown is compounded)")

    def group(index):
        g = defaultdict(float)
        for key, value in by_key.items():
            g[key[index]] += value
        return sorted(g.items(), key=lambda x: x[1])

    for name, index in (("market", 0), ("side", 1), ("exit reason", 2)):
        print(f"\nby {name}:")
        for label, value in group(index):
            print(f"  {label}: {value:+.1%}")

    print("\nthe ten trades that lost most inside the window:")
    losers = []
    for v in used:
        first, last = days[peak - 1] if peak else days[0], days[trough - 1]
        for t in runs[v].trades:
            if t.entry_day <= last and (t.exit_day or "9999") >= first:
                losers.append((t.pnl or 0.0, v, t))
    seen = set()
    for pnl, v, t in sorted(losers, key=lambda x: x[0])[:20]:
        key = (t.symbol, t.entry_day)
        if key in seen:
            continue
        seen.add(key)
        print(f"  {t.symbol} {'long' if t.side > 0 else 'short'} {t.entry_day} -> {t.exit_day} {t.exit_reason}: "
              f"EUR {pnl:+.2f}, held {t.days_held} d, margin {t.margin:.2f}")
        if len(seen) == 10:
            break

    print("\ndeepest drawdown of each variant over the full history:")
    for v, run in enumerate(runs):
        curve = [e for _, e in run.equity]
        d, p, t = drawdown_window(curve)
        print(f"  variant {v:2d} {configs[v].horizons} stop {configs[v].stop_atr} trail {configs[v].trail_atr}: "
              f"{d:.1%} from {run.equity[p][0]} to {run.equity[t][0]}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "baseline")
