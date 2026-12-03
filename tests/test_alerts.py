"""Story 4: Ivan is told what the bot does, once, and gets a summary every morning even when nothing happened."""

from investment_bot.alerts import daily_summary, trade_events

SOL_ENTRY = {"symbol": "PF_SOLUSD", "side": "long", "entry_day": "2026-12-05", "entry_time": "2026-12-05T12:00:00Z",
             "entry_price": 142.3, "stop": 136.8, "notional_eur": 460.0, "size_reason": "volatility target",
             "in_progress": True, "exit_reason": None, "pnl_eur": 0.5,
             "opinions": [{"specialist": "open_interest", "verdict": "agree", "multiplier": 1.0,
                           "values": {"quadrant": "new longs", "lookback": 5}}]}
SOL_STOPPED = {**SOL_ENTRY, "in_progress": False, "exit_day": "2026-12-06", "exit_reason": "stop", "pnl_eur": -6.8}
A = "A: pullback 4h + open interest"
B = "B: A + BTC bull/bear regime"
ALERTS = {"during_the_day": [A], "vetoes_during_the_day": False, "daily_summary_hour": 8}


def state(trades_a, trades_b=(), vetoes_b=()):
    return {"configurations": {A: {"trades": list(trades_a), "vetoes": []},
                               B: {"trades": list(trades_b), "vetoes": list(vetoes_b)}}}


def test_an_entry_is_told_once_with_its_reasons():
    message = trade_events(state([]), state([SOL_ENTRY]), ALERTS)

    assert message.startswith("A · entrada LARGO SOL a 142,30")
    assert "460 €" in message and "stop 136,80" in message
    assert "volatilidad objetivo" in message and "open interest: nuevos largos" in message
    assert trade_events(state([SOL_ENTRY]), state([SOL_ENTRY]), ALERTS) is None


def test_a_stop_is_told_with_its_result():
    message = trade_events(state([SOL_ENTRY]), state([SOL_STOPPED]), ALERTS)

    assert message == "A · STOP SOL: −6,80 € (−1,5%)"


def test_several_events_at_once_go_in_one_message_and_other_configurations_wait_for_the_summary():
    xrp = {**SOL_ENTRY, "symbol": "PF_XRPUSD", "entry_price": 2.1, "stop": 1.9}
    message = trade_events(state([]), state([SOL_ENTRY, xrp], [SOL_ENTRY]), ALERTS)

    assert message.count("\n") == 1  # two lines, both of A
    assert "B" not in message.split(" · ")[0]


def test_the_daily_summary_arrives_at_eight_in_madrid_once_a_day_even_on_a_quiet_day():
    quiet = {"capital_eur": 1000, "configurations": {A: {"equity_eur": 1012.0, "return": 0.012, "max_drawdown": 0.01,
                                                          "trades": [], "vetoes": [],
                                                          "equity_curve": [["2026-12-05", 1012.0], ["2026-12-06", 1012.0]]}}}
    before_eight = 1796536800  # 2026-12-06 07:00 in Madrid
    after_eight = before_eight + 3 * 3600

    assert daily_summary(quiet, before_eight, ALERTS, last_sent=None) is None
    text = daily_summary(quiet, after_eight, ALERTS, last_sent=None)
    assert text.startswith("Resumen del 6 dic")
    assert "A: 1012,00 € (+1,2% desde el inicio), ayer +0,00 €" in text
    assert "Sin operaciones ayer." in text
    assert daily_summary(quiet, after_eight + 3600, ALERTS, last_sent="2026-12-06") is None


def test_the_summary_lists_yesterdays_vetoes():
    with_veto = {"capital_eur": 1000, "configurations": {B: {
        "equity_eur": 990.0, "return": -0.01, "max_drawdown": 0.02, "trades": [],
        "vetoes": [{"day": "2026-12-05", "symbol": "PF_XRPUSD", "side": "short", "opinions": [
            {"specialist": "market_regime", "verdict": "veto", "multiplier": 0.0, "values": {"btc_regime": "bull"}}]}],
        "equity_curve": [["2026-12-05", 995.0], ["2026-12-06", 990.0]]}}}

    text = daily_summary(with_veto, 1796536800 + 3 * 3600, ALERTS, last_sent=None)

    assert "Vetos ayer: B no abrió corto en XRP (régimen de BTC alcista)." in text


# Story 9: the agent next to A in the morning summary

AGENT = "A with agent"


def agent_says(verdict, multiplier, reasons="late trend"):
    return {"specialist": "agent", "verdict": verdict, "multiplier": multiplier,
            "values": {"reasons": reasons, "confidence": 0.6, "error": "provider down"}}


def test_the_summary_puts_the_agent_next_to_a_with_the_difference_and_its_cost():
    cut = {**SOL_ENTRY, "entry_day": "2026-12-05", "opinions": SOL_ENTRY["opinions"] + [agent_says("reduce", 0.5)]}
    s = {"capital_eur": 1000, "configurations": {AGENT: {
        "equity_eur": 1003.0, "return": 0.003, "max_drawdown": 0.01, "trades": [cut],
        "vetoes": [{"day": "2026-12-05", "symbol": "PF_XRPUSD", "side": "short",
                    "opinions": [agent_says("veto", 0.0, "exhausted move")]},
                   {"day": "2026-12-05", "symbol": "PF_LINKUSD", "side": "long",
                    "opinions": [agent_says("no answer", 0.0)]}],
        "equity_curve": [["2026-12-05", 1001.0], ["2026-12-06", 1003.0]],
        "agent": {"cost_month_eur": 0.4, "cost_total_eur": 0.4},
        "agent_comparison": {"against": A, "decisions": [{}, {}, {}], "difference_eur": 2.5, "ai_cost_eur": 0.4,
                             "net_eur": 2.1}}}}

    text = daily_summary(s, 1796536800 + 3 * 3600, ALERTS, last_sent=None)

    assert "A with agent frente a A: +2,50 € en 3 decisiones, coste de la IA 0,40 €, neto +2,10 €" in text
    assert "A with agent no abrió corto en XRP (agente: veto, exhausted move)" in text
    assert "A with agent no abrió largo en LINK (agente sin respuesta)" in text
    assert "Recortes del agente ayer: SOL al 50% (late trend)." in text
