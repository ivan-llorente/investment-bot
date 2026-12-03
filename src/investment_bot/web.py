"""The web app's API (story 8): what the bot is doing and why, read from the service's state.

It holds no exchange key. Every route reads, except stopping and resuming a configuration (story 5), which only
happens after Ivan's passkey confirms that exact action. It is reachable only through Tailscale, from his devices.
"""

import asyncio
import json
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from investment_bot.control import resolve_configuration
from investment_bot.control import resume as control_resume
from investment_bot.control import stop as control_stop
from investment_bot.passkeys import PasskeyError, Passkeys
from investment_bot.validation import LIVE_LOSS_LIMIT


def state_version(state_dir: Path) -> str:
    stat = (Path(state_dir) / "state.json").stat()
    return f"{stat.st_mtime_ns}-{stat.st_size}"


def create_app(state_dir: Path, static_dir: Path | None = None, rp_id: str | None = None,
               origin: str | None = None) -> FastAPI:
    state_dir = Path(state_dir)
    app = FastAPI(title="Trading bot", docs_url=None, redoc_url=None, openapi_url=None)
    keys = Passkeys(state_dir, rp_id or "localhost", origin or "https://localhost")

    def state() -> dict:
        path = state_dir / "state.json"
        if not path.exists():
            raise HTTPException(503, "The service has not run yet.")
        return json.loads(path.read_text())

    def pick(s: dict, name: str | None) -> tuple[str, dict]:
        names = list(s["configurations"])
        name = name or names[0]
        if name not in s["configurations"]:
            raise HTTPException(404, f"No configuration named {name}.")
        return name, s["configurations"][name]

    @app.get("/api/summary")
    def summary(configuration: str | None = None) -> dict:
        s = state()
        name, c = pick(s, configuration)
        curve = c.get("equity_curve", [])
        today = curve[-1][1] - curve[-2][1] if len(curve) > 1 else 0.0
        trades = c["trades"]
        closed = sorted((t for t in trades if not t["in_progress"]), key=lambda t: t["exit_day"] or "", reverse=True)
        return {
            "mode": s["mode"], "last_run_utc": s["last_run_utc"], "start_day": s["start_day"],
            "configurations": list(s["configurations"]), "configuration": name,
            "capital_eur": s["capital_eur"], "balance_eur": c["equity_eur"],
            "gain_eur": c["equity_eur"] - s["capital_eur"], "gain_pct": c["return"], "today_eur": today,
            "max_drawdown": c["max_drawdown"], "loss_limit": LIVE_LOSS_LIMIT, "backtest": c.get("backtest"),
            "in_progress": [t for t in trades if t["in_progress"]], "recent_closed": closed[:5],
            "stale_markets": s.get("stale_notified", []), "prices": s.get("prices", {}),
            "stopped": c.get("stopped"),
        }

    @app.get("/api/decisions")
    def decisions(configuration: str | None = None, market: str | None = None, vetoes: bool = True) -> list[dict]:
        s = state()
        name, c = pick(s, configuration)
        twin = s["configurations"].get(c.get("counterfactual") or "", {})
        twin_entries = {(t["symbol"], t["entry_time"] or t["entry_day"]): t for t in twin.get("trades", [])}
        out = []
        for t in c["trades"]:
            when = t["entry_time"] or f"{t['entry_day']}T00:00:00Z"
            other = twin_entries.get((t["symbol"], t["entry_time"] or t["entry_day"]))
            out.append({**t, "kind": "entry", "time": when, "configuration": name, "horizons": c.get("horizons"),
                        "trigger_hours": c.get("trigger_hours"),
                        "counterfactual": None if not c.get("counterfactual") else
                        {"name": c["counterfactual"], "without_agent": bool(c.get("agent")),
                         **({"took_it": True, "notional_eur": other["notional_eur"], "pnl_eur": other["pnl_eur"]}
                            if other else {"took_it": False})}})
            if not t["in_progress"]:
                out.append({**t, "kind": "stop" if t["exit_reason"] == "stop" else "exit",
                            "time": f"{t['exit_day']}T00:00:00Z", "configuration": name})
        if vetoes:
            for v in c.get("vetoes", []):
                out.append({**v, "kind": "veto", "time": f"{v['day']}T00:00:00Z", "configuration": name})
        if market:
            out = [d for d in out if d["symbol"] == market]
        return sorted(out, key=lambda d: d["time"], reverse=True)

    @app.get("/api/market/{symbol}")
    def market_chart(symbol: str, timeframe: str = "4h", configuration: str | None = None) -> dict:
        s = state()
        name, c = pick(s, configuration)
        path = state_dir / "market" / f"{symbol}.json"
        if not path.exists() or "/" in symbol or ".." in symbol:
            raise HTTPException(404, f"No chart for {symbol}.")
        chart = json.loads(path.read_text())
        if timeframe not in chart["candles"]:
            raise HTTPException(404, f"No {timeframe} candles.")
        return {"symbol": symbol, "timeframe": timeframe, "configuration": name,
                "candles": chart["candles"][timeframe], "value_zone": chart["value_zone"][timeframe],
                "btc_regime": chart["btc_regime"], "trades": [t for t in c["trades"] if t["symbol"] == symbol]}

    @app.get("/api/results")
    def results(configuration: str | None = None, start: str = "0000", end: str = "9999") -> dict:
        """A period's result net of every cost: the equity from the day before `start` to `end`, and the trades closed."""
        s = state()
        name, c = pick(s, configuration)
        curve = [(d, e) for d, e in c.get("equity_curve", [])]
        before = [e for d, e in curve if d < start]
        inside = [e for d, e in curve if start <= d <= end]
        first = before[-1] if before else s["capital_eur"]
        last = inside[-1] if inside else first
        closed = [t for t in c["trades"] if not t["in_progress"] and start <= (t["exit_day"] or "") <= end]
        from investment_bot.validation import max_drawdown
        return {
            "mode": s["mode"], "configuration": name, "start": start, "end": end,
            "result_eur": last - first, "result_pct": last / first - 1 if first else 0.0,
            "max_drawdown": max_drawdown([first] + inside) if inside else 0.0,
            "trades": len(closed), "won_share": sum(t["pnl_eur"] > 0 for t in closed) / len(closed) if closed else 0.0,
            "fees_eur": sum(t["fees_eur"] for t in closed), "slippage_eur": sum(t["slippage_eur"] for t in closed),
            "funding_eur": sum(t["funding_eur"] for t in closed),
            # Story 9: every decision since the start, with and without the agent, net of the AI's cost.
            "agent": {**c["agent_comparison"], **c.get("agent", {})} if c.get("agent_comparison") else None,
        }

    @app.get("/api/trades.csv")
    def trades_csv(configuration: str | None = None, year: str | None = None) -> Response:
        """Every closed trade, one row each, for the tax adviser (semicolons and decimal commas, as Spanish
        spreadsheets expect). Kraken's own statements remain the official source."""
        s = state()
        name, c = pick(s, configuration)
        mode = "simulación" if s["mode"] == "simulation" else "real"
        rows = ["modo;configuración;mercado;lado;entrada;salida;precio entrada;precio salida;cantidad;"
                "nominal (€);comisiones (€);deslizamiento (€);funding (€);resultado neto (€);motivo de salida"]
        n = lambda x: f"{x:.6f}".rstrip("0").rstrip(".").replace(".", ",")  # noqa: E731
        for t in c["trades"]:
            if t["in_progress"] or (year and not (t["exit_day"] or "").startswith(year)):
                continue
            rows.append(";".join([mode, name, t["symbol"], "largo" if t["side"] == "long" else "corto",
                                  t["entry_time"] or t["entry_day"], t["exit_day"], n(t["entry_price"]),
                                  n(t["exit_price"]), n(t["quantity"]), n(t["notional_eur"]), n(t["fees_eur"]),
                                  n(t["slippage_eur"]), n(t["funding_eur"]), n(t["pnl_eur"]), t["exit_reason"]]))
        filename = f"operaciones-{name.split(':')[0].strip()}-{year or 'todas'}.csv"
        return Response("\n".join(rows) + "\n", media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{filename}"'})

    @app.get("/api/tax/{year}.xlsx")
    def tax_workbook(year: str, configuration: str | None = None) -> Response:
        """Story 7: a workbook to prepare the income tax return (IRPF) for a year's closed trades.

        Gains and losses on derivatives such as perpetual futures go to the savings base, in Renta Web's section for
        "other assets" (box 1626). Each trade gets its acquisition and transmission values, fees included: for a
        long, it is acquired at the entry and transmitted at the exit; for a short, the other way round. Funding is
        kept in its own column for the tax adviser to decide. Kraken's own statements remain the official record.
        """
        import io

        import openpyxl
        from openpyxl.styles import Font

        if not (len(year) == 4 and year.isdigit()):
            raise HTTPException(404, "Año no válido.")
        s = state()
        name, c = pick(s, configuration)
        book = openpyxl.Workbook()
        detail = book.active
        detail.title = "Operaciones"
        detail.append(["Mercado", "Lado", "Fecha de adquisición", "Fecha de transmisión", "Valor de adquisición (€)",
                       "Valor de transmisión (€)", "Funding (€)", "Ganancia o pérdida (€)", "Comisiones (€)",
                       "Deslizamiento estimado (€)", "Motivo de salida"])
        gains = losses = 0.0
        count = 0
        for t in c["trades"]:
            if t["in_progress"] or not (t["exit_day"] or "").startswith(year):
                continue
            entry_value = t["quantity"] * t["entry_price"]
            exit_value = t["quantity"] * t["exit_price"]
            costs = t["fees_eur"] + t["slippage_eur"]
            if t["side"] == "long":  # bought at the entry, sold at the exit
                acquired, transmitted = entry_value + costs / 2, exit_value - costs / 2
                bought_on, sold_on = t["entry_day"], t["exit_day"]
            else:  # sold at the entry, bought back at the exit
                acquired, transmitted = exit_value + costs / 2, entry_value - costs / 2
                bought_on, sold_on = t["exit_day"], t["entry_day"]
            funding = -t["funding_eur"]  # paid funding lowers the result
            result = transmitted - acquired + funding
            gains += max(result, 0.0)
            losses += min(result, 0.0)
            count += 1
            detail.append([t["symbol"], "largo" if t["side"] == "long" else "corto", bought_on, sold_on,
                           round(acquired, 2), round(transmitted, 2), round(funding, 2), round(result, 2),
                           round(t["fees_eur"], 2), round(t["slippage_eur"], 2), t["exit_reason"]])
        summary = book.create_sheet("Resumen", 0)
        for row in [["Ejercicio", year], ["Modo", "simulación" if s["mode"] == "simulation" else "real"],
                    ["Configuración", name], ["Operaciones cerradas", count], ["Ganancias (€)", round(gains, 2)],
                    ["Pérdidas (€)", round(losses, 2)], ["Resultado neto (€)", round(gains + losses, 2)], [],
                    ["Dónde va", "Renta Web, ganancias y pérdidas patrimoniales del ahorro, otros elementos patrimoniales "
                                 "(casilla 1626): derivados como los futuros perpetuos."]]:
            summary.append(row)
        notes = book.create_sheet("Notas")
        for line in [
            "Hoja de apoyo para preparar la declaración; no sustituye a un asesor fiscal ni a los extractos de Kraken.",
            "Cada operación: valor de transmisión menos valor de adquisición, con las comisiones repartidas entre la "
            "entrada y la salida, más el funding.",
            "En un corto, la venta es la entrada y la recompra la salida.",
            "Con dinero real, los importes en dólares se pasan a euros al cambio del día de cada operación.",
            "El funding va en su propia columna para que el asesor decida cómo tratarlo.",
        ]:
            notes.append([line])
        for sheet in (summary, detail):
            for cell in sheet[1]:
                cell.font = Font(bold=True)
        out = io.BytesIO()
        book.save(out)
        filename = f"declaracion-{year}-{name.split(':')[0].strip()}.xlsx"
        return Response(out.getvalue(), headers={"Content-Disposition": f'attachment; filename="{filename}"'},
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    # Story 5: the only routes that change anything, and only after Ivan's passkey confirms the exact action.
    @app.get("/api/passkey")
    def passkey_status() -> dict:
        return {"registered": keys.registered()}

    @app.post("/api/passkey/register/options")
    def register_options(body: dict = Body(...)) -> dict:
        try:
            return keys.registration_options(str(body.get("code", "")))
        except PasskeyError as error:
            raise HTTPException(403, str(error)) from error

    @app.post("/api/passkey/register/verify")
    def register_verify(body: dict = Body(...)) -> dict:
        try:
            keys.verify_registration(body.get("request_id", ""), str(body.get("code", "")), body.get("credential", {}))
        except PasskeyError as error:
            raise HTTPException(400, str(error)) from error
        return {"message": "Passkey registrada."}

    @app.post("/api/control/options")
    def control_options(body: dict = Body(...)) -> dict:
        action, policy = body.get("action"), body.get("policy", "close")
        names = list(state()["configurations"])
        targets = names if body.get("configuration") == "todo" else [resolve_configuration(str(body.get("configuration", "")), names)]
        if action not in ("stop", "resume") or policy not in ("close", "freeze") or None in targets:
            raise HTTPException(400, "Acción, configuración o política no válida.")
        try:
            return keys.action_options({"action": action, "configurations": targets, "policy": policy})
        except PasskeyError as error:
            raise HTTPException(403, str(error)) from error

    @app.post("/api/control/verify")
    def control_verify(body: dict = Body(...)) -> dict:
        try:
            purpose = keys.verify_action(body.get("request_id", ""), body.get("credential", {}))
        except PasskeyError as error:
            raise HTTPException(403, str(error)) from error
        import time
        if purpose["action"] == "stop":
            message = control_stop(state_dir, purpose["configurations"], purpose["policy"], "manual (web, passkey)",
                                   int(time.time()))
        else:
            message = control_resume(state_dir, purpose["configurations"])
        return {"message": message}

    @app.get("/api/events")
    async def events() -> StreamingResponse:
        async def stream():
            last = None
            while True:
                try:
                    version = state_version(state_dir)
                except FileNotFoundError:
                    version = None
                if version != last:
                    last = version
                    yield f"event: update\ndata: {json.dumps({'version': version})}\n\n"
                await asyncio.sleep(5)
        return StreamingResponse(stream(), media_type="text/event-stream")

    if static_dir and Path(static_dir).exists():
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="app")
    return app


def main() -> None:
    import os

    import uvicorn

    app = create_app(Path(os.environ.get("BOT_STATE_DIR", "state")), Path(os.environ.get("WEB_STATIC_DIR", "web/dist")),
                     rp_id=os.environ.get("WEB_RP_ID"), origin=os.environ.get("WEB_ORIGIN"))
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("WEB_PORT", "8080")))


if __name__ == "__main__":
    main()
