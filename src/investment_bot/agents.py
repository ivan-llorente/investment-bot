"""Story 9: an AI agent reviews every trade a configuration prepares, in shadow mode.

The design document's agentic strategy, first slice: one level (swing, the daily setups of configuration A) and
two agents. A regime analyst says what kind of market it is; a strategist reads every computed value, what A's
rules already decided and the analyst's opinion, and answers how much of the trade to take (a multiplier from
0 to 1) or vetoes it. The answer is one more opinion in the review, so it can only reduce: the simulation
multiplies the size by it and treats 0 as a veto.

Every call to the AI is appended to `calls.jsonl` (what it saw, the model, the prompt version, the raw answer and
its cost). Every answer is stored in `decisions.json` and reused when the service replays from the start day, so
the AI is asked once per setup and the replay matches what happened. A setup is reviewed once while it waits for
its trigger; a new setup (the trend turned, or a trade closed) is reviewed again. Without an answer (the provider
is down, there is no key, the month's budget is spent, or the data is impossible) there is no new risk: the
decision is "no answer" or "anomaly", with a multiplier of 0, and it is asked again the next day.
"""

import json
import re
import urllib.request
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Callable

from investment_bot.specialists import (
    MacroData, Opinion, Review, ReviewContext, efficiency_ratio, funding_zscore, open_interest_opinion,
    volatility_ratio,
)
from investment_bot.strategy import average_true_range
from investment_bot.triggers import rsi

PROMPT_VERSION = "2026-12-03.1"

# USD per million tokens, input and output (Anthropic's price list, 2026-12-03). The cost is counted in euros at
# one euro per dollar, which overstates it slightly: the budget is never exceeded because of the exchange rate.
PRICES = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50)}

Ask = Callable[[str, str, str, dict], tuple[dict, dict]]  # model, system, user, tool -> (answer, usage)


@dataclass(frozen=True)
class AgentConfig:
    analyst_model: str
    strategist_model: str
    monthly_budget_eur: float = 10.0
    prompt_version: str = PROMPT_VERSION

    @classmethod
    def from_dict(cls, d: dict) -> "AgentConfig":
        return cls(d["analyst_model"], d["strategist_model"], d.get("monthly_budget_eur", 10.0),
                   d.get("prompt_version", PROMPT_VERSION))


ANALYST_SYSTEM = """You are the regime analyst of a systematic crypto futures trading bot.
You receive a snapshot of computed values for one market at a daily close, and the side the bot's rules propose.
Say what kind of market this is: "trend", "range", "stress" or "euphoria", which side it favours, how confident
you are (0 to 1, calibrated: 0.5 means a coin flip), why, and what would prove you wrong.
Use only the values given; do not guess news or dates. Values marked null are unknown, not zero.
If a value is impossible (a negative price, open interest of zero, a return beyond what is physically possible),
report it in "anomaly" instead of giving an opinion on it."""

STRATEGIST_SYSTEM = """You are the strategist of a systematic crypto futures trading bot.
The bot's fixed rules have prepared a trade: a daily trend setup that will enter on a pullback on 4-hour candles,
with a stop at twice the daily ATR, a trailing stop and its own sizing (1% risk to the stop, a 2x leverage cap
and a 10% portfolio volatility target). You receive every computed value for that market, what the rules'
specialists already decided, and the regime analyst's opinion.
Decide how much of this trade to take: "take" with a multiplier from 0 to 1 (1 takes it as the rules size it,
0.5 half of it), or "veto" to skip it. You can only reduce: you can never make a trade larger than the rules do.
Agreement between the analyst and the rules is not independent confirmation; they read the same data.
Give your confidence (0 to 1, calibrated), your reasons and what would prove you wrong. Use only the values given.
If a value is impossible, report it in "anomaly"."""

ANALYST_TOOL = {
    "name": "regime_opinion",
    "description": "The regime analyst's opinion on the market in the snapshot.",
    "input_schema": {"type": "object", "properties": {
        "regime": {"type": "string", "enum": ["trend", "range", "stress", "euphoria"]},
        "bias": {"type": "string", "enum": ["long", "short", "neutral"]},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "reasons": {"type": "string"},
        "invalidation": {"type": "string"},
        "anomaly": {"type": ["string", "null"], "description": "An impossible value in the snapshot, or null."},
    }, "required": ["regime", "bias", "confidence", "reasons", "invalidation"]},
}

STRATEGIST_TOOL = {
    "name": "trade_decision",
    "description": "How much of the prepared trade to take, or a veto.",
    "input_schema": {"type": "object", "properties": {
        "decision": {"type": "string", "enum": ["take", "veto"]},
        "multiplier": {"type": "number", "minimum": 0, "maximum": 1},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "reasons": {"type": "string"},
        "invalidation": {"type": "string"},
        "anomaly": {"type": ["string", "null"], "description": "An impossible value in the snapshot, or null."},
    }, "required": ["decision", "multiplier", "confidence", "reasons", "invalidation"]},
}

ROLES = {"regime analyst": (ANALYST_SYSTEM, ANALYST_TOOL), "strategist": (STRATEGIST_SYSTEM, STRATEGIST_TOOL)}


def _r(x: float | None, digits: int = 4) -> float | None:
    return None if x is None else round(x, digits)


def _market(symbol: str) -> str:
    return symbol.removeprefix("PF_").removesuffix("USD").replace("XBT", "BTC")


def snapshot(ctx: ReviewContext, horizons: tuple[int, ...], rules_opinions: list[Opinion], macro: MacroData) -> dict:
    """Every computed value the bot has for this market at the decision day's close, in plain names."""
    closes, highs, lows = ctx.closes, ctx.highs, ctx.lows
    last = closes[-1]
    atr = average_true_range(highs, lows, closes, 14)
    oi = ctx.open_interest
    oi_change = (oi[-1] / oi[-6] - 1) if len(oi) > 5 and oi[-1] and oi[-6] else None
    regime = macro.last_known(macro.btc_regime, ctx.day) if macro.btc_regime else None
    return {
        "market": _market(ctx.symbol), "proposed_side": "long" if ctx.wanted > 0 else "short", "day": ctx.day,
        "close": last,
        "trend_return": {f"{h}d": _r(last / closes[-1 - h] - 1) if len(closes) > h else None for h in horizons},
        "atr_14_pct": _r(atr / last if atr else None),
        "volatility_7d_vs_90d": _r(volatility_ratio(closes)),
        "efficiency_ratio_20d": _r(efficiency_ratio(closes)),
        "rsi_14_daily": _r(rsi(closes)[-1], 2),
        "distance_from_20d_high_pct": _r(last / max(highs[-20:]) - 1),
        "distance_from_20d_low_pct": _r(last / min(lows[-20:]) - 1),
        "funding_today": _r(ctx.funding[-1], 8) if ctx.funding else None,
        "funding_7d_sum": _r(sum(ctx.funding[-7:]), 6) if ctx.funding else None,
        "funding_zscore_90d": _r(funding_zscore(ctx.funding), 2),
        "open_interest_change_5d_pct": _r(oi_change),
        "open_interest_quadrant_5d": open_interest_opinion(ctx, 5).values["quadrant"],
        "btc_market_regime": {1: "bull", -1: "bear"}.get(regime, "unknown"),
        "vix_vs_vix3m": _r(macro.last_known(macro.vix_ratio, ctx.day)) if macro.vix_ratio else None,
        # The US series stop on weekends and holidays: the day of the last value says how fresh it is.
        "cross_market_as_of": max((d for d in macro.vix_ratio if d <= ctx.day), default=None),
        "btc_sp500_correlation_60d": _r(macro.last_known(macro.btc_equity_correlation, ctx.day))
        if macro.btc_equity_correlation else None,
        "rules_opinions": [{"specialist": o.specialist, "verdict": o.verdict, "multiplier": o.multiplier,
                            "values": o.values} for o in rules_opinions],
    }


def call_cost(model: str, usage: dict) -> float:
    inp, out = PRICES.get(model, max(PRICES.values()))
    return (usage.get("input_tokens", 0) * inp + usage.get("output_tokens", 0) * out) / 1_000_000


def anthropic_ask(api_key: str, transport: Callable[[str, dict, str], dict] | None = None,
                  max_tokens: int = 1000) -> Ask:
    """A call to the Anthropic Messages API that forces the role's tool, so the answer comes structured."""
    def http(url: str, headers: dict, body: str) -> dict:
        request = urllib.request.Request(url, data=body.encode(), headers=headers, method="POST")
        with urllib.request.urlopen(request, timeout=90) as response:
            return json.loads(response.read())

    send = transport or http

    def ask(model: str, system: str, user: str, tool: dict) -> tuple[dict, dict]:
        body = {"model": model, "max_tokens": max_tokens, "system": system,
                "messages": [{"role": "user", "content": user}], "tools": [tool],
                "tool_choice": {"type": "tool", "name": tool["name"]}}
        reply = send("https://api.anthropic.com/v1/messages",
                     {"x-api-key": api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                     json.dumps(body))
        for block in reply.get("content", []):
            if block.get("type") == "tool_use" and block.get("name") == tool["name"]:
                return block["input"], {k: reply.get("usage", {}).get(k, 0) for k in ("input_tokens", "output_tokens")}
        raise ValueError(f"The answer has no {tool['name']}: {str(reply)[:200]}")

    return ask


def folder_name(configuration: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", configuration.lower()).strip("-")


class AgentReviewer:
    """The review of a configuration with the agent: the rules' opinions, then the agent's, as one more opinion."""

    def __init__(self, configuration: str, config: AgentConfig, folder: Path, ask: Ask | None, now: int,
                 trade_from: str, horizons: tuple[int, ...], macro: MacroData, base: Review | None):
        self.configuration, self.config, self.folder = configuration, config, Path(folder)
        self.ask, self.now, self.trade_from = ask, now, trade_from
        self.horizons, self.macro, self.base = tuple(horizons), macro, base
        self.month = datetime.fromtimestamp(now, UTC).strftime("%Y-%m")
        path = self.folder / "decisions.json"
        self.store = json.loads(path.read_text()) if path.exists() else {}
        for key in ("episodes", "unanswered", "spent", "budget_notified"):
            self.store.setdefault(key, [] if key == "budget_notified" else {})
        self.events: list[str] = []
        self._calls: list[dict] = []
        self._last: dict[str, tuple[int, str, str]] = {}  # symbol -> (side, last day reviewed, setup's first day)

    def __call__(self, ctx: ReviewContext) -> list[Opinion]:
        rules = self.base(ctx) if self.base else []
        if not all(o.multiplier > 0 for o in rules):
            return rules  # the rules already skip it: nothing for the agent to review
        last = self._last.get(ctx.symbol)
        yesterday = (date.fromisoformat(ctx.day) - timedelta(days=1)).isoformat()
        setup_day = last[2] if last and last[0] == ctx.wanted and last[1] == yesterday else ctx.day
        self._last[ctx.symbol] = (ctx.wanted, ctx.day, setup_day)
        if self.trade_from and ctx.day < self._first_review_day():
            return rules + [Opinion("agent", {}, 1.0, "not reviewed")]
        side = "long" if ctx.wanted > 0 else "short"
        setup = f"{ctx.symbol}|{side}|{setup_day}"
        if setup in self.store["episodes"]:
            return rules + [self._opinion(self.store["episodes"][setup])]
        today = f"{ctx.symbol}|{side}|{ctx.day}"
        if today in self.store["unanswered"]:
            return rules + [self._opinion(self.store["unanswered"][today])]
        decision = self._decide(ctx, rules, setup)
        if decision["verdict"] in ("no answer", "anomaly"):
            self.store["unanswered"][today] = decision
        else:
            self.store["episodes"][setup] = decision
        return rules + [self._opinion(decision)]

    def _first_review_day(self) -> str:
        # The close of the day before the start prepares the setups that can enter on the start day.
        return (date.fromisoformat(self.trade_from) - timedelta(days=1)).isoformat()

    def _opinion(self, decision: dict) -> Opinion:
        return Opinion("agent", decision, decision["multiplier"], decision["verdict"])

    def _decide(self, ctx: ReviewContext, rules: list[Opinion], setup: str) -> dict:
        shot = snapshot(ctx, self.horizons, rules, self.macro)
        common = {"setup": setup, "prompt_version": self.config.prompt_version,
                  "models": {"regime analyst": self.config.analyst_model, "strategist": self.config.strategist_model},
                  "snapshot": shot}
        where = f"{_market(ctx.symbol)} ({shot['proposed_side']}, {ctx.day})"

        def unanswered(error: str) -> dict:
            if error != "monthly budget spent":
                self.events.append(f"Agente de {self.configuration} sin respuesta en {where}: {error}. "
                                   "No entra en esa operación; se vuelve a preguntar mañana.")
            return {**common, "verdict": "no answer", "multiplier": 0.0, "error": error, "cost_eur": 0.0}

        if self.ask is None:
            return unanswered("no API key")
        cost = 0.0
        try:
            if self._spent() >= self.config.monthly_budget_eur:
                return self._budget_spent(unanswered)
            regime, c = self._call("regime analyst", self.config.analyst_model, shot, setup)
            cost += c
            if regime.get("anomaly"):
                return self._anomaly(common, regime, None, cost, where)
            if self._spent() >= self.config.monthly_budget_eur:
                return {**self._budget_spent(unanswered), "regime": regime, "cost_eur": cost}
            answer, c = self._call("strategist", self.config.strategist_model,
                                   {"snapshot": shot, "regime_analyst": regime}, setup)
            cost += c
        except Exception as error:  # the provider is down, or answered something unusable
            return {**unanswered(f"{type(error).__name__}: {error}"[:200]), "cost_eur": cost}
        if answer.get("anomaly"):
            return self._anomaly(common, regime, answer, cost, where)
        asked = float(answer.get("multiplier", 0.0))
        multiplier = 0.0 if answer.get("decision") == "veto" else min(1.0, max(0.0, asked))
        verdict = "veto" if multiplier == 0 else "reduce" if multiplier < 1 else "agree"
        decision = {**common, "verdict": verdict, "multiplier": multiplier, "confidence": answer.get("confidence"),
                    "reasons": answer.get("reasons", ""), "invalidation": answer.get("invalidation", ""),
                    "regime": regime, "cost_eur": cost}
        if not 0 <= asked <= 1:
            decision["out_of_range"] = asked
        return decision

    def _anomaly(self, common: dict, regime: dict, answer: dict | None, cost: float, where: str) -> dict:
        found = (answer or regime)["anomaly"]
        self.events.append(f"Agente de {self.configuration}: dato imposible en {where}: {found}. "
                           "No entra en esa operación.")
        return {**common, "verdict": "anomaly", "multiplier": 0.0, "anomaly": found, "regime": regime,
                "cost_eur": cost}

    def _budget_spent(self, unanswered) -> dict:
        if self.month not in self.store["budget_notified"]:
            self.store["budget_notified"].append(self.month)
            self.events.append(f"Agotado el presupuesto de IA del mes en {self.configuration} "
                               f"({self.config.monthly_budget_eur:.0f} €): el agente no se consulta hasta el mes que viene "
                               "y no entra en operaciones nuevas.")
        return unanswered("monthly budget spent")

    def _spent(self) -> float:
        return self.store["spent"].get(self.month, 0.0)

    def _call(self, role: str, model: str, content: dict, setup: str) -> tuple[dict, float]:
        system, tool = ROLES[role]
        record = {"time_utc": datetime.fromtimestamp(self.now, UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                  "configuration": self.configuration, "decision_key": setup, "role": role, "model": model,
                  "prompt_version": self.config.prompt_version, "system": system, "tool": tool["name"],
                  "input": content}
        try:
            answer, usage = self.ask(model, system, json.dumps(content), tool)
        except Exception as error:
            self._calls.append({**record, "answer": None, "usage": {}, "cost_eur": 0.0, "error": repr(error)[:300]})
            raise
        cost = call_cost(model, usage)
        self.store["spent"][self.month] = self._spent() + cost
        self._calls.append({**record, "answer": answer, "usage": usage, "cost_eur": cost})
        return answer, cost

    def save(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        if self._calls:
            with open(self.folder / "calls.jsonl", "a") as ledger:
                for call in self._calls:
                    ledger.write(json.dumps(call) + "\n")
            self._calls = []
        (self.folder / "decisions.json").write_text(json.dumps(self.store, indent=1) + "\n")

    def summary(self) -> dict:
        return {"cost_month_eur": self._spent(), "cost_total_eur": sum(self.store["spent"].values()),
                "monthly_budget_eur": self.config.monthly_budget_eur, "prompt_version": self.config.prompt_version,
                "models": {"regime analyst": self.config.analyst_model, "strategist": self.config.strategist_model}}
