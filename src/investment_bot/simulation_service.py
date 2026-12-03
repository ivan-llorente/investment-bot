"""The service that runs the strategy on live data (story 3), and later with real money (story 6).

Every hour it fetches Kraken's live data, replays the strategy from the start day with frozen parameters (the
earlier history only warms the indicators up), and records every trade with its reasons. Replaying from the
start each time makes the service survive restarts and keeps it identical to the backtest: a recorded trade
that comes out differently is reported, because it means the data behind it changed. In simulation mode no
order ever reaches Kraken, and the service holds no key that could send one.
"""

import json
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Callable

from investment_bot.agents import Ask, AgentConfig, AgentReviewer, folder_name
from investment_bot.alerts import MADRID, daily_summary, trade_events
from investment_bot.live_data import LiveMarket, stale_markets
from investment_bot.simulation import KrakenCosts, MarketHistory, Trade, simulate
from investment_bot.live_macro import fetch_macro, macro_from_texts, stale_macro
from investment_bot.specialists import MacroData, btc_market_regime, review_with
from investment_bot.strategy import RiskRules, TrendParams
from investment_bot.triggers import pullback, resample
from investment_bot.validation import LIVE_LOSS_LIMIT, max_drawdown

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


def iso_now(now: int) -> str:
    return datetime.fromtimestamp(now, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _read_stops(state_dir: Path) -> dict:
    path = Path(state_dir) / "stops.json"
    return json.loads(path.read_text()) if path.exists() else {}


def _write_stops(state_dir: Path, stops: dict) -> None:
    (Path(state_dir) / "stops.json").write_text(json.dumps(stops, indent=1) + "\n")


def stop_configuration(state_dir: Path, name: str, policy: str, reason: str, now: int) -> dict:
    """Stop a configuration from the next day's open: "close" closes its positions, "freeze" keeps them."""
    if policy not in ("close", "freeze"):
        raise ValueError("policy is close or freeze")
    stops = _read_stops(state_dir)
    stops[name] = {"from_day": (datetime.fromtimestamp(now, UTC).date() + timedelta(days=1)).isoformat(),
                   "policy": policy, "at_utc": iso_now(now), "reason": reason}
    _write_stops(state_dir, stops)
    return stops[name]


def resume_configuration(state_dir: Path, name: str) -> None:
    stops = _read_stops(state_dir)
    stops.pop(name, None)
    _write_stops(state_dir, stops)


def load_instruments(path: Path = Path("data/kraken_raw/instruments.json")) -> dict:
    """Kraken's contract specifications by symbol, as downloaded with the market history."""
    if not Path(path).exists():
        return {}
    return {i["symbol"]: i for i in json.loads(Path(path).read_text()).get("instruments", [])}


def below_minimum(quantity: float, spec: dict | None) -> bool | None:
    """True when Kraken would not accept the size: less than one step of the contract's size precision."""
    if not spec or "contractValueTradePrecision" not in spec:
        return None
    return quantity < 10 ** -spec["contractValueTradePrecision"]


def run_once(config: dict, fetch: Callable[[], dict[str, LiveMarket]], now: int, state_dir: Path, send: Send,
             ping: Callable[[], None] | None = None, instruments: dict | None = None, ask: Ask | None = None,
             get_macro_text: Callable[[str], str | None] | None = None) -> dict:
    state_dir = Path(state_dir)
    state_dir.mkdir(parents=True, exist_ok=True)
    path = state_dir / "state.json"
    previous = json.loads(path.read_text()) if path.exists() else {}

    live = fetch()
    histories: dict[str, MarketHistory] = {s: m.history for s, m in live.items()}
    intraday = {hours: _intraday(live, hours) for hours in {c.get("trigger_hours", 1) for c in config["configurations"]}}
    btc = histories.get("PF_XBTUSD")
    # VIX/VIX3M (Cboe) and S&P 500 (FRED), as in the backtest; without a downloader, only the BTC regime is known.
    macro_texts = fetch_macro(state_dir / "macro", get_macro_text, now) if get_macro_text else {}
    macro = macro_from_texts(macro_texts, btc.bars if btc else [])

    stops = _read_stops(state_dir)
    configurations, agent_events = {}, []
    for c in config["configurations"]:
        params = TrendParams(horizons=tuple(c["horizons"]), stop_atr=c["stop_atr"], trail_atr=c["trail_atr"])
        review = review_with(**c["specialists"], macro=macro)
        agent = None
        if c.get("agent"):  # story 9: the agent reviews what the rules prepare, as one more opinion
            agent = AgentReviewer(c["name"], AgentConfig.from_dict(c["agent"]), state_dir / "agents" / folder_name(c["name"]),
                                  ask, now, config["start_day"], tuple(c["horizons"]), macro, review)
            review = agent
        result = simulate(histories, params, RiskRules(), KrakenCosts(), config["capital_eur"],
                          review=review,
                          intraday=intraday[c.get("trigger_hours", 1)], trade_from=config["start_day"],
                          halt_from=stops.get(c["name"], {}).get("from_day", ""),
                          halt_policy=stops.get(c["name"], {}).get("policy", "close"))
        equity = [(d, e) for d, e in result.equity if d >= config["start_day"]]
        values = [e for _, e in equity] or [config["capital_eur"]]
        configurations[c["name"]] = {
            "equity_eur": values[-1], "return": values[-1] / config["capital_eur"] - 1,
            "max_drawdown": max_drawdown([config["capital_eur"]] + values),
            "trades": [{**_trade(t), "below_kraken_minimum": below_minimum(t.quantity, (instruments or {}).get(t.symbol))}
                       for t in result.trades if t.entry_day >= config["start_day"]],
            "vetoes": [{"day": v.day, "symbol": v.symbol, "side": "long" if v.side > 0 else "short",
                        "opinions": _opinions(v.opinions)} for v in result.vetoes],
            "equity_curve": [[d, e] for d, e in equity],
            "horizons": c["horizons"], "trigger_hours": c.get("trigger_hours", 1), "specialists": c["specialists"],
            "counterfactual": c.get("counterfactual"),
            "stopped": stops.get(c["name"]),
        }
        if agent:
            agent.save()
            agent_events += agent.events
            configurations[c["name"]]["agent"] = agent.summary()

    if agent_events:  # one message per run, short enough for a lock screen
        more = len(agent_events) - 5
        send("\n".join(agent_events[:5] + ([f"… y {more} más."] if more > 0 else [])))
    for name, c in configurations.items():
        twin = configurations.get(c.get("counterfactual") or "")
        if c.get("agent") and twin:
            c["agent_comparison"] = agent_comparison(c, twin)

    # Story 5: a configuration that reaches the loss limit stops itself, closes its positions at the next
    # day's open and opens nothing more until Ivan resumes it.
    limit = config.get("loss_limit", LIVE_LOSS_LIMIT)
    for name, c in configurations.items():
        if name not in stops and c["max_drawdown"] >= limit:
            tomorrow = (datetime.fromtimestamp(now, UTC).date() + timedelta(days=1)).isoformat()
            stops[name] = {"from_day": tomorrow, "policy": "close", "at_utc": iso_now(now),
                           "reason": f"loss limit: drawdown {c['max_drawdown']:.1%} (limit {limit:.0%})"}
            _write_stops(state_dir, stops)
            c["stopped"] = stops[name]
            send(f"Parada automática de {name}: caída de {c['max_drawdown']:.1%} (límite {limit:.0%}). "
                 "Cierra sus posiciones en la apertura de mañana y no abre nada más hasta que la reactives.")

    # Story 4: the new entries, exits and stops of the configurations told during the day, in one message.
    alerts = config.get("alerts", {"during_the_day": [c["name"] for c in config["configurations"][:1]],
                                   "daily_summary_hour": 8})
    told = trade_events(previous, {"configurations": configurations}, alerts) if previous else None
    if told:
        send(told)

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
    today = datetime.fromtimestamp(now, UTC).date().isoformat()
    macro_stale = stale_macro(macro, today) if get_macro_text else []
    for series in [m for m in macro_stale if m not in previous.get("macro", {}).get("stale", [])]:
        send(f"Datos del {series} parados o sin descargar: los especialistas y el agente lo ven como desconocido "
             "o con su último valor.")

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
        "macro": {"vix_last_day": max(macro.vix_ratio, default=None),
                  "sp500_last_day": max(macro.btc_equity_correlation, default=None), "stale": macro_stale},
        "configurations": configurations, "quotes": quotes,
        "prices": {sym: m.hourly[-1].close for sym, m in live.items() if m.hourly},
    }
    summary = daily_summary(state, now, alerts, previous.get("summary_sent"))
    if summary:
        send(summary)
        state["summary_sent"] = datetime.fromtimestamp(now, MADRID).date().isoformat()
    else:
        state["summary_sent"] = previous.get("summary_sent")
    _write_market_charts(state_dir / "market", live, macro)
    path.write_text(json.dumps(state, indent=1, default=str) + "\n")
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


def agent_comparison(with_agent: dict, without: dict) -> dict:
    """Story 9, decision by decision: each trade of the configuration without the agent, and what the agent made of it.

    A trade the agent vetoed or could not answer made nothing with the agent. The difference is net of the
    trading costs already; the AI's own cost is taken off the total.
    """
    taken = {(t["symbol"], t["entry_time"] or t["entry_day"]): t for t in with_agent["trades"]}
    vetoes = sorted(with_agent.get("vetoes", []), key=lambda v: v["day"])
    rows = []
    for t in without["trades"]:
        mine = taken.get((t["symbol"], t["entry_time"] or t["entry_day"]))
        if mine:
            said = next((o for o in mine["opinions"] if o["specialist"] == "agent"), None)
        else:
            veto = [v for v in vetoes if v["symbol"] == t["symbol"] and v["side"] == t["side"] and v["day"] < t["entry_day"]]
            said = next((o for o in veto[-1]["opinions"] if o["specialist"] == "agent"), None) if veto else None
        values = (said or {}).get("values", {})
        pnl_with = mine["pnl_eur"] if mine else 0.0
        rows.append({"symbol": t["symbol"], "side": t["side"], "entry_day": t["entry_day"], "entry_time": t["entry_time"],
                     "in_progress": t["in_progress"], "verdict": (said or {}).get("verdict", "unknown"),
                     "multiplier": (said or {}).get("multiplier"), "confidence": values.get("confidence"),
                     "reasons": values.get("reasons") or values.get("error") or values.get("anomaly"),
                     "pnl_without_eur": t["pnl_eur"], "pnl_with_eur": pnl_with, "difference_eur": pnl_with - t["pnl_eur"]})
    difference = sum(r["difference_eur"] for r in rows)
    cost = with_agent.get("agent", {}).get("cost_total_eur", 0.0)
    return {"against": with_agent.get("counterfactual"), "decisions": rows, "difference_eur": difference, "ai_cost_eur": cost,
            "net_eur": difference - cost}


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
    from investment_bot.control import poll_telegram

    def get_updates(offset):
        query = urllib.parse.urlencode({"timeout": 0, **({"offset": offset} if offset is not None else {})})
        with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/getUpdates?{query}", timeout=30) as r:
            return json.loads(r.read()).get("result", [])

    names = [c["name"] for c in config["configurations"]]
    instruments = load_instruments()
    from investment_bot.macro_history import _get_text_over_http
    from investment_bot.agents import anthropic_ask  # story 9: without a key, "A with agent" opens nothing and says so
    ask = anthropic_ask(os.environ["ANTHROPIC_API_KEY"]) if os.environ.get("ANTHROPIC_API_KEY") else None
    start_s = int(datetime.strptime(config["start_day"], "%Y-%m-%d").replace(tzinfo=UTC).timestamp())
    next_run = 0.0
    while True:
        if time.time() >= next_run:
            now = int(time.time())
            try:
                run_once(config, lambda: fetch_all(config["markets"], _get_json_over_http, now, start_s), now,
                         state_dir, send, ping, instruments, ask, _get_text_over_http)
            except Exception as error:  # report and keep going; the heartbeat stops if this repeats
                send(f"Error en la ejecución del bot: {error!r}")
            next_run = time.time() - time.time() % 3600 + 3600 + 120  # two minutes after the next hourly close
        if token and chat:  # story 5: Ivan's /parar and /reactivar, read every 30 seconds
            try:
                poll_telegram(get_updates, send, chat, names, state_dir, int(time.time()))
            except Exception as error:
                print(f"Telegram: {error!r}", flush=True)
        time.sleep(30)


if __name__ == "__main__":
    main()
