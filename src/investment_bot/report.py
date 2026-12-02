"""Story 1: validate the baseline strategy on history, net of costs, and write the report.

Usage: PYTHONPATH=src python -m investment_bot.report
Writes reports/story-1-validation.json and reports/story-1-validation.md.
"""

import csv
import hashlib
import json
import statistics
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path

from investment_bot.simulation import Bar, KrakenCosts, MarketHistory, simulate
from investment_bot.strategy import RiskRules, variants
from investment_bot.validation import (
    MAX_PBO,
    MIN_DEFLATED_SHARPE,
    LIVE_LOSS_LIMIT,
    cpcv_paths,
    cpcv_splits,
    deflated_sharpe,
    judge,
    max_drawdown,
    probability_of_overfitting,
    sharpe,
)

INITIAL_EQUITY = 100.0
CPCV = {"groups": 6, "test_groups": 2, "purge_days": 20, "embargo_days": 5}
PBO_BLOCKS = 10
CODE_FILES = ["strategy.py", "simulation.py", "validation.py", "report.py"]


def _read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def load_markets(root: Path, funding_from_reconstruction: set[str]) -> dict[str, MarketHistory]:
    """Join each market's history: the other venue before Kraken's first trading day, Kraken from then on.

    Funding: Kraken's real funding where it exists; before that, the source chosen per market in
    docs/analysis/funding-sources.md (Binance's real funding, or Kraken's mark/spot premium).
    """
    root = Path(root)
    universe = json.loads((root / "config/universe.json").read_text())["markets"]
    markets = {}
    for m in universe:
        symbol, other, first = m["symbol"], m.get("history_symbol"), m["first_trading"]
        bars, sources = {}, {}
        kraken_days = [r["time_utc"][:10] for r in _read(root / f"data/kraken/{symbol}_1d.csv")]
        switch = min((d for d in kraken_days if d >= first), default=first)  # first Kraken candle
        for r in _read(root / f"data/binance/{other}_1d.csv") if other else []:
            day = r["time_utc"][:10]
            if day < switch:
                bars[day] = _bar(day, r)
                sources[day] = r.get("source") or "binance-usdm"
        for r in _read(root / f"data/kraken/{symbol}_1d.csv"):
            day = r["time_utc"][:10]
            if day >= first:
                bars[day] = _bar(day, r)
                sources[day] = "kraken"

        funding, funding_sources = {}, {}
        real = defaultdict(float)
        for r in _read(root / f"data/kraken/{symbol}_funding.csv"):
            real[r["timestamp_utc"][:10]] += float(r["relative_funding_rate"])
        real_start = min(real) if real else "9999-12-31"
        if symbol in funding_from_reconstruction:
            spot = {r["time_utc"][:10]: float(r["close"]) for r in _read(root / f"data/kraken/{symbol}_spot_1d.csv")}
            substitute, label = {}, "kraken mark/spot reconstruction"
            for r in _read(root / f"data/kraken/{symbol}_mark_1d.csv"):
                day = r["time_utc"][:10]
                if spot.get(day):
                    substitute[day] = (float(r["close"]) - spot[day]) / spot[day]
        else:
            substitute, label = defaultdict(float), "binance-usdm"
            for r in _read(root / f"data/binance/{other}_funding.csv") if other else []:
                substitute[r["timestamp_utc"][:10]] += float(r["funding_rate"])
        for day in bars:
            if day >= real_start:
                funding[day], funding_sources[day] = real.get(day, 0.0), "kraken"
            elif day in substitute:
                funding[day], funding_sources[day] = substitute[day], label

        ordered = [bars[d] for d in sorted(bars)]
        markets[symbol] = MarketHistory(symbol, ordered, funding, sources, funding_sources)
    return markets


def _bar(day: str, r: dict) -> Bar:
    return Bar(day, float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"]))


def _returns(equity: list[tuple[str, float]]) -> list[float]:
    values = [e for _, e in equity]
    return [values[i] / values[i - 1] - 1 if values[i - 1] > 0 else 0.0 for i in range(1, len(values))]


def _compound(returns: list[float]) -> float:
    total = 1.0
    for r in returns:
        total *= 1 + r
    return total - 1


def _curve(returns: list[float]) -> list[float]:
    curve, value = [1.0], 1.0
    for r in returns:
        value *= 1 + r
        curve.append(value)
    return curve


def _ranges(day_sources: dict[str, str]) -> dict[str, str]:
    by_source = defaultdict(list)
    for day, source in day_sources.items():
        by_source[source].append(day)
    return {s: f"{min(d)} to {max(d)}" for s, d in sorted(by_source.items(), key=lambda x: min(x[1]))}


def _months(first: str, last: str) -> float:
    from datetime import date

    return max(1e-9, (date.fromisoformat(last) - date.fromisoformat(first)).days / 30.4375)


def _r(x: float) -> float:
    return round(x, 6)


def run_validation(markets: dict[str, MarketHistory], root: Path) -> dict:
    rules, costs = RiskRules(), KrakenCosts()
    tried = variants()
    runs = [simulate(markets, p, rules, costs, INITIAL_EQUITY) for p in tried]
    returns = [_returns(run.equity) for run in runs]
    days = [d for d, _ in runs[0].equity][1:]
    n = len(days)

    splits = cpcv_splits(n, CPCV["groups"], CPCV["test_groups"], CPCV["purge_days"], CPCV["embargo_days"])
    chosen = [max(range(len(tried)), key=lambda v: sharpe([returns[v][i] for i in train])) for train, _ in splits]
    tuning = statistics.fmean(_compound([returns[chosen[s]][i] for i in train]) for s, (train, _) in enumerate(splits))
    paths = [[returns[chosen[s]][i] for i, s in path] for path in cpcv_paths(n, CPCV["groups"], splits)]
    totals = sorted((_compound(p), k) for k, p in enumerate(paths))
    median_path = paths[totals[len(totals) // 2][1]]
    unseen_return = totals[len(totals) // 2][0]
    worst_drawdown = max(max_drawdown(_curve(p)) for p in paths)
    dsr = deflated_sharpe(median_path, [sharpe(r) for r in returns])
    pbo = probability_of_overfitting(returns, PBO_BLOCKS)
    verdict = judge(unseen_return, tuning, worst_drawdown, dsr, pbo)

    representative = Counter(chosen).most_common(1)[0][0]
    trades = runs[representative].trades
    first_day, last_day = runs[0].equity[0][0], runs[0].equity[-1][0]

    def cost_breakdown(ts):
        return {"fees": _r(sum(t.fees for t in ts)), "slippage": _r(sum(t.slippage for t in ts)),
                "funding": _r(sum(t.funding for t in ts)),
                "liquidations": sum(1 for t in ts if t.exit_reason == "liquidation")}

    per_market = {}
    for symbol, m in markets.items():
        ts = [t for t in trades if t.symbol == symbol]
        per_market[symbol] = {
            "net_profit": _r(sum(t.pnl for t in ts) / INITIAL_EQUITY),
            "trades": len(ts),
            "trades_per_month": _r(len(ts) / _months(m.bars[0].day, m.bars[-1].day)),
            "costs": cost_breakdown(ts),
            "period": f"{m.bars[0].day} to {m.bars[-1].day}",
            "price_sources": _ranges(m.sources),
            "funding_sources": _ranges(m.funding_sources),
        }

    code = hashlib.sha256()
    for name in CODE_FILES:
        code.update((Path(__file__).parent / name).read_bytes())
    manifests = {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(Path(root).glob("data/*/manifest.json"))
    }

    return {
        "portfolio": {
            "verdict": verdict.outcome,
            "reasons": verdict.reasons,
            "net_profit_unseen": _r(unseen_return),
            "net_profit_tuning": _r(tuning),
            "max_drawdown_unseen": _r(worst_drawdown),
            "deflated_sharpe": _r(dsr),
            "pbo": _r(pbo),
            "trades": len(trades),
            "trades_per_month": _r(len(trades) / _months(first_day, last_day)),
            "costs": cost_breakdown(trades),
            "period": f"{first_day} to {last_day}",
            "representative_variant": asdict(tried[representative]),
        },
        "markets": per_market,
        "settings": {
            "initial_equity": INITIAL_EQUITY,
            "costs": asdict(costs),
            "risk_rules": asdict(rules),
            "variants_tried": len(tried),
            "cross_validation": CPCV,
            "pbo_blocks": PBO_BLOCKS,
            "thresholds": {"max_drawdown": LIVE_LOSS_LIMIT, "min_deflated_sharpe": MIN_DEFLATED_SHARPE, "max_pbo": MAX_PBO},
        },
        "provenance": {"data_manifests_sha256": manifests, "code_sha256": code.hexdigest()},
    }


def to_markdown(report: dict) -> str:
    p = report["portfolio"]
    pct = lambda x: f"{x * 100:.1f}%"
    lines = [
        "# Story 1 — Validation of the baseline strategy",
        "",
        f"**Verdict: {p['verdict']}.**" + (f" Reasons: {'; '.join(p['reasons'])}." if p["reasons"] else ""),
        "",
        "## Portfolio",
        "",
        "Figures on unseen data come from combinatorial purged cross-validation (median of the unseen paths for the profit, "
        "worst path for the drawdown). Trades and costs come from the full-history run of the variant chosen most often.",
        "",
        "| Measure | Value | Limit |",
        "| --- | --- | --- |",
        f"| Net profit on unseen data | {pct(p['net_profit_unseen'])} | above 0 |",
        f"| Net profit on tuning data (mean) | {pct(p['net_profit_tuning'])} | for comparison |",
        f"| Maximum drawdown on unseen data | {pct(p['max_drawdown_unseen'])} | at most {pct(LIVE_LOSS_LIMIT)} |",
        f"| Deflated Sharpe confidence | {pct(p['deflated_sharpe'])} | at least {pct(MIN_DEFLATED_SHARPE)} |",
        f"| Probability of backtest overfitting | {pct(p['pbo'])} | at most {pct(MAX_PBO)} |",
        f"| Trades | {p['trades']} | |",
        f"| Trades per month | {p['trades_per_month']:.1f} | |",
        f"| Costs paid (EUR, from EUR {report['settings']['initial_equity']:.0f}) | fees {p['costs']['fees']:.2f}, "
        f"slippage {p['costs']['slippage']:.2f}, funding {p['costs']['funding']:.2f}, liquidations {p['costs']['liquidations']} | |",
        f"| Period | {p['period']} | |",
        "",
        "## Markets (for information only)",
        "",
        "| Market | Net profit | Trades | Trades per month | Fees + slippage + funding (EUR) | Period | Price sources | Funding sources |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for symbol, m in report["markets"].items():
        c = m["costs"]
        lines.append(
            f"| {symbol} | {pct(m['net_profit'])} | {m['trades']} | {m['trades_per_month']:.1f} | "
            f"{c['fees'] + c['slippage'] + c['funding']:.2f} | {m['period']} | "
            + "; ".join(f"{s}: {r}" for s, r in m["price_sources"].items()) + " | "
            + "; ".join(f"{s}: {r}" for s, r in m["funding_sources"].items()) + " |"
        )
    s = report["settings"]
    lines += [
        "",
        "## What produced this report",
        "",
        f"- Variants tried: {s['variants_tried']}; representative variant: `{json.dumps(p['representative_variant'])}`",
        f"- Costs: `{json.dumps(s['costs'])}`; risk rules: `{json.dumps(s['risk_rules'])}`",
        f"- Cross-validation: `{json.dumps(s['cross_validation'])}`; PBO blocks: {s['pbo_blocks']}",
        f"- Code: `{report['provenance']['code_sha256']}`",
    ] + [f"- Data `{k}`: `{v}`" for k, v in report["provenance"]["data_manifests_sha256"].items()]
    return "\n".join(lines) + "\n"


def main() -> None:
    root = Path(".")
    report = run_validation(load_markets(root, funding_from_reconstruction={"PF_PAXGUSD"}), root)
    out = root / "reports"
    out.mkdir(exist_ok=True)
    (out / "story-1-validation.json").write_text(json.dumps(report, indent=2) + "\n")
    (out / "story-1-validation.md").write_text(to_markdown(report))
    print(to_markdown(report))


if __name__ == "__main__":
    main()
