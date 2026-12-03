"""The web app's API (story 8): summary first, every decision explained, charts with the trades, nothing that acts."""

import json

import pytest
from fastapi.testclient import TestClient

from investment_bot.simulation_service import run_once
from investment_bot.web import create_app
from tests.test_simulation_service import CONFIG, START, Phone, _now, market

CONFIGS = {**CONFIG, "configurations": [
    {**CONFIG["configurations"][0], "name": "A", "counterfactual": "A without specialists",
     "specialists": {"market_regime": "follow the regime"}},
    {**CONFIG["configurations"][0], "name": "A without specialists"},
]}


@pytest.fixture
def client(tmp_path):
    markets = {"PF_XBTUSD": market("PF_XBTUSD"), "PF_SOLUSD": market("PF_SOLUSD", stale=True)}
    run_once(CONFIGS, lambda: markets, _now(), tmp_path, Phone().send)
    return TestClient(create_app(tmp_path))


def test_the_summary_opens_on_the_balance_the_gain_and_the_trades_in_progress(client):
    s = client.get("/api/summary").json()

    assert s["mode"] == "simulation" and s["configuration"] == "A"
    assert s["configurations"] == ["A", "A without specialists"]
    assert s["balance_eur"] == pytest.approx(s["capital_eur"] + s["gain_eur"])
    assert s["gain_pct"] == pytest.approx(s["gain_eur"] / s["capital_eur"])
    assert s["loss_limit"] == 0.20
    assert all(t["in_progress"] for t in s["in_progress"])
    assert s["stale_markets"] == ["PF_SOLUSD"]  # the first thing to see when something is wrong


def test_the_summary_of_another_configuration(client):
    assert client.get("/api/summary", params={"configuration": "A without specialists"}).json()["configuration"] == \
        "A without specialists"


def test_every_decision_comes_with_its_reasons_and_the_counterfactual(client):
    decisions = client.get("/api/decisions", params={"configuration": "A"}).json()

    entries = [d for d in decisions if d["kind"] == "entry"]
    assert entries
    e = entries[0]
    for key in ("time", "symbol", "side", "opinions", "size_reason", "entry_price", "stop", "horizons", "counterfactual"):
        assert key in e
    times = [d["time"] for d in decisions]
    assert times == sorted(times, reverse=True)


def test_decisions_can_be_filtered_by_market(client):
    only_btc = client.get("/api/decisions", params={"configuration": "A", "market": "PF_XBTUSD"}).json()

    assert only_btc and {d["symbol"] for d in only_btc} == {"PF_XBTUSD"}


def test_a_market_chart_carries_the_candles_the_value_zone_the_regime_and_the_trades(client):
    chart = client.get("/api/market/PF_XBTUSD", params={"timeframe": "4h", "configuration": "A"}).json()

    assert chart["timeframe"] == "4h" and chart["candles"] and len(chart["value_zone"]) == len(chart["candles"])
    assert "btc_regime" in chart
    assert all(t["symbol"] == "PF_XBTUSD" for t in chart["trades"])


def test_the_app_only_changes_anything_through_a_passkey_confirmation(client):
    routes = [r for r in client.app.routes if getattr(r, "methods", None)]
    writes = {r.path for r in routes if not r.methods <= {"GET", "HEAD"}}
    assert writes == {"/api/passkey/register/options", "/api/passkey/register/verify", "/api/control/options",
                      "/api/control/verify"}
    assert client.post("/api/summary").status_code == 405
    assert client.post("/api/passkey/register/options", json={"code": "00000000"}).status_code == 403
    assert client.post("/api/control/verify", json={"request_id": "x", "credential": {}}).status_code == 403


def test_the_app_tells_the_page_when_the_state_changes(tmp_path):
    from investment_bot.web import state_version

    (tmp_path / "state.json").write_text(json.dumps({"x": 1}))
    first = state_version(tmp_path)
    (tmp_path / "state.json").write_text(json.dumps({"x": 2, "longer": True}))

    assert state_version(tmp_path) != first


def test_the_results_of_a_period_are_net_of_every_cost(client):
    s = client.get("/api/summary").json()
    r = client.get("/api/results", params={"configuration": "A", "start": START, "end": "2099-12-31"}).json()

    assert r["mode"] == "simulation"
    assert r["result_eur"] == pytest.approx(s["balance_eur"] - s["capital_eur"], abs=0.01)
    for key in ("result_pct", "max_drawdown", "trades", "won_share", "fees_eur", "slippage_eur", "funding_eur"):
        assert key in r


def test_a_period_with_no_trades_says_so(client):
    r = client.get("/api/results", params={"configuration": "A", "start": "2001-01-01", "end": "2001-01-31"}).json()

    assert r["trades"] == 0 and r["result_eur"] == 0


def test_every_trade_can_be_downloaded_as_a_spreadsheet(client):
    answer = client.get("/api/trades.csv", params={"configuration": "A"})

    assert answer.headers["content-type"].startswith("text/csv")
    lines = answer.text.strip().splitlines()
    assert lines[0].startswith("modo;configuración;mercado;lado;entrada;salida")
    assert all(line.startswith("simulación;A;") for line in lines[1:])


def test_the_tax_workbook_has_the_summary_for_the_declaration_and_every_trade(client):
    import io

    import openpyxl

    answer = client.get("/api/tax/2025.xlsx", params={"configuration": "A"})
    assert answer.status_code == 200
    book = openpyxl.load_workbook(io.BytesIO(answer.content))
    assert book.sheetnames == ["Resumen", "Operaciones", "Notas"]

    rows = list(book["Operaciones"].iter_rows(values_only=True))
    header, trades = rows[0], rows[1:]
    assert header[:8] == ("Mercado", "Lado", "Fecha de adquisición", "Fecha de transmisión", "Valor de adquisición (€)",
                          "Valor de transmisión (€)", "Funding (€)", "Ganancia o pérdida (€)")
    for t in trades:  # the gain is the transmission value minus the acquisition value, plus funding
        assert t[7] == pytest.approx(t[5] - t[4] + t[6], abs=0.01)
    summary = {r[0]: r[1] for r in book["Resumen"].iter_rows(values_only=True) if r[0]}
    assert summary["Resultado neto (€)"] == pytest.approx(sum(t[7] for t in trades), abs=0.01)
    assert summary["Modo"] == "simulación"


# Story 9: the agent's decisions and its comparison with A

@pytest.fixture
def agent_client(tmp_path):
    from tests.test_simulation_service import AGENT_CONFIG, halving_agent
    run_once(AGENT_CONFIG, lambda: {"PF_XBTUSD": market("PF_XBTUSD")}, _now(), tmp_path, Phone().send, ask=halving_agent)
    return TestClient(create_app(tmp_path))


def test_an_entry_of_a_with_agent_shows_what_the_agent_said_and_what_a_did(agent_client):
    entry = next(d for d in agent_client.get("/api/decisions", params={"configuration": "A with agent"}).json()
                 if d["kind"] == "entry")
    said = entry["opinions"][-1]
    assert said["specialist"] == "agent" and said["values"]["reasons"] == "late trend"
    assert {"snapshot", "models", "prompt_version", "cost_eur", "confidence"} <= set(said["values"])
    assert entry["counterfactual"]["name"] == "A" and entry["counterfactual"]["took_it"]


def test_the_results_of_a_with_agent_compare_each_decision_with_a_net_of_the_ai_cost(agent_client):
    r = agent_client.get("/api/results", params={"configuration": "A with agent"}).json()
    assert r["agent"]["against"] == "A" and r["agent"]["decisions"]
    assert r["agent"]["net_eur"] == pytest.approx(r["agent"]["difference_eur"] - r["agent"]["ai_cost_eur"])
    assert r["agent"]["cost_month_eur"] > 0 and r["agent"]["monthly_budget_eur"] == 10


def test_the_results_of_a_configuration_without_agent_have_no_agent_section(agent_client):
    assert agent_client.get("/api/results", params={"configuration": "A"}).json()["agent"] is None
