# Story 8 — Follow the bot in a web app

**Status:** built (2026-12-02), waiting for the server with story 3. The API is in `src/investment_bot/web.py`, the app in `web/`; both run in the same container as the service (`compose.yaml`).

As Ivan, I want a web app on my phone that shows the bot's state, every decision with its reasons, and the markets with the trades marked on their charts, so that I understand what the bot does and why without reading files or asking Claude.

**Where it comes from.** The design document describes a web app with seven screens: Status, Decisions, Market, Agents, Control, Approvals and Chat. The story map had settled for a minimal status page for the proof of concept and left the full web app for later. On 2026-12-02 Ivan asked for the full web app. Three of its screens show what already exists, so they make this story. The other four depend on things that are not built yet, so each goes with the story that builds what it shows:

| Screen | What Ivan sees | Where it goes |
| --- | --- | --- |
| **Status** | Capital, result and drawdown per configuration, open positions, risk used against the limit, and whether everything works | This story |
| **Decisions** | A timeline of every decision; each one opens to the data it saw, what each specialist said, what set the size and what the configuration without specialists did | This story |
| **Market** | Price charts with the indicators, the market regime and the entries and exits marked | This story |
| **Control** | Buttons to pause a configuration, lower the risk and the total stop | Story 5 (stop the bot) |
| **Agents** | Cost, latency, errors and real contribution of each AI agent | The slice that adds the AI agents |
| **Approvals** | Pending proposals with their reason and risk | The slice that adds approval mode |
| **Chat** | A read-only conversation that answers from the bot's record | The slice that adds the AI agents |

**How it is built (design document).** FastAPI and React, designed for the phone, with live updates (server-sent events). It is reachable only through Tailscale, on the same server as the service; it holds no exchange key, and nothing in this story changes what the bot does. It replaces story 3's minimal results page.

## Rules and scenarios

### Rule 1 — The status answers "is everything all right?" at a glance

- **Scenario: the first screen.** Given configuration A has a balance of EUR 1,043 and two trades in progress, when Ivan opens the app, then the first thing he sees is the balance, the gain since the start (+EUR 43, +4.3%) and the two trades with their current result.
- **Scenario: a normal day.** Given configurations A, B and C are running in simulation, when Ivan goes to the status, then he sees for each one the capital, the result since the start, the drawdown against the 20% limit, the open positions with their current result, and a band showing what the backtest gave for a period of the same length.
- **Scenario: something is wrong.** Given SOL's data stopped two hours ago, when Ivan opens the app, then the first thing he sees is that SOL is stale and since when.
- **Scenario: the app updates by itself.** Given the app is open on the phone, when the service finishes its hourly run, then the status changes without reloading.

### Rule 2 — Every decision can be opened and explained

- **Scenario: an entry.** Given configuration A entered long in NEAR, when Ivan opens that decision, then he sees the trend horizons that armed the setup, the 4-hour candle that triggered it, each specialist's opinion with its values, which rule set the size, the stop, and what "A without specialists" did at the same moment.
- **Scenario: a decision not taken.** Given configuration B vetoed a short in XRP, when Ivan looks at the timeline, then the veto is there with its reason, next to the trade A took.
- **Scenario: filtering.** Given many decisions, when Ivan picks a market or a configuration, then the timeline shows only those.

### Rule 3 — The market charts put each trade in its context

- **Scenario: a market chart.** Given Ivan opens SOL, when the chart loads, then he sees the price on the chosen timeframe (daily, 4 hours or 1 hour), the value zone the trigger uses, the BTC bull/bear regime as a background, and every entry, exit and stop of the chosen configuration marked on it.
- **Scenario: from a decision to the chart.** Given Ivan is reading a decision, when he taps "see on chart", then the chart opens on that market and moment.

### Rule 4 — Only Ivan can open it, and it cannot touch money

- **Scenario: from outside the private network.** Given someone who is not on Ivan's Tailscale network, when they try the app's address, then it does not answer.
- **Scenario: no exchange keys.** Given the app is running, when its configuration is inspected, then it holds no exchange key and has no action that changes the bot.

## Ivan's answers (2026-12-02)

- **The app opens on a summary of the operation:** the account balance, the gain or loss in euros and percent, and the trades in progress with their current result. The comparison with the backtest and the details are one tap away.
- **The market charts open on 4 hours,** with daily and 1 hour one tap away.
- **A mockup of the three screens comes first,** for Ivan to correct the layout before any code exists: https://claude.ai/artifact/1y14FPGFqhq4WLnRidShLS (sample data).

## How it was built

- **The service's state carries what the app shows:** vetoes (recorded on the day they start), the equity curve, the latest price of each market, positions still open with their current result, and for each market the candles of each timeframe with the value zone and the BTC regime. A configuration can name its counterfactual (for example "A without specialists"), and each decision says whether that one took the same trade.
- **The API is read only:** every route is a GET (a test checks it), it holds no key, and it tells the page through server-sent events when the service has written a new state.
- **The app follows the mockup:** it opens on the summary (balance, gain in euros and percent, today, drawdown against the 20% limit, trades in progress, last closed), with a stale market shown before anything else. The other screens are the decisions timeline, which can be filtered by market and can hide vetoes, and the market chart, drawn without a chart library.
- **Not yet checked on a real phone:** the layout follows the mockup. It is checked the first time Ivan opens it from the server.
