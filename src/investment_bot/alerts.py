"""Story 4: what the bot tells Ivan on his phone, in Spanish.

During the day: the entries, exits and stops of the configurations he chose, once each and grouped in one message
per run. Every morning: a summary of every configuration, sent even when nothing happened, so that a quiet market
never looks like a stopped bot.
"""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

MADRID = ZoneInfo("Europe/Madrid")
MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
QUADRANTS = {"new longs": "nuevos largos", "short squeeze": "cierre de cortos", "new shorts": "nuevos cortos",
             "long liquidation": "cierre de largos", "unknown": "sin datos"}
REGIMES = {"bull": "alcista", "bear": "bajista"}
SIZE = {"risk per trade": "riesgo por operación", "leverage cap": "tope de apalancamiento",
        "volatility target": "volatilidad objetivo", "BTC exposure limit": "límite de exposición a BTC"}
EXITS = {"signal": "fin de tendencia", "time": "tiempo", "liquidation": "liquidación"}


def _num(x: float, decimals: int = 2) -> str:
    """Spanish style: comma for decimals, dots between thousands from 10.000 on (as the web app writes them)."""
    whole, _, dec = f"{abs(x):.{decimals}f}".partition(".")
    if len(whole) > 4:
        whole = f"{int(whole):,}".replace(",", ".")
    return ("−" if x < 0 else "") + whole + ("," + dec if dec else "")


def _signed(x: float, unit: str = " €", decimals: int = 2) -> str:
    return ("+" if x >= 0 else "−") + _num(abs(x), decimals) + unit


def _market(symbol: str) -> str:
    return symbol.removeprefix("PF_").removesuffix("USD").replace("XBT", "BTC")


def _price(x: float) -> str:
    return _num(x, 2 if x >= 100 else 3 if x >= 1 else 5)


def _short_name(name: str) -> str:
    return name.split(":")[0].strip()


def _opinion(o: dict) -> str:
    v = o.get("values", {})
    if o["specialist"] == "open_interest":
        cut = ", tamaño a la mitad" if o["verdict"] == "reduce" else ""
        return f"open interest: {QUADRANTS.get(v.get('quadrant'), v.get('quadrant'))}{cut}"
    if o["specialist"] == "agent":
        if o["verdict"] == "no answer":
            return "agente sin respuesta"
        if o["verdict"] == "anomaly":
            return f"agente: dato imposible ({v.get('anomaly', '')})"
        reasons = (v.get("reasons") or "")[:120]
        what = "veto" if o["verdict"] == "veto" else f"al {o['multiplier'] * 100:.0f}%"
        return f"agente: {what}, {reasons}" if reasons else f"agente: {what}"
    if o["specialist"] == "market_regime":
        return f"régimen de BTC {REGIMES.get(v.get('btc_regime'), 'desconocido')}"
    return f"{o['specialist']}: {o['verdict']}"


def _key(t: dict) -> tuple:
    return t["symbol"], t["entry_time"] or t["entry_day"]


def trade_events(previous: dict, current: dict, alerts: dict) -> str | None:
    """The entries, exits and stops that are new since the previous run, for the configurations told during the day."""
    lines = []
    for name in alerts.get("during_the_day", []):
        before = {_key(t): t for t in previous.get("configurations", {}).get(name, {}).get("trades", [])}
        for t in current.get("configurations", {}).get(name, {}).get("trades", []):
            old = before.get(_key(t))
            who = _short_name(name)
            if old is None:
                side = "LARGO" if t["side"] == "long" else "CORTO"
                reasons = "; ".join([f"tamaño: {SIZE.get(t['size_reason'], t['size_reason'])}"] +
                                    [_opinion(o) for o in t["opinions"]])
                lines.append(f"{who} · entrada {side} {_market(t['symbol'])} a {_price(t['entry_price'])} · "
                             f"{_num(t['notional_eur'], 0)} € · stop {_price(t['stop'])} · {reasons}")
                old = {"in_progress": True}
            if old.get("in_progress") and not t["in_progress"]:
                share = t["pnl_eur"] / t["notional_eur"] if t["notional_eur"] else 0.0
                result = f"{_signed(t['pnl_eur'])} ({_signed(share * 100, '%', 1)})"
                if t["exit_reason"] == "stop":
                    lines.append(f"{who} · STOP {_market(t['symbol'])}: {result}")
                else:
                    lines.append(f"{who} · salida {_market(t['symbol'])} ({EXITS.get(t['exit_reason'], t['exit_reason'])}): {result}")
    return "\n".join(lines) or None


def daily_summary(state: dict, now: int, alerts: dict, last_sent: str | None) -> str | None:
    """The morning summary, once a day from the chosen hour in Madrid; None when it is not due."""
    local = datetime.fromtimestamp(now, UTC).astimezone(MADRID)
    today = local.date().isoformat()
    if local.hour < alerts.get("daily_summary_hour", 8) or last_sent == today:
        return None
    yesterday = (local.date() - timedelta(days=1)).isoformat()
    lines = [f"Resumen del {local.day} {MONTHS[local.month - 1]}"]
    traded, vetoes, cuts, comparisons = False, [], [], []
    for name, c in state["configurations"].items():
        curve = c.get("equity_curve", [])
        moved = curve[-1][1] - curve[-2][1] if len(curve) > 1 else 0.0
        opened = sum(1 for t in c["trades"] if t["in_progress"])
        lines.append(f"{_short_name(name)}: {_num(c['equity_eur'])} € ({_signed(c['return'] * 100, '%', 1)} desde el inicio), "
                     f"ayer {_signed(moved)}, caída máx. {_num(c['max_drawdown'] * 100, 1)}%, {opened} abiertas")
        traded = traded or any(t["entry_day"] == yesterday or t.get("exit_day") == yesterday for t in c["trades"])
        for v in c.get("vetoes", []):
            if v["day"] == yesterday:
                reason = ", ".join(_opinion(o) for o in v["opinions"] if o["multiplier"] == 0)
                vetoes.append(f"{_short_name(name)} no abrió {'largo' if v['side'] == 'long' else 'corto'} en "
                              f"{_market(v['symbol'])} ({reason})")
        for t in c["trades"]:
            agent = next((o for o in t["opinions"] if o["specialist"] == "agent" and o["verdict"] == "reduce"), None)
            if agent and t["entry_day"] == yesterday:
                cuts.append(f"{_market(t['symbol'])} al {agent['multiplier'] * 100:.0f}% "
                            f"({(agent['values'].get('reasons') or '')[:120]})")
        cmp = c.get("agent_comparison")
        if cmp:  # story 9: is the agent adding value, net of what it costs?
            comparisons.append(f"{_short_name(name)} frente a {_short_name(cmp['against'] or '')}: "
                               f"{_signed(cmp['difference_eur'])} en {len(cmp['decisions'])} decisiones, "
                               f"coste de la IA {_num(cmp['ai_cost_eur'])} €, neto {_signed(cmp['net_eur'])}")
    lines += comparisons
    if not traded:
        lines.append("Sin operaciones ayer.")
    if vetoes:
        lines.append("Vetos ayer: " + "; ".join(vetoes) + ".")
    if cuts:
        lines.append("Recortes del agente ayer: " + "; ".join(cuts) + ".")
    return "\n".join(lines)
