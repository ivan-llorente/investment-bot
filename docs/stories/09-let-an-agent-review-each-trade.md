# Story 9 — Let an AI agent review each trade, in shadow mode

**Status:** built (2026-12-03) with TDD; Ivan accepted Claude's proposals to the open questions. Waiting for the server and the Anthropic API key.

As Ivan, I want an AI agent to review every trade configuration A prepares, with all the computed values, and propose how much of it to take (from 0 to 1) or to veto it, running next to A without changing A's decisions, so that I measure on live data, decision by decision, whether the AI improves the result after its own costs.

This is the first slice of the design document's agentic strategy. The design document says the AI acts as a bounded multiplier on the engine's signals (an exposure from 0 to 1, or a veto), that every decision keeps what would have happened with and without it, and that it starts with one level and two agents, adding more only when the comparison shows they help. Configuration A trades on daily setups held for days, which is the design's swing level. Ivan asked for experimentation on 2026-12-03.

## Rules and scenarios

### Rule 1 — The agent reviews every trade A prepares, before A could enter it

- **Scenario: a new setup.** Given the daily close leaves a long setup in SOL for configuration A, when the service runs, then the agent receives a snapshot of that market with every computed value the bot has (trend horizons, regime, funding, open interest, VIX, BTC bull or bear market, RSI, volume, what A's rules already decided) and answers with a multiplier from 0 to 1 or a veto, its reasons, how confident it is, and what would prove it wrong.
- **Scenario: the answer is ready before the entry.** Given the 4-hour pullback for that setup comes the next day, when A enters, then the agent's answer already exists and applies to that entry.
- **Scenario: impossible data.** Given the open interest of a market reads zero, when the agent reviews the setup, then it reports an anomaly instead of an opinion, and Ivan is told.

### Rule 2 — Shadow mode: A never changes; "A with agent" is a separate simulated configuration

- **Scenario: a reduced trade.** Given the agent answers 0.5 for SOL, when A enters, then "A with agent" enters the same trade with half the size; A keeps its full size.
- **Scenario: a veto.** Given the agent vetoes a short in XRP, when A enters it, then "A with agent" does not, and the trade not taken is followed until A closes it, so that Ivan sees what the veto saved or cost.

### Rule 3 — The AI can only reduce, never enlarge

- **Scenario: an answer above 1.** Given the agent answers 1.4, when the answer is applied, then it counts as 1 and is recorded as out of range.
- **Scenario: two analysts agree.** Given both agents lean long, when the multiplier is set, then agreement does not raise the size above what A's rules give, because they read the same data and their agreement is not independent confirmation.

### Rule 4 — Every call to the AI is recorded, so any decision can be explained and rebuilt

- **Scenario: Ivan asks why.** Given "A with agent" halved a trade, when Ivan opens it in the web app, then he sees what the agent saw, what each agent said, the model, the prompt version and what the call cost.
- **Scenario: a replay.** Given the service restarts and replays from the start day, when it reaches a decision already taken, then it reuses the stored answer and does not call the AI again, so the replay matches what happened.

### Rule 5 — The agent's identity is frozen

- **Scenario: a change of prompt.** Given Ivan changes the agent's prompt or model, when the service starts, then it is a new configuration whose measurement starts from zero, next to the old one if he keeps it.

### Rule 6 — If the agent does not answer, "A with agent" does not open new risk

- **Scenario: the AI provider is down.** Given the agent has not answered when A enters, when the entry is simulated, then "A with agent" does not enter, the decision is recorded as "no answer" (not as a veto, so it does not count for or against the agent) and Ivan is told.
- **Scenario: the cost budget is spent.** Given the month's budget for AI calls is spent, when a new setup appears, then the agent is not called, the decision is recorded as "no answer" and Ivan is told once.

### Rule 7 — Ivan sees whether the agent adds value, net of its costs

- **Scenario: the daily summary.** Given it is 08:00 in Madrid, when the summary arrives, then it shows "A with agent" next to A: the result of each, the difference, the cost of the AI calls, and the agent's vetoes and cuts of the day.
- **Scenario: decision by decision.** Given 40 decisions taken, when Ivan opens the results, then he sees for each decision the result with and without the agent, the total difference after the AI's cost, and whether the agent's confidence matched what happened.

## Open questions for Ivan (with Claude's proposal)

1. **Which two agents.** Proposal: a regime analyst (what kind of market it is) and a strategist that reads every computed value plus the regime opinion and sets the multiplier. The alternative is one analyst per family of data, which means more calls and agents to measure before knowing whether any of them helps.
2. **Which AI provider.** Proposal: Claude through the Anthropic API, a medium model for the analyst and the best one for the strategist, as the design document assigns models by role. Ivan needs an API key for the server. With about 5 to 10 setups a week, the cost should be a few euros a month; proposed budget: EUR 10 a month.
3. **When there is no answer.** Proposal: no entry for "A with agent" (Rule 6), following the design document's rule that without a valid mandate the engine can only reduce. The alternative is to take the trade as A does.
4. **When to judge the agent.** The design document warns that proving a gain with statistical significance takes years, so it measures decision by decision. Proposal: a first look at 40 decisions (roughly two months at A's pace), and remove the agent if after costs it does not improve A by then; it is kept only while the comparison favours it.

## Left out of this slice

- The offline evaluation with anonymised snapshots and the test of whether the AI guesses the date of a snapshot: needed only to backtest the agent on history. This slice measures only on live data, which the AI cannot remember.
- Mandates for the position level, the position monitor, the weekly reviewer, approvals and chat: later slices, each added only if the comparison shows it helps.
- Postgres and Langfuse: the calls are kept append-only next to the service's state, like everything else so far; they move when the volume asks for it.

## How it is built (2026-12-03)

- `src/investment_bot/agents.py`: the snapshot of computed values, the two roles (regime analyst on `claude-sonnet-5-5`, strategist on `claude-opus-5-5`), their prompts (version `2026-12-03.1`), the call to the Anthropic API with a forced tool so the answer is structured, the call ledger and the stored decisions.
- The agent is one more opinion in the review of "A with agent", so the existing engine applies it: the size is multiplied by it, and 0 is a veto. A setup is reviewed once while it waits for its trigger; the close before the start day is reviewed too, because its setup can enter on the start day.
- State per configuration in `state/agents/<name>/`: `calls.jsonl` (every call: what it saw, model, prompt version, raw answer, tokens, cost; append-only) and `decisions.json` (answers by setup, unanswered days, spend by month).
- The comparison is per trade of A: the result with the agent (0 when it vetoed or did not answer) minus the result without it, net of trading costs, and the AI's cost taken off the total. It is in the morning summary and in the web app's results.
- Measured on real history, a snapshot is about 900 input tokens per role, so a review costs roughly EUR 0.015: the EUR 10 budget covers several hundred reviews a month.
- The live service downloads VIX and VIX3M (Cboe) and the S&P 500 (FRED) itself, the same sources and calculation as the backtest (`src/investment_bot/live_macro.py`), at most every six hours, keeping the last good copy. The snapshot says the day of the last cross-market value, because the US series stop on weekends and holidays; a series more than four days old is reported once by Telegram.
- Found on the way: a 60-day window without any movement made the BTC and S&P 500 correlation raise an error, which would have stopped the service. That day now stays unknown.
