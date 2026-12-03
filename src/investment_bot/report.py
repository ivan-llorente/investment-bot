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
from investment_bot.specialists import MacroData, review_with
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
CODE_FILES = ["strategy.py", "specialists.py", "triggers.py", "simulation.py", "validation.py", "report.py"]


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
    manifest = json.loads((root / "data/kraken/manifest.json").read_text())
    # The candle of the download day is still open: using it would decide on a price that did not exist yet.
    closed_before = manifest.get("downloaded_until_utc", "9999-12-31")[:10]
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

        open_interest = {}
        raw = root / f"data/kraken_raw/{symbol}_open_interest_raw.json"
        if raw.exists():
            result = json.loads(raw.read_text()).get("result", {})
            for t, ohlc in zip(result.get("timestamp", []), result.get("data", [])):
                open_interest[iso_day(t)] = float(ohlc[3])  # open interest at the close of the day

        ordered = [bars[d] for d in sorted(bars) if d < closed_before]
        markets[symbol] = MarketHistory(symbol, ordered, funding, sources, funding_sources, open_interest)
    return markets


def iso_day(seconds: int) -> str:
    from datetime import UTC, datetime

    return datetime.fromtimestamp(int(seconds), UTC).strftime("%Y-%m-%d")


def load_macro(root: Path, markets: dict[str, MarketHistory]) -> MacroData | None:
    """VIX/VIX3M ratio from Cboe and the 60-day correlation of BTC with the S&P 500 (FRED), by US trading day."""
    root = Path(root)
    if not (root / "data/macro/vix.csv").exists():
        return None
    btc_bars = markets["PF_XBTUSD"].bars if "PF_XBTUSD" in markets else []
    return macro_from_rows(*(_read(root / f"data/macro/{n}.csv") for n in ("vix", "vix3m", "sp500")), btc_bars)


def macro_from_rows(vix_rows: list[dict], vix3m_rows: list[dict], sp500_rows: list[dict], btc_bars: list) -> MacroData:
    """The cross-market values from the published series, as the backtest and the live service both read them."""
    from datetime import datetime

    from investment_bot.specialists import btc_market_regime

    def cboe(rows):
        return {datetime.strptime(r["DATE"], "%m/%d/%Y").strftime("%Y-%m-%d"): float(r["CLOSE"]) for r in rows}

    vix, vix3m = cboe(vix_rows), cboe(vix3m_rows)
    ratio = {d: vix[d] / vix3m[d] for d in vix if d in vix3m and vix3m[d]}
    spx = {r["observation_date"]: float(r["SP500"]) for r in sp500_rows if r.get("SP500") not in (None, "", ".")}
    btc = {b.day: b.close for b in btc_bars}
    common = sorted(d for d in spx if d in btc)
    correlation = {}
    for i in range(61, len(common)):
        window = common[i - 61:i + 1]
        a = [btc[window[k]] / btc[window[k - 1]] - 1 for k in range(1, len(window))]
        b = [spx[window[k]] / spx[window[k - 1]] - 1 for k in range(1, len(window))]
        try:
            correlation[common[i]] = round(statistics.correlation(a, b), 6)
        except statistics.StatisticsError:  # a window without movement has no correlation: the day stays unknown
            pass
    regime = btc_market_regime([b.day for b in btc_bars], [b.close for b in btc_bars])
    return MacroData(ratio, correlation, regime)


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


def _evaluate(markets: dict[str, MarketHistory], configs: list, prior_trial_sharpes: list[float]) -> dict:
    """Run every variant of a step, then cross-validate, deflate and judge it.

    `configs` holds (TrendParams, review) pairs. The Deflated Sharpe counts the variants of this step
    plus every variant tried in earlier steps.
    """
    costs = KrakenCosts()
    runs = [simulate(markets, p, rules, costs, INITIAL_EQUITY, review=review, **extra) for p, review, rules, extra in
            ((c[0], c[1], c[2] if len(c) > 2 else RiskRules(), c[3] if len(c) > 3 else {}) for c in configs)]
    returns = [_returns(run.equity) for run in runs]
    n = len(returns[0])

    splits = cpcv_splits(n, CPCV["groups"], CPCV["test_groups"], CPCV["purge_days"], CPCV["embargo_days"])
    chosen = [max(range(len(configs)), key=lambda v: sharpe([returns[v][i] for i in train])) for train, _ in splits]
    tuning = statistics.fmean(_compound([returns[chosen[s]][i] for i in train]) for s, (train, _) in enumerate(splits))
    paths = [[returns[chosen[s]][i] for i, s in path] for path in cpcv_paths(n, CPCV["groups"], splits)]
    totals = sorted((_compound(p), k) for k, p in enumerate(paths))
    median_path = paths[totals[len(totals) // 2][1]]
    trial_sharpes = prior_trial_sharpes + [sharpe(r) for r in returns]
    unseen_return = totals[len(totals) // 2][0]
    worst_drawdown = max(max_drawdown(_curve(p)) for p in paths)
    dsr = deflated_sharpe(median_path, trial_sharpes)
    pbo = probability_of_overfitting(returns, PBO_BLOCKS)
    representative = Counter(chosen).most_common(1)[0][0]
    first_day, last_day = runs[0].equity[0][0], runs[0].equity[-1][0]
    trades = runs[representative].trades
    return {
        "verdict": judge(unseen_return, tuning, worst_drawdown, dsr, pbo),
        "net_profit_unseen": unseen_return,
        "net_profit_tuning": tuning,
        "max_drawdown_unseen": worst_drawdown,
        "deflated_sharpe": dsr,
        "pbo": pbo,
        "trades": trades,
        "trades_per_month": len(trades) / _months(first_day, last_day),
        "first_day": first_day,
        "last_day": last_day,
        "representative": representative,
        "trial_sharpes": trial_sharpes,
        "variant_results": [
            {"full_history_return": _r(run.equity[-1][1] / run.equity[0][1] - 1),
             "full_history_max_drawdown": _r(max_drawdown([e for _, e in run.equity])),
             "daily_sharpe": _r(sharpe(r)), "trades": len(run.trades),
             "times_chosen_by_cross_validation": chosen.count(k)}
            for k, (run, r) in enumerate(zip(runs, returns))
        ],
    }


def _provenance(root: Path) -> dict:
    code = hashlib.sha256()
    for name in CODE_FILES:
        code.update((Path(__file__).parent / name).read_bytes())
    manifests = {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(Path(root).glob("data/*/manifest.json"))
    }
    return {"data_manifests_sha256": manifests, "code_sha256": code.hexdigest()}


def _cost_breakdown(ts) -> dict:
    return {"fees": _r(sum(t.fees for t in ts)), "slippage": _r(sum(t.slippage for t in ts)),
            "funding": _r(sum(t.funding for t in ts)),
            "liquidations": sum(1 for t in ts if t.exit_reason == "liquidation")}


def run_validation(markets: dict[str, MarketHistory], root: Path) -> dict:
    tried = variants()
    rules, costs = RiskRules(), KrakenCosts()
    e = _evaluate(markets, [(p, None) for p in tried], [])
    verdict, representative, trades = e["verdict"], e["representative"], e["trades"]
    unseen_return, tuning, worst_drawdown, dsr, pbo = (
        e["net_profit_unseen"], e["net_profit_tuning"], e["max_drawdown_unseen"], e["deflated_sharpe"], e["pbo"])
    first_day, last_day = e["first_day"], e["last_day"]
    cost_breakdown = _cost_breakdown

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
        "provenance": _provenance(root),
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


_REGIME = [{"er_threshold": er} for er in (0.25, 0.35)]
_FUNDING = [{**r, "z_threshold": z} for r in _REGIME for z in (2.0, 2.5)]
_OPEN_INTEREST = [{**f, "oi_lookback": n} for f in _FUNDING for n in (5, 10)]
_CROSS_MARKET = [{**o, "vix_threshold": v} for o in _OPEN_INTEREST for v in (1.0, 1.05)]
_TRIGGERS = [{"trigger": t, "structural_stop": st} for t in ("pullback", "breakout") for st in (False, True)]
STEPS = [
    ("baseline", [{}]),
    ("+ regime", _REGIME),
    ("+ funding", _FUNDING),
    ("+ open interest", _OPEN_INTEREST),
    ("+ cross-market", _CROSS_MARKET),
    # Each family alone on the baseline, to see whether it helps without the regime filter underneath.
    ("baseline + funding only", [{"z_threshold": z} for z in (2.0, 2.5)]),
    ("baseline + open interest only", [{"oi_lookback": n} for n in (5, 10)]),
    ("baseline + cross-market only", [{"vix_threshold": v} for v in (1.0, 1.05)]),
    # The design document's limit on exposure to BTC (portfolio risk), as a multiple of equity.
    ("baseline + BTC exposure limit", [{"btc_exposure_limit": x} for x in (0.15, 0.30)]),
    ("baseline + open interest + BTC exposure limit",
     [{"oi_lookback": n, "btc_exposure_limit": x} for n in (5, 10) for x in (0.15, 0.30)]),
    # The design document's entry: the daily setup arms, a trigger on 4-hour candles picks the moment.
    ("baseline + entry trigger", _TRIGGERS),
    ("baseline + entry trigger + open interest", [{**t, "oi_lookback": n} for t in _TRIGGERS for n in (5, 10)]),
    # Chosen after seeing the two steps above (structural stops raise the drawdown): each trigger with the ATR stop.
    ("baseline + pullback trigger (ATR stop)", [{"trigger": "pullback"}]),
    ("baseline + pullback trigger (ATR stop) + open interest", [{"trigger": "pullback", "oi_lookback": n} for n in (5, 10)]),
    ("baseline + breakout trigger (ATR stop)", [{"trigger": "breakout"}]),
    # On top of the best so far (pullback with the ATR stop and open interest), one addition at a time.
    ("pullback + open interest + BTC bull/bear regime",
     [{"trigger": "pullback", "oi_lookback": n, "market_regime": r} for n in (5, 10)
      for r in ("no shorts in bull", "follow the regime")]),
    *[(f"{name} + open interest", [{"trigger": name, "oi_lookback": n} for n in (5, 10)])
      for name in ("pullback + volume", "pullback + rsi", "pullback + one-hour turn", "pullback + 2 of 3 confirmations")],
    # Ivan, 2026-12-02: the trigger on 1-hour candles, to trade more often (the daily setup is unchanged).
    ("baseline + pullback trigger on 1-hour candles", [{"trigger": "pullback on 1-hour candles"}]),
    ("baseline + pullback trigger on 1-hour candles + open interest",
     [{"trigger": "pullback on 1-hour candles", "oi_lookback": n} for n in (5, 10)]),
    # Entering with a limit order at the trigger candle's close: maker fee and no slippage when it rests.
    ("pullback (4 hours) + open interest, limit entry",
     [{"trigger": "pullback", "oi_lookback": n, "entry_order": "limit"} for n in (5, 10)]),
    ("pullback on 1-hour candles + open interest, limit entry",
     [{"trigger": "pullback on 1-hour candles", "oi_lookback": n, "entry_order": "limit"} for n in (5, 10)]),
]


def _rules(setting: dict) -> RiskRules:
    return RiskRules(btc_exposure_limit=setting.get("btc_exposure_limit"))


_ENGINE_KEYS = {"btc_exposure_limit", "trigger", "structural_stop", "entry_order"}


def _specialists(setting: dict) -> dict:
    return {k: v for k, v in setting.items() if k not in _ENGINE_KEYS}


def _entry(setting: dict, intraday: dict | None) -> dict:
    """Engine options of a setting: the entry trigger's 4-hour bars and the kind of initial stop."""
    if "trigger" not in setting:
        return {}
    if intraday is None:
        raise ValueError("an entry trigger needs the hourly candles in data/intraday")
    return {"intraday": intraday[setting["trigger"]], "structural_stop": setting.get("structural_stop", False),
            "entry_order": setting.get("entry_order", "market")}


def load_intraday(root: Path, markets: dict[str, MarketHistory]) -> dict | None:
    """Trigger name -> symbol -> day -> 4-hour bars with the trigger's flags, from closed hourly candles only."""
    import gzip

    from investment_bot.triggers import TRIGGERS, Candle, confirm, pullback, require, resample

    root = Path(root)
    manifest = root / "data/intraday/manifest.json"
    if not manifest.exists():
        return None
    closed_before = json.loads(manifest.read_text()).get("downloaded_until_utc", "9999-12-31")[:10]
    candles = {}
    for symbol in markets:
        path = root / f"data/intraday/{symbol}_1h.csv.gz"
        if not path.exists():
            continue
        with gzip.open(path, "rt", newline="") as f:
            hourly = [Candle(r["time_utc"], float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"]),
                             float(r["volume"] or 0)) for r in csv.DictReader(f) if r["time_utc"][:10] < closed_before]
        candles[symbol] = (hourly, resample(hourly, 4))
    built = {name: {} for name in list(TRIGGERS) + list(CONFIRMED) + ["pullback on 1-hour candles"]}
    for symbol, (hourly, four) in candles.items():
        for name, build in TRIGGERS.items():
            built[name][symbol] = build(four)
        built["pullback on 1-hour candles"][symbol] = pullback(hourly)
        pullbacks = confirm(built["pullback"][symbol], four, hourly)
        for name, (names, at_least) in CONFIRMED.items():
            built[name][symbol] = require(pullbacks, names, at_least)
    out = {}
    for name, per_symbol in built.items():
        out[name] = {}
        for symbol, bars in per_symbol.items():
            by_day = defaultdict(list)
            for bar in bars:
                by_day[bar.candle.day].append(bar)
            out[name][symbol] = dict(by_day)
    return out


# The pullback trigger with confirmations: (confirmations considered, how many must agree)
CONFIRMED = {
    "pullback + volume": (["volume"], 1),
    "pullback + rsi": (["rsi"], 1),
    "pullback + one-hour turn": (["one_hour"], 1),
    "pullback + 2 of 3 confirmations": (["volume", "rsi", "one_hour"], 2),
}


def run_progression(markets: dict[str, MarketHistory], root: Path, steps_to_run=None, macro: MacroData | None = None,
                    intraday: dict | None = None) -> dict:
    """Story 2: add the computed values one family at a time and measure each step with story 1's validation."""
    steps, trial_sharpes, ledger = [], [], []
    for name, settings in steps_to_run or STEPS:
        configs = [(p, review_with(**_specialists(s), macro=macro), _rules(s), _entry(s, intraday))
                   for s in settings for p in variants()]
        e = _evaluate(markets, configs, trial_sharpes)
        trial_sharpes = e["trial_sharpes"]
        steps.append({
            "step": name,
            "variants": len(configs),
            "trials_so_far": len(trial_sharpes),
            "specialist_settings": settings,
            "verdict": e["verdict"].outcome,
            "reasons": e["verdict"].reasons,
            "net_profit_unseen": _r(e["net_profit_unseen"]),
            "net_profit_tuning": _r(e["net_profit_tuning"]),
            "max_drawdown_unseen": _r(e["max_drawdown_unseen"]),
            "deflated_sharpe": _r(e["deflated_sharpe"]),
            "pbo": _r(e["pbo"]),
            "trades": len(e["trades"]),
            "trades_per_month": _r(e["trades_per_month"]),
            "costs": _cost_breakdown(e["trades"]),
            "period": f"{e['first_day']} to {e['last_day']}",
        })
        for (p, _, _, _), setting, result in zip(configs, [s for s in settings for _ in variants()], e["variant_results"]):
            ledger.append({"trial": len(ledger) + 1, "step": name, "horizons": list(p.horizons), "stop_atr": p.stop_atr,
                           "trail_atr": p.trail_atr, "time_exit_days": p.time_exit_days, "settings": setting, **result})
    return {"steps": steps, "trials": ledger, "provenance": _provenance(root)}


def _write_ledger(path: Path, trials: list[dict]) -> None:
    """Every variant tried, one row each, so any of them can be found and re-run later."""
    header = ["trial", "step", "settings", "horizons", "stop_atr", "trail_atr", "time_exit_days", "full_history_return",
              "full_history_max_drawdown", "daily_sharpe", "trades", "times_chosen_by_cross_validation"]
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=header)
        w.writeheader()
        for t in trials:
            w.writerow({**t, "settings": json.dumps(t["settings"], sort_keys=True), "horizons": "/".join(map(str, t["horizons"]))})


def progression_markdown(report: dict) -> str:
    pct = lambda x: f"{x * 100:.1f}%"
    lines = [
        "# Story 2 — Computed values added one family at a time",
        "",
        "Each step adds a family of computed values as a specialist that can only reduce or veto the baseline's trades. "
        "Every step is validated as in story 1 (combinatorial purged cross-validation on unseen data); the Deflated Sharpe "
        "counts every variant tried up to that step.",
        "",
        "| Step | Variants | Trials so far | Net profit unseen | Max drawdown unseen (limit 20%) | Deflated Sharpe (min 95%) | PBO (max 20%) | Trades per month | Verdict |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for s in report["steps"]:
        lines.append(
            f"| {s['step']} | {s['variants']} | {s['trials_so_far']} | {pct(s['net_profit_unseen'])} | "
            f"{pct(s['max_drawdown_unseen'])} | {pct(s['deflated_sharpe'])} | {pct(s['pbo'])} | "
            f"{s['trades_per_month']:.1f} | {s['verdict']}" + (f": {'; '.join(s['reasons'])}" if s["reasons"] else "") + " |"
        )
    lines += ["", f"Code: `{report['provenance']['code_sha256']}`"]
    lines += [f"Data `{k}`: `{v}`" for k, v in report["provenance"]["data_manifests_sha256"].items()]
    return "\n".join(lines) + "\n"


def main() -> None:
    root = Path(".")
    markets = load_markets(root, funding_from_reconstruction={"PF_PAXGUSD"})
    out = root / "reports"
    out.mkdir(exist_ok=True)
    report = run_validation(markets, root)
    (out / "story-1-validation.json").write_text(json.dumps(report, indent=2) + "\n")
    (out / "story-1-validation.md").write_text(to_markdown(report))
    progression = run_progression(markets, root, macro=load_macro(root, markets), intraday=load_intraday(root, markets))
    (out / "story-2-computed-values.json").write_text(json.dumps(progression, indent=2) + "\n")
    (out / "story-2-computed-values.md").write_text(progression_markdown(progression))
    _write_ledger(out / "story-2-trials.csv", progression["trials"])
    print(progression_markdown(progression))


if __name__ == "__main__":
    main()
