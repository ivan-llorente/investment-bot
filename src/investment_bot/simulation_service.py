"""The service that runs the strategy on live data (story 3), and later with real money (story 6).

Every hour it fetches Kraken's live data, replays the strategy from the start day with frozen parameters (the
earlier history only warms the indicators up), and records every trade with its reasons. Replaying from the
start each time makes the service survive restarts and keeps it identical to the backtest: a recorded trade
that comes out differently is reported, because it means the data behind it changed. In simulation mode no
order ever reaches Kraken, and the service holds no key that could send one.
"""

import html
import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Callable

from investment_bot.live_data import LiveMarket, stale_markets
from investment_bot.simulation import KrakenCosts, MarketHistory, Trade, simulate
from investment_bot.specialists import MacroData, btc_market_regime, review_with
from investment_bot.strategy import RiskRules, TrendParams
from investment_bot.triggers import pullback, resample
from investment_bot.validation import max_drawdown

Send = Callable[[str], None]


def _opinions(opinions) -> list[dict]:
    return [{"specialist": o.specialist, "verdict": o.verdict, "multiplier": o.multiplier, "values": o.values}
            for o in opinions]


def _trade(t: Trade) -> dict:
    # The replay closes what is still open at the end of the data: that is a position in progress, and its
    # result is what it would make if closed now.
    in_progress = t.exit_reason == "end of history"
    return {
        "symbol": t.symbol, "side": "long" if t.side > 0 else "short", "quantity": t.quantity, "in_progress": in_progress,
        "entry_day": t.entry_day, "entry_time": t.entry_time, "entry_price": t.entry_price, "stop": t.stop_history[0],
        "current_stop": t.stop_at_exit if in_progress else None,
        "notional_eur": t.quantity * t.entry_price, "size_reason": t.size_limited_by,
        "exit_day": None if in_progress else t.exit_day, "exit_price": None if in_progress else t.exit_price,
        "exit_reason": None if in_progress else t.exit_reason,
        "pnl_eur": t.pnl, "fees_eur": t.fees, "slippage_eur": t.slippage, "funding_eur": t.funding,
        "opinions": _opinions(t.opinions),
    }


def _key(t: dict) -> tuple:
    return t["symbol"], t["entry_day"], t["entry_time"]


def _intraday(markets: dict[str, LiveMarket], hours: int) -> dict:
    """Pullback trigger bars on candles of `hours` hours (1 or 4), built from the live hourly candles."""
    out = {}
    for symbol, m in markets.items():
        by_day = defaultdict(list)
        candles = m.hourly if hours == 1 else resample(m.hourly, hours)
        for bar in pullback(candles):
            by_day[bar.candle.day].append(bar)
        out[symbol] = dict(by_day)
    return out


def run_once(config: dict, fetch: Callable[[], dict[str, LiveMarket]], now: int, state_dir: Path, send: Send,
             ping: Callable[[], None] | None = None) -> dict:
    state_dir = Path(state_dir)
    state_dir.mkdir(parents=True, exist_ok=True)
    path = state_dir / "state.json"
    previous = json.loads(path.read_text()) if path.exists() else {}

    live = fetch()
    histories: dict[str, MarketHistory] = {s: m.history for s, m in live.items()}
    intraday = {hours: _intraday(live, hours) for hours in {c.get("trigger_hours", 1) for c in config["configurations"]}}
    btc = histories.get("PF_XBTUSD")
    macro = MacroData({}, {}, btc_market_regime([b.day for b in btc.bars], [b.close for b in btc.bars]) if btc else {})

    configurations = {}
    for c in config["configurations"]:
        params = TrendParams(horizons=tuple(c["horizons"]), stop_atr=c["stop_atr"], trail_atr=c["trail_atr"])
        result = simulate(histories, params, RiskRules(), KrakenCosts(), config["capital_eur"],
                          review=review_with(**c["specialists"], macro=macro),
                          intraday=intraday[c.get("trigger_hours", 1)], trade_from=config["start_day"])
        equity = [(d, e) for d, e in result.equity if d >= config["start_day"]]
        values = [e for _, e in equity] or [config["capital_eur"]]
        configurations[c["name"]] = {
            "equity_eur": values[-1], "return": values[-1] / config["capital_eur"] - 1,
            "max_drawdown": max_drawdown([config["capital_eur"]] + values),
            "trades": [_trade(t) for t in result.trades if t.entry_day >= config["start_day"]],
            "vetoes": [{"day": v.day, "symbol": v.symbol, "side": "long" if v.side > 0 else "short",
                        "opinions": _opinions(v.opinions)} for v in result.vetoes],
            "equity_curve": [[d, e] for d, e in equity],
            "horizons": c["horizons"], "trigger_hours": c.get("trigger_hours", 1), "specialists": c["specialists"],
            "counterfactual": c.get("counterfactual"),
        }

    # Rule 5: a trade recorded in an earlier run must come out the same on replay.
    for name, c in configurations.items():
        now_by_key = {_key(t): t for t in c["trades"]}
        for old in previous.get("configurations", {}).get(name, {}).get("trades", []):
            new = now_by_key.get(_key(old))
            if new is None or abs(new["entry_price"] - old["entry_price"]) > 1e-9 * max(1.0, old["entry_price"]):
                send(f"La repetición no coincide en la configuración {name}: la operación de {old['symbol']} "
                     f"del {old['entry_time'] or old['entry_day']} ha cambiado. Revisar los datos.")

    # Rule 3: stale markets are reported once, and so is their return.
    stale = stale_markets(live, now)
    notified = set(previous.get("stale_notified", []))
    for symbol in sorted(set(stale) - notified):
        send(f"Datos parados en {symbol} (última vela cerrada: {stale[symbol] or 'ninguna'}). "
             "No se abren posiciones en ese mercado.")
    for symbol in sorted(notified - set(stale)):
        send(f"{symbol} vuelve a tener datos. Se puede volver a abrir posiciones.")

    # Rule 5: compare with what the backtest gave for periods of the same length; warn once per divergence.
    expectations_path = state_dir / "expectations.json"
    expectations = json.loads(expectations_path.read_text()) if expectations_path.exists() else {}
    start = datetime.strptime(config["start_day"], "%Y-%m-%d").replace(tzinfo=UTC)
    elapsed = max(1, int((now - start.timestamp()) // 86400))
    warned = set(previous.get("divergence_notified", []))
    for name, c in configurations.items():
        if name not in expectations:
            continue
        comparison = compare_with_backtest(elapsed, c["max_drawdown"], len(c["trades"]), expectations[name]["equity"],
                                           expectations[name]["entries_per_day"])
        c["backtest"] = comparison
        if comparison["diverges"] and name not in warned:
            send(f"La simulación diverge del backtest en la configuración {name}: caída de {c['max_drawdown']:.1%} "
                 f"en {elapsed} días, peor que la peor del backtest en periodos iguales ({comparison['worst_drawdown']:.1%}).")
            warned.add(name)

    quotes = previous.get("quotes", {})
    hour = datetime.fromtimestamp(now, UTC).strftime("%Y-%m-%dT%H:00:00Z")
    quotes[hour] = {s: [m.bid, m.ask] for s, m in live.items() if m.bid and m.ask}

    state = {
        "mode": config.get("mode", "simulation"),
        "last_run_utc": datetime.fromtimestamp(now, UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "start_day": config["start_day"], "capital_eur": config["capital_eur"],
        "stale_notified": sorted(stale), "divergence_notified": sorted(warned),
        "configurations": configurations, "quotes": quotes,
        "prices": {sym: m.hourly[-1].close for sym, m in live.items() if m.hourly},
    }
    _write_market_charts(state_dir / "market", live, macro)
    path.write_text(json.dumps(state, indent=1, default=str) + "\n")
    (state_dir / "index.html").write_text(page(state))
    if ping:
        ping()
    return state


CHART_CANDLES = {"1d": 180, "4h": 180, "1h": 240}


def _value_zone(candles: list) -> list[float]:
    out, ema = [], None
    for c in candles:
        ema = c.close if ema is None else ema + 2 / 21 * (c.close - ema)
        out.append(round(ema, 8))
    return out


def _write_market_charts(folder: Path, live: dict[str, LiveMarket], macro: MacroData) -> None:
    """Per market, the candles of each timeframe with the value zone, and the BTC regime, for the web app's charts."""
    from investment_bot.triggers import Candle

    folder.mkdir(parents=True, exist_ok=True)
    for symbol, m in live.items():
        daily = [Candle(f"{b.day}T00:00:00Z", b.open, b.high, b.low, b.close) for b in m.history.bars]
        series = {"1d": daily, "4h": resample(m.hourly, 4), "1h": m.hourly}
        chart = {"symbol": symbol, "candles": {}, "value_zone": {}, "btc_regime": {}}
        for tf, candles in series.items():
            zone = _value_zone(candles)[-CHART_CANDLES[tf]:]
            chart["candles"][tf] = [[c.time, c.open, c.high, c.low, c.close] for c in candles[-CHART_CANDLES[tf]:]]
            chart["value_zone"][tf] = zone
        first = chart["candles"]["1d"][0][0][:10] if chart["candles"]["1d"] else ""
        chart["btc_regime"] = {d: r for d, r in macro.btc_regime.items() if d >= first}
        (folder / f"{symbol}.json").write_text(json.dumps(chart))


def page(state: dict) -> str:
    """The results page Ivan opens from his phone."""
    e = html.escape
    rows = []
    for name, c in state["configurations"].items():
        closed = [t for t in c["trades"] if not t["in_progress"]]
        b = c.get("backtest")
        expected = (f"{b['return_range'][0]:+.1%} a {b['return_range'][1]:+.1%}; caída peor {b['worst_drawdown']:.1%}; "
                    f"{b['trades_range'][0]}–{b['trades_range'][1]} operaciones" if b else "sin datos")
        flag = " ⚠️ diverge" if b and b["diverges"] else ""
        rows.append(f"<tr><td>{e(name)}</td><td>{c['equity_eur']:.2f} €</td><td>{c['return']:+.1%}</td>"
                    f"<td>{c['max_drawdown']:.1%}</td><td>{len(c['trades'])}</td>"
                    f"<td>{len(c['trades']) - len(closed)}</td><td>{e(expected)}{flag}</td></tr>")
    trades = []
    for name, c in state["configurations"].items():
        for t in sorted(c["trades"], key=lambda t: t["entry_time"] or t["entry_day"], reverse=True)[:20]:
            opinions = "; ".join(f"{o['specialist']}: {o['verdict']}" for o in t["opinions"]) or "sin especialistas"
            result = f"{t['pnl_eur']:+.2f} €" + (" (abierta)" if t["in_progress"] else "")
            trades.append(f"<tr><td>{e(name)}</td><td>{e(t['entry_time'] or t['entry_day'])}</td><td>{e(t['symbol'])}</td>"
                          f"<td>{e(t['side'])}</td><td>{t['notional_eur']:.2f} €</td><td>{e(str(t['size_reason']))}</td>"
                          f"<td>{e(opinions)}</td><td>{e(str(t['exit_reason'] or ''))}</td><td>{result}</td></tr>")
    stale = ", ".join(state["stale_notified"]) or "ninguno"
    return f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Bot de trading · simulación</title>
<style>body{{font-family:system-ui,sans-serif;margin:16px;color:#222}}table{{border-collapse:collapse;width:100%;font-size:13px}}
td,th{{border-bottom:1px solid #ddd;padding:4px 6px;text-align:left}}.mode{{background:#fde68a;padding:4px 8px;border-radius:6px}}</style>
</head><body><h1>Bot de trading <span class="mode">{e(state['mode']).upper()}</span></h1>
<p>Última ejecución: {e(state['last_run_utc'])} · Desde {e(state['start_day'])} · Capital simulado {state['capital_eur']} €</p>
<p>Mercados sin datos: {e(stale)}</p>
<h2>Configuraciones</h2><table><tr><th>Config.</th><th>Capital</th><th>Rentab.</th><th>Caída máx.</th><th>Operaciones</th><th>Abiertas</th><th>Backtest en periodos iguales</th></tr>
{''.join(rows)}</table>
<h2>Últimas operaciones</h2><table><tr><th>Config.</th><th>Entrada</th><th>Mercado</th><th>Lado</th><th>Tamaño</th>
<th>Tamaño fijado por</th><th>Especialistas</th><th>Salida</th><th>Resultado</th></tr>{''.join(trades)}</table>
</body></html>
"""


def compare_with_backtest(days: int, live_drawdown: float, live_trades: int, backtest_equity: list[float],
                          backtest_entries_per_day: list[int]) -> dict:
    """What the backtest gave over every period of `days` days, and whether the live result falls outside it.

    The live drawdown diverges when it is deeper than the worst one the backtest had over a period of that length.
    The number of trades is shown with the backtest's range for information: few trades are normal early on.
    """
    days = max(1, min(days, len(backtest_equity) - 1))
    drawdowns, returns, trades = [], [], []
    for i in range(len(backtest_equity) - days):
        window = backtest_equity[i:i + days + 1]
        drawdowns.append(max_drawdown(window))
        returns.append(window[-1] / window[0] - 1)
        trades.append(sum(backtest_entries_per_day[i + 1:i + days + 1]))
    returns.sort()
    worst = max(drawdowns)
    return {
        "days": days, "worst_drawdown": worst,
        "return_range": [returns[int(0.05 * (len(returns) - 1))], returns[int(0.95 * (len(returns) - 1))]],
        "trades_range": [min(trades), max(trades)],
        "diverges": ["drawdown"] if live_drawdown > worst else [],
    }


def prepare_expectations(config: dict, root: Path, out: Path) -> None:
    """Run each configuration over the whole history once, to know what periods like the live one looked like."""
    from investment_bot.report import load_intraday, load_macro, load_markets

    markets = load_markets(root, funding_from_reconstruction={"PF_PAXGUSD"})
    loaded = load_intraday(root, markets)
    by_hours = {1: loaded["pullback on 1-hour candles"], 4: loaded["pullback"]}
    macro = load_macro(root, markets)
    expectations = {}
    for c in config["configurations"]:
        params = TrendParams(horizons=tuple(c["horizons"]), stop_atr=c["stop_atr"], trail_atr=c["trail_atr"])
        result = simulate(markets, params, RiskRules(), KrakenCosts(), config["capital_eur"],
                          review=review_with(**c["specialists"], macro=macro), intraday=by_hours[c.get("trigger_hours", 1)])
        days = [d for d, _ in result.equity]
        entries = defaultdict(int)
        for t in result.trades:
            entries[t.entry_day] += 1
        expectations[c["name"]] = {"equity": [e for _, e in result.equity], "entries_per_day": [entries[d] for d in days]}
    Path(out).write_text(json.dumps(expectations))


def main() -> None:
    """Run forever: once an hour, a few minutes after the hourly candle closes."""
    import os
    import sys
    import time
    import urllib.parse
    import urllib.request

    from investment_bot.live_data import fetch_all
    from investment_bot.market_history import _get_json_over_http

    config = json.loads(Path(os.environ.get("BOT_CONFIG", "config/simulation.json")).read_text())
    if config.get("mode") != "simulation":
        sys.exit("Only simulation mode exists so far (story 3); real trading comes with story 6.")
    state_dir = Path(os.environ.get("BOT_STATE_DIR", "state"))
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    ping_url = os.environ.get("HEARTBEAT_URL")

    def send(text: str) -> None:
        print(text, flush=True)
        if token and chat:
            data = urllib.parse.urlencode({"chat_id": chat, "text": text}).encode()
            urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", data=data, timeout=30)

    def ping() -> None:
        if ping_url:
            urllib.request.urlopen(ping_url, timeout=30)

    if not (state_dir / "expectations.json").exists():
        prepare_expectations(config, Path("."), state_dir / "expectations.json")
    start_s = int(datetime.strptime(config["start_day"], "%Y-%m-%d").replace(tzinfo=UTC).timestamp())
    while True:
        now = int(time.time())
        try:
            run_once(config, lambda: fetch_all(config["markets"], _get_json_over_http, now, start_s), now, state_dir,
                     send, ping)
        except Exception as error:  # report and keep going; the heartbeat stops if this repeats
            send(f"Error en la ejecución del bot: {error!r}")
        time.sleep(3600 - time.time() % 3600 + 120)  # two minutes after the next hourly close


if __name__ == "__main__":
    main()
