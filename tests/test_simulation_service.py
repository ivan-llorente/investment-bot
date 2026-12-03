"""The simulation service (story 3): one run every hour on live data, without real money."""

import json

import pytest
import math

from investment_bot.live_data import LiveMarket
from investment_bot.simulation import Bar, MarketHistory
from investment_bot.simulation_service import run_once
from investment_bot.triggers import Candle

HOUR, DAY = 3600, 86400
START = "2025-03-01"


def market(symbol, days=500, stale=False, drift=0.004):
    """A steadily rising market with daily bars and hourly candles that dip to their average every few hours."""
    bars, hourly, price = [], [], 100.0
    for i in range(days):
        d = f"{_day(i)}"
        o = price
        price = price * math.exp(drift)
        bars.append(Bar(d, o, price * 1.01, o * 0.99, price))
        for h in range(24):
            p = o + (price - o) * h / 24
            low = p * (0.97 if h % 6 == 2 else 0.999)
            hourly.append(Candle(f"{d}T{h:02d}:00:00Z", p, p * 1.001, low, p * 1.0005, 10))
    history = MarketHistory(symbol, bars, {}, {b.day: "kraken" for b in bars})
    last = None if stale else f"{bars[-1].day}T23:59:59Z"
    return LiveMarket(history, hourly, bid=price * 0.9999, ask=price * 1.0001, last_hourly_close_utc=last)


def _day(i):
    from datetime import date, timedelta
    return (date(2024, 1, 1) + timedelta(days=i)).isoformat()


def _now(days=500):
    from datetime import datetime, UTC, date, timedelta
    d = date(2024, 1, 1) + timedelta(days=days)
    return int(datetime(d.year, d.month, d.day, 0, 30, tzinfo=UTC).timestamp())


CONFIG = {
    "mode": "simulation",
    "start_day": START,
    "capital_eur": 1000,
    "configurations": [
        {"name": "A", "horizons": [10, 42, 126], "stop_atr": 4.0, "trail_atr": 4.0, "specialists": {}},
    ],
}


class Phone:
    def __init__(self):
        self.messages = []

    def send(self, text):
        self.messages.append(text)


def run(tmp_path, markets, phone, now=None):
    return run_once(CONFIG, lambda: markets, now or _now(), tmp_path, phone.send)


def test_a_run_simulates_only_from_the_start_day_and_says_it_is_a_simulation(tmp_path):
    phone = Phone()

    run(tmp_path, {"PF_XBTUSD": market("PF_XBTUSD")}, phone)

    state = json.loads((tmp_path / "state.json").read_text())
    assert state["mode"] == "simulation"
    trades = state["configurations"]["A"]["trades"]
    assert trades and all(t["entry_day"] >= START for t in trades)
    assert all("opinions" in t and "size_reason" in t for t in trades)


def test_a_stale_market_is_reported_once_and_its_return_too(tmp_path):
    phone = Phone()

    run(tmp_path, {"PF_XBTUSD": market("PF_XBTUSD"), "PF_SOLUSD": market("PF_SOLUSD", stale=True)}, phone)
    run(tmp_path, {"PF_XBTUSD": market("PF_XBTUSD"), "PF_SOLUSD": market("PF_SOLUSD", stale=True)}, phone)
    run(tmp_path, {"PF_XBTUSD": market("PF_XBTUSD"), "PF_SOLUSD": market("PF_SOLUSD")}, phone)

    assert [m for m in phone.messages if "PF_SOLUSD" in m] == [
        "Datos parados en PF_SOLUSD (última vela cerrada: ninguna). No se abren posiciones en ese mercado.",
        "PF_SOLUSD vuelve a tener datos. Se puede volver a abrir posiciones.",
    ]


def test_a_recorded_trade_that_changes_on_replay_is_reported(tmp_path):
    phone = Phone()
    run(tmp_path, {"PF_XBTUSD": market("PF_XBTUSD")}, phone)
    state = json.loads((tmp_path / "state.json").read_text())
    state["configurations"]["A"]["trades"][0]["entry_price"] = 1.0  # as if the data behind it had changed
    (tmp_path / "state.json").write_text(json.dumps(state))

    run(tmp_path, {"PF_XBTUSD": market("PF_XBTUSD")}, phone)

    assert any("no coincide" in m for m in phone.messages)


def test_the_live_result_is_compared_with_what_the_backtest_gave_for_periods_of_the_same_length():
    from investment_bot.simulation_service import compare_with_backtest

    backtest_equity = [100 * (1.001 ** i) if i % 50 < 45 else 100 * (1.001 ** i) * 0.97 for i in range(400)]
    entries_per_day = [1 if i % 3 == 0 else 0 for i in range(400)]

    calm = compare_with_backtest(days=28, live_drawdown=0.02, live_trades=9, backtest_equity=backtest_equity,
                                 backtest_entries_per_day=entries_per_day)
    deep = compare_with_backtest(days=28, live_drawdown=0.08, live_trades=9, backtest_equity=backtest_equity,
                                 backtest_entries_per_day=entries_per_day)

    assert calm["diverges"] == [] and calm["worst_drawdown"] < 0.08
    assert deep["diverges"] == ["drawdown"]
    assert calm["trades_range"] == [9, 10]


def test_a_divergence_from_the_backtest_is_reported_once(tmp_path):
    phone = Phone()
    flat = {"A": {"equity": [1000.0] * 400, "entries_per_day": [0] * 400}}
    (tmp_path / "expectations.json").write_text(json.dumps(flat))
    crash = market("PF_XBTUSD")
    for i, b in enumerate(crash.history.bars):
        if b.day > "2025-04-20":
            crash.history.bars[i] = Bar(b.day, b.open, b.open * 1.001, b.open * 0.80, b.open * 0.85)

    run(tmp_path, {"PF_XBTUSD": crash}, phone)
    run(tmp_path, {"PF_XBTUSD": crash}, phone)

    assert len([m for m in phone.messages if "diverge" in m]) == 1


def test_configurations_can_look_for_the_pullback_on_one_hour_or_four_hour_candles(tmp_path):
    phone = Phone()
    config = {**CONFIG, "configurations": [
        {**CONFIG["configurations"][0], "name": "1h", "trigger_hours": 1},
        {**CONFIG["configurations"][0], "name": "4h", "trigger_hours": 4},
    ]}

    run_once(config, lambda: {"PF_XBTUSD": market("PF_XBTUSD")}, _now(), tmp_path, phone.send)

    state = json.loads((tmp_path / "state.json").read_text())
    hours = {name: {t["entry_time"][11:13] for t in c["trades"]} for name, c in state["configurations"].items()}
    assert hours["4h"] <= {"00", "04", "08", "12", "16", "20"}
    assert hours["1h"] - {"00", "04", "08", "12", "16", "20"}


def test_the_state_keeps_what_the_web_app_shows(tmp_path):
    phone = Phone()
    config = {**CONFIG, "configurations": [{**CONFIG["configurations"][0], "name": "B",
                                            "specialists": {"market_regime": "follow the regime"}}]}
    falling = market("PF_XBTUSD", drift=-0.004)  # BTC below its 200-day average: a bear market vetoes longs
    run_once(config, lambda: {"PF_XBTUSD": falling, "PF_SOLUSD": market("PF_SOLUSD")}, _now(), tmp_path, phone.send)

    state = json.loads((tmp_path / "state.json").read_text())
    b = state["configurations"]["B"]
    assert b["equity_curve"][0][0] >= START and b["equity_curve"][-1][1] == pytest.approx(b["equity_eur"])
    assert any(v["symbol"] == "PF_SOLUSD" and v["side"] == "long" and v["opinions"][0]["verdict"] == "veto"
               for v in b["vetoes"])
    assert set(state["prices"]) == {"PF_XBTUSD", "PF_SOLUSD"}
    chart = json.loads((tmp_path / "market" / "PF_SOLUSD.json").read_text())
    assert set(chart["candles"]) == {"1d", "4h", "1h"}
    assert len(chart["candles"]["4h"]) == len(chart["value_zone"]["4h"])
    assert chart["btc_regime"]


def test_a_position_still_open_at_the_last_run_is_shown_as_in_progress(tmp_path):
    phone = Phone()

    run(tmp_path, {"PF_XBTUSD": market("PF_XBTUSD")}, phone)

    trades = json.loads((tmp_path / "state.json").read_text())["configurations"]["A"]["trades"]
    in_progress = [t for t in trades if t["in_progress"]]
    assert in_progress and all(t["exit_day"] is None and t["exit_reason"] is None for t in in_progress)
    assert all(t["pnl_eur"] is not None for t in in_progress)  # its current result


def test_trades_are_told_once_and_the_summary_once_a_day(tmp_path):
    phone = Phone()
    early = market("PF_XBTUSD", days=425)  # ends the day before the start: nothing to tell yet
    later = market("PF_XBTUSD", days=500)

    run_once(CONFIG, lambda: {"PF_XBTUSD": early}, _now(425) + 8 * 3600, tmp_path, phone.send)
    run_once(CONFIG, lambda: {"PF_XBTUSD": later}, _now(500) + 8 * 3600, tmp_path, phone.send)
    run_once(CONFIG, lambda: {"PF_XBTUSD": later}, _now(500) + 9 * 3600, tmp_path, phone.send)

    entries = [m for m in phone.messages if " · entrada " in m]
    assert entries and len(entries) == len(set(entries))
    summaries = [m for m in phone.messages if m.startswith("Resumen del")]
    assert len(summaries) == 2  # one per day: the first run and the first run of the later day


def test_a_configuration_that_reaches_the_loss_limit_stops_itself_and_says_so(tmp_path):
    phone = Phone()
    crash = market("PF_XBTUSD")
    for i, b in enumerate(crash.history.bars):
        if b.day > "2025-04-20":
            crash.history.bars[i] = Bar(b.day, b.open, b.open * 1.001, b.open * 0.70, b.open * 0.72)

    config = {**CONFIG, "loss_limit": 0.005}  # a small limit, so the synthetic crash (about 1% down) reaches it
    run_once(config, lambda: {"PF_XBTUSD": crash}, _now(), tmp_path, phone.send)
    run_once(config, lambda: {"PF_XBTUSD": crash}, _now(), tmp_path, phone.send)

    stops = json.loads((tmp_path / "stops.json").read_text())
    assert stops["A"]["reason"].startswith("loss limit") and stops["A"]["policy"] == "close"
    assert len([m for m in phone.messages if m.startswith("Parada automática de A")]) == 1
    state = json.loads((tmp_path / "state.json").read_text())
    assert state["configurations"]["A"]["stopped"]["from_day"] == stops["A"]["from_day"]
    assert all(t["entry_day"] < stops["A"]["from_day"] for t in state["configurations"]["A"]["trades"])


def test_ivan_can_stop_and_resume_a_configuration(tmp_path):
    from investment_bot.simulation_service import resume_configuration, stop_configuration

    phone = Phone()
    run(tmp_path, {"PF_XBTUSD": market("PF_XBTUSD")}, phone)
    stop_configuration(tmp_path, "A", policy="freeze", reason="manual", now=_now())
    run(tmp_path, {"PF_XBTUSD": market("PF_XBTUSD")}, phone)

    state = json.loads((tmp_path / "state.json").read_text())
    assert state["configurations"]["A"]["stopped"]["policy"] == "freeze"
    resume_configuration(tmp_path, "A")
    run(tmp_path, {"PF_XBTUSD": market("PF_XBTUSD")}, phone)
    assert json.loads((tmp_path / "state.json").read_text())["configurations"]["A"]["stopped"] is None


def test_a_trade_smaller_than_krakens_minimum_order_is_flagged(tmp_path):
    phone = Phone()
    specs = {"PF_XBTUSD": {"contractValueTradePrecision": 4}}  # BTC trades in steps of 0.0001
    config = {**CONFIG, "capital_eur": 1000}

    run_once(config, lambda: {"PF_XBTUSD": market("PF_XBTUSD")}, _now(), tmp_path, phone.send, instruments=specs)
    small = {**specs, "PF_XBTUSD": {"contractValueTradePrecision": -6}}  # a step of a million units: nothing fits
    run_once(config, lambda: {"PF_XBTUSD": market("PF_XBTUSD")}, _now(), tmp_path / "other", phone.send,
             instruments=small)

    fits = json.loads((tmp_path / "state.json").read_text())["configurations"]["A"]["trades"]
    too_small = json.loads((tmp_path / "other" / "state.json").read_text())["configurations"]["A"]["trades"]
    assert fits and not any(t["below_kraken_minimum"] for t in fits)
    assert too_small and all(t["below_kraken_minimum"] for t in too_small)


# Story 9: "A with agent" runs next to A, in shadow mode

AGENT_CONFIG = {**CONFIG, "configurations": CONFIG["configurations"] + [
    {"name": "A with agent", "horizons": [10, 42, 126], "stop_atr": 4.0, "trail_atr": 4.0, "specialists": {},
     "counterfactual": "A", "agent": {"analyst_model": "claude-sonnet-5-5", "strategist_model": "claude-opus-5-5",
                                      "monthly_budget_eur": 10}}]}


def halving_agent(model, system, user, tool):
    if tool["name"] == "regime_opinion":
        return {"regime": "trend", "bias": "long", "confidence": 0.6, "reasons": "r", "invalidation": "i"}, \
            {"input_tokens": 1000, "output_tokens": 100}
    return {"decision": "take", "multiplier": 0.5, "confidence": 0.6, "reasons": "late trend", "invalidation": "i"}, \
        {"input_tokens": 1000, "output_tokens": 100}


def run_agent(tmp_path, phone, ask):
    return run_once(AGENT_CONFIG, lambda: {"PF_XBTUSD": market("PF_XBTUSD")}, _now(), tmp_path, phone.send, ask=ask)


def test_a_with_agent_takes_the_same_trades_as_a_at_the_size_the_agent_gives(tmp_path):
    state = run_agent(tmp_path, Phone(), halving_agent)
    a, agent = state["configurations"]["A"], state["configurations"]["A with agent"]
    assert a["trades"] and len(agent["trades"]) == len(a["trades"])
    first_a, first_agent = a["trades"][0], agent["trades"][0]
    assert first_agent["entry_time"] == first_a["entry_time"]
    assert first_agent["quantity"] == pytest.approx(first_a["quantity"] / 2, rel=0.05)
    said = first_agent["opinions"][-1]
    assert said["specialist"] == "agent" and said["values"]["reasons"] == "late trend"
    assert all(o["specialist"] != "agent" for t in a["trades"] for o in t["opinions"])  # A never changes
    assert agent["agent"]["cost_total_eur"] > 0 and (tmp_path / "agents" / "a-with-agent" / "calls.jsonl").exists()


def test_a_replay_does_not_ask_the_agent_again(tmp_path):
    calls = []

    def counting(*args):
        calls.append(args)
        return halving_agent(*args)

    run_agent(tmp_path, Phone(), counting)
    asked = len(calls)
    run_agent(tmp_path, Phone(), counting)
    assert asked > 0 and len(calls) == asked


def test_without_the_agent_a_with_agent_opens_nothing_and_ivan_is_told(tmp_path):
    phone = Phone()
    state = run_agent(tmp_path, phone, None)
    assert state["configurations"]["A"]["trades"] and not state["configurations"]["A with agent"]["trades"]
    assert any("sin respuesta" in m for m in phone.messages)


def test_each_decision_compares_the_result_with_and_without_the_agent_net_of_its_cost(tmp_path):
    state = run_agent(tmp_path, Phone(), halving_agent)
    comparison = state["configurations"]["A with agent"]["agent_comparison"]
    a_trades = state["configurations"]["A"]["trades"]
    assert len(comparison["decisions"]) == len(a_trades)
    d = comparison["decisions"][0]
    assert comparison["against"] == "A"
    assert d["verdict"] == "reduce" and d["multiplier"] == 0.5 and d["confidence"] == 0.6
    assert d["pnl_without_eur"] == pytest.approx(a_trades[0]["pnl_eur"])
    assert d["difference_eur"] == pytest.approx(d["pnl_with_eur"] - d["pnl_without_eur"])
    total = sum(x["difference_eur"] for x in comparison["decisions"])
    assert comparison["difference_eur"] == pytest.approx(total)
    assert comparison["net_eur"] == pytest.approx(total - comparison["ai_cost_eur"])


# The cross-market values in live: VIX and S&P 500, the same sources as the backtest

def _macro_texts(last):
    from tests.test_live_macro import cboe, days
    spx = "observation_date,SP500\n" + "".join(f"{d},{5000 + i % 9}\n" for i, d in enumerate(days(120, last)))
    period = days(120, last)
    return {"vix": cboe([(d, 18.0) for d in period]), "vix3m": cboe([(d, 20.0) for d in period]), "sp500": spx}


def test_the_live_service_feeds_the_vix_and_the_sp500_to_the_agent(tmp_path):
    from datetime import UTC, datetime
    from investment_bot.macro_history import SERIES
    today = datetime.fromtimestamp(_now(), UTC).date().isoformat()
    texts = _macro_texts(today)
    by_url = {url: texts[name] for name, url in SERIES.items()}
    state = run_once(AGENT_CONFIG, lambda: {"PF_XBTUSD": market("PF_XBTUSD")}, _now(), tmp_path, Phone().send,
                     ask=halving_agent, get_macro_text=by_url.get)
    assert state["macro"]["vix_last_day"] == today and "VIX" not in state["macro"]["stale"]
    calls = [json.loads(line) for line in (tmp_path / "agents" / "a-with-agent" / "calls.jsonl").read_text().splitlines()]
    seen = [c["input"] for c in calls if c["role"] == "regime analyst" and c["input"]["day"] >= texts_first_day(texts)]
    assert seen and all(s["vix_vs_vix3m"] == 0.9 and s["cross_market_as_of"] <= s["day"] for s in seen)


def texts_first_day(texts):
    first = texts["vix"].splitlines()[1].split(",")[0]
    return f"{first[6:10]}-{first[0:2]}-{first[3:5]}"


def test_a_stale_cross_market_series_is_reported_once(tmp_path):
    phone = Phone()

    def down(url):
        raise TimeoutError("down")

    for _ in range(2):
        state = run_once(CONFIG, lambda: {"PF_XBTUSD": market("PF_XBTUSD")}, _now(), tmp_path, phone.send,
                         get_macro_text=down)
    assert state["macro"]["stale"] == ["VIX", "S&P 500"]
    assert sum("VIX" in m for m in phone.messages) == 1
