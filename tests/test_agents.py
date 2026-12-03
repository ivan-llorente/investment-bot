"""Story 9: an AI agent reviews every trade configuration A prepares, in shadow mode."""

import json
from datetime import UTC, datetime

import pytest

from investment_bot.agents import (
    AgentConfig, AgentReviewer, anthropic_ask, call_cost, snapshot,
)
from investment_bot.specialists import MacroData, Opinion, ReviewContext

NOW = int(datetime(2026, 12, 10, 1, 0, tzinfo=UTC).timestamp())
CONFIG = AgentConfig(analyst_model="claude-sonnet-5-5", strategist_model="claude-opus-5-5", monthly_budget_eur=10.0)


def ctx(day="2026-12-05", wanted=1, symbol="PF_SOLUSD", n=200):
    closes = [100 * 1.003 ** i for i in range(n)]
    return ReviewContext(symbol, wanted, [c * 1.01 for c in closes], [c * 0.99 for c in closes], closes,
                         [0.0001] * n, day, [1000.0 + i for i in range(n)])


def halve(c):
    return [Opinion("open_interest", {"quadrant": "short squeeze", "lookback": 5}, 0.5, "reduce")]


class FakeModel:
    """Answers like the Anthropic API would through the forced tool: the analyst first, then the strategist."""

    def __init__(self, strategist=None, analyst=None, fail=False):
        self.calls = []
        self.analyst = analyst or {"regime": "trend", "bias": "long", "confidence": 0.7,
                                   "reasons": "clean uptrend", "invalidation": "close below the 42-day low"}
        self.strategist = strategist or {"decision": "take", "multiplier": 0.5, "confidence": 0.6,
                                         "reasons": "trend is late", "invalidation": "funding normalises"}
        self.fail = fail

    def __call__(self, model, system, user, tool):
        self.calls.append({"model": model, "system": system, "user": json.loads(user), "tool": tool["name"]})
        if self.fail:
            raise TimeoutError("provider down")
        answer = self.analyst if tool["name"] == "regime_opinion" else self.strategist
        return answer, {"input_tokens": 2000, "output_tokens": 300}


def reviewer(tmp_path, model, base=halve, trade_from="2026-12-04", now=NOW, config=CONFIG):
    return AgentReviewer("A with agent", config, tmp_path, model, now, trade_from, (10, 42, 126),
                         MacroData({}, {}, {"2026-12-04": 1}), base)


def agent(opinions):
    return next(o for o in opinions if o.specialist == "agent")


# Rule 1 — the agent reviews every trade A prepares, with every computed value

def test_the_snapshot_holds_every_computed_value_and_what_the_rules_decided():
    shot = snapshot(ctx(), (10, 42, 126), halve(None), MacroData({}, {}, {"2026-12-04": 1}))
    assert shot["market"] == "SOL" and shot["proposed_side"] == "long" and shot["day"] == "2026-12-05"
    assert set(shot["trend_return"]) == {"10d", "42d", "126d"} and shot["trend_return"]["10d"] > 0
    for key in ("atr_14_pct", "volatility_7d_vs_90d", "efficiency_ratio_20d", "rsi_14_daily", "funding_today",
                "funding_zscore_90d", "open_interest_change_5d_pct", "open_interest_quadrant_5d",
                "distance_from_20d_high_pct", "distance_from_20d_low_pct"):
        assert key in shot
    assert shot["btc_market_regime"] == "bull"
    assert shot["vix_vs_vix3m"] is None  # not fed in live yet: said, not invented
    assert shot["rules_opinions"] == [{"specialist": "open_interest", "verdict": "reduce", "multiplier": 0.5,
                                       "values": {"quadrant": "short squeeze", "lookback": 5}}]


def test_a_new_setup_is_reviewed_by_the_analyst_then_the_strategist(tmp_path):
    model = FakeModel()
    opinions = reviewer(tmp_path, model)(ctx())
    assert [c["tool"] for c in model.calls] == ["regime_opinion", "trade_decision"]
    assert [c["model"] for c in model.calls] == ["claude-sonnet-5-5", "claude-opus-5-5"]
    assert model.calls[1]["user"]["regime_analyst"]["regime"] == "trend"  # the strategist reads the analyst
    assert opinions[0].specialist == "open_interest"  # A's rules stay as they were
    a = agent(opinions)
    assert (a.multiplier, a.verdict) == (0.5, "reduce")
    assert a.values["reasons"] == "trend is late" and a.values["confidence"] == 0.6
    assert a.values["invalidation"] == "funding normalises" and a.values["regime"]["regime"] == "trend"


def test_impossible_data_is_reported_as_an_anomaly_not_an_opinion(tmp_path):
    model = FakeModel(analyst={"regime": "trend", "bias": "long", "confidence": 0.5, "reasons": "-",
                               "invalidation": "-", "anomaly": "open interest reads zero"})
    r = reviewer(tmp_path, model)
    a = agent(r(ctx()))
    assert (a.verdict, a.multiplier) == ("anomaly", 0.0)
    assert len(model.calls) == 1  # no strategist on impossible data
    assert any("open interest reads zero" in e for e in r.events)


def test_a_setup_that_rules_already_veto_is_not_sent_to_the_agent(tmp_path):
    model = FakeModel()
    opinions = reviewer(tmp_path, model, base=lambda c: [Opinion("market_regime", {}, 0.0, "veto")])(ctx())
    assert model.calls == [] and [o.specialist for o in opinions] == ["market_regime"]


def test_warm_up_days_before_the_start_are_not_sent_to_the_agent(tmp_path):
    model = FakeModel()
    a = agent(reviewer(tmp_path, model)(ctx(day="2026-11-20")))
    assert model.calls == [] and (a.verdict, a.multiplier) == ("not reviewed", 1.0)


# Rule 2 is the simulation's: a veto is a multiplier of 0, a cut a lower one (tests below and in the service)

def test_a_veto_is_a_multiplier_of_zero(tmp_path):
    model = FakeModel(strategist={"decision": "veto", "multiplier": 0.8, "confidence": 0.7, "reasons": "exhausted",
                                  "invalidation": "new high"})
    a = agent(reviewer(tmp_path, model)(ctx(wanted=-1)))
    assert (a.verdict, a.multiplier) == ("veto", 0.0)


# Rule 3 — the AI can only reduce

def test_an_answer_above_one_counts_as_one_and_is_recorded_as_out_of_range(tmp_path):
    model = FakeModel(strategist={"decision": "take", "multiplier": 1.4, "confidence": 0.9, "reasons": "strong",
                                  "invalidation": "-"})
    a = agent(reviewer(tmp_path, model)(ctx()))
    assert (a.multiplier, a.verdict) == (1.0, "agree") and a.values["out_of_range"] == 1.4


# Rule 4 — every call is recorded, and a decision is asked once

def test_every_call_is_recorded_with_what_it_saw_model_prompt_and_cost(tmp_path):
    r = reviewer(tmp_path, FakeModel())
    r(ctx())
    r.save()
    calls = [json.loads(line) for line in (tmp_path / "calls.jsonl").read_text().splitlines()]
    assert [c["role"] for c in calls] == ["regime analyst", "strategist"]
    assert calls[0]["input"]["market"] == "SOL" and calls[1]["input"]["snapshot"]["market"] == "SOL"
    for c in calls:
        assert c["prompt_version"] == CONFIG.prompt_version
        assert {"time_utc", "configuration", "model", "system", "input", "answer", "usage", "cost_eur", "decision_key"} <= set(c)
    assert calls[1]["cost_eur"] == pytest.approx(call_cost("claude-opus-5-5", {"input_tokens": 2000, "output_tokens": 300}))


def test_a_replay_reuses_the_stored_answer_and_does_not_call_the_ai_again(tmp_path):
    first = reviewer(tmp_path, FakeModel())
    first(ctx())
    first.save()
    model = FakeModel(strategist={"decision": "veto", "multiplier": 0, "confidence": 1, "reasons": "-", "invalidation": "-"})
    a = agent(reviewer(tmp_path, model)(ctx()))
    assert model.calls == [] and a.multiplier == 0.5


def test_one_review_per_setup_while_it_waits_for_its_trigger(tmp_path):
    model = FakeModel()
    r = reviewer(tmp_path, model)
    r(ctx(day="2026-12-05"))
    a = agent(r(ctx(day="2026-12-06")))  # same setup, still armed the next day
    assert len(model.calls) == 2 and a.multiplier == 0.5
    r(ctx(day="2026-12-07", wanted=-1))  # the trend turned: a new setup
    assert len(model.calls) == 4


# Rule 5 — the identity is frozen: a new prompt version is a new configuration (its own folder, from zero)

def test_the_prompt_version_is_part_of_every_decision(tmp_path):
    a = agent(reviewer(tmp_path, FakeModel())(ctx()))
    assert a.values["prompt_version"] == CONFIG.prompt_version
    assert a.values["models"] == {"regime analyst": "claude-sonnet-5-5", "strategist": "claude-opus-5-5"}


# Rule 6 — without an answer, no new risk

def test_when_the_provider_is_down_the_decision_is_no_answer_and_ivan_is_told(tmp_path):
    r = reviewer(tmp_path, FakeModel(fail=True))
    a = agent(r(ctx()))
    assert (a.verdict, a.multiplier) == ("no answer", 0.0)
    assert any("sin respuesta" in e.lower() for e in r.events)


def test_a_missing_answer_is_retried_the_next_day_but_not_within_the_same_day(tmp_path):
    first = reviewer(tmp_path, FakeModel(fail=True))
    first(ctx(day="2026-12-05"))
    first.save()
    model = FakeModel()
    again = reviewer(tmp_path, model)
    assert agent(again(ctx(day="2026-12-05"))).verdict == "no answer" and model.calls == []
    assert agent(again(ctx(day="2026-12-06"))).multiplier == 0.5 and len(model.calls) == 2


def test_without_an_api_key_there_is_no_answer(tmp_path):
    r = AgentReviewer("A with agent", CONFIG, tmp_path, None, NOW, "2026-12-04", (10, 42, 126), MacroData({}, {}), None)
    assert agent(r(ctx())).verdict == "no answer"


def test_when_the_monthly_budget_is_spent_the_agent_is_not_called_and_ivan_is_told_once(tmp_path):
    tiny = AgentConfig("claude-sonnet-5-5", "claude-opus-5-5", monthly_budget_eur=0.01)
    model = FakeModel()
    r = reviewer(tmp_path, model, config=tiny)
    r(ctx(symbol="PF_SOLUSD"))  # spends more than the budget
    a = agent(r(ctx(symbol="PF_XRPUSD")))
    r(ctx(symbol="PF_LINKUSD"))
    assert len(model.calls) == 2 and a.verdict == "no answer" and a.values["error"] == "monthly budget spent"
    assert sum("presupuesto" in e for e in r.events) == 1
    r.save()
    later = reviewer(tmp_path, model, config=tiny)
    later(ctx(symbol="PF_AAVEUSD"))
    assert not any("presupuesto" in e for e in later.events)


def test_the_summary_reports_the_cost_of_the_month_and_in_total(tmp_path):
    r = reviewer(tmp_path, FakeModel())
    r(ctx())
    r.save()
    s = r.summary()
    expected = call_cost("claude-sonnet-5-5", {"input_tokens": 2000, "output_tokens": 300}) + \
        call_cost("claude-opus-5-5", {"input_tokens": 2000, "output_tokens": 300})
    assert s["cost_month_eur"] == pytest.approx(expected) and s["cost_total_eur"] == pytest.approx(expected)
    assert s["monthly_budget_eur"] == 10.0 and s["prompt_version"] == CONFIG.prompt_version


# The Anthropic call: a forced tool gives a structured answer

def test_the_anthropic_call_forces_the_tool_and_returns_its_input_and_usage():
    sent = {}

    def transport(url, headers, body):
        sent.update(url=url, headers=headers, body=json.loads(body))
        return {"content": [{"type": "tool_use", "name": "trade_decision", "input": {"decision": "take"}}],
                "usage": {"input_tokens": 10, "output_tokens": 5}}

    ask = anthropic_ask("secret", transport)
    answer, usage = ask("claude-opus-5-5", "system", "{}", {"name": "trade_decision", "description": "d",
                                                            "input_schema": {"type": "object"}})
    assert answer == {"decision": "take"} and usage == {"input_tokens": 10, "output_tokens": 5}
    assert sent["url"] == "https://api.anthropic.com/v1/messages"
    assert sent["headers"]["x-api-key"] == "secret" and sent["headers"]["anthropic-version"] == "2023-06-01"
    assert sent["body"]["tool_choice"] == {"type": "tool", "name": "trade_decision"}
    assert sent["body"]["model"] == "claude-opus-5-5" and sent["body"]["system"] == "system"


def test_an_answer_without_the_tool_is_an_error():
    ask = anthropic_ask("k", lambda url, headers, body: {"content": [{"type": "text", "text": "hi"}], "usage": {}})
    with pytest.raises(ValueError):
        ask("m", "s", "{}", {"name": "trade_decision", "description": "", "input_schema": {}})


def test_the_close_before_the_start_day_is_reviewed_because_its_setup_can_enter_on_the_start_day(tmp_path):
    model = FakeModel()
    a = agent(reviewer(tmp_path, model)(ctx(day="2026-12-03")))
    assert len(model.calls) == 2 and a.multiplier == 0.5
