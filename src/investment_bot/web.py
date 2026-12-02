"""The web app's API (story 8): what the bot is doing and why, read from the service's state. Read only.

It holds no exchange key and has no route that changes anything: every route is a GET. It is meant to be
reachable only through Tailscale, from Ivan's devices.
"""

import asyncio
import json
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from investment_bot.validation import LIVE_LOSS_LIMIT


def state_version(state_dir: Path) -> str:
    stat = (Path(state_dir) / "state.json").stat()
    return f"{stat.st_mtime_ns}-{stat.st_size}"


def create_app(state_dir: Path, static_dir: Path | None = None) -> FastAPI:
    state_dir = Path(state_dir)
    app = FastAPI(title="Trading bot", docs_url=None, redoc_url=None, openapi_url=None)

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
                        ({"took_it": True, "notional_eur": other["notional_eur"], "pnl_eur": other["pnl_eur"]}
                         if other else {"took_it": False})})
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

    app = create_app(Path(os.environ.get("BOT_STATE_DIR", "state")), Path(os.environ.get("WEB_STATIC_DIR", "web/dist")))
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("WEB_PORT", "8080")))


if __name__ == "__main__":
    main()
