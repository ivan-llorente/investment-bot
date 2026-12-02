# Story 4 — Be told what the bot does

**Status:** built (2026-12-02) with Claude's proposed answers below; Ivan can change them in `config/simulation.json` (`alerts`).

As Ivan, I want an alert for every entry, exit and stop, and a regular sign of life, so that I know what happens without watching and a silent bot never looks like a quiet market.

The design document describes a normal day: a summary in the morning, alerts for entries, exits and vetoes during the day, and an alert when something goes wrong; Ivan only opens the results page when something does not add up. Story 3 already sends the warnings for stale data, a silent service (the dead man's switch), a replay that does not match and a divergence from the backtest. This story adds what the bot does with positions, and the daily summary. Messages go to Ivan's phone through Telegram, as decided in story 3.

## Rules and scenarios

### Rule 1 — Every entry, exit and stop reaches Ivan once, with its reason

- **Scenario: an entry.** Given configuration A enters long in SOL at 12:00 after a pullback, when the service runs, then Ivan receives one message: the configuration, the market, the side, the price, the size in euros, the stop, what set the size and what each specialist said.
- **Scenario: a stop.** Given the stop of that position is hit, when the service runs, then Ivan receives one message with the exit price, the result in euros and percent, and that it was the stop.
- **Scenario: an exit because the trend ended.** Given the trend horizons stop agreeing, when the position is closed, then the message says that the trend ended, with the result.
- **Scenario: nothing is told twice.** Given the service restarts and replays the same period, when it runs again, then no entry or exit already told is sent again.

### Rule 2 — A veto is told, because a trade not taken is also a decision

- **Scenario: a veto.** Given configuration B's BTC regime vetoes a short in XRP that configuration A takes, when the service runs, then Ivan is told that B did not take it and why.
- **Scenario: a size cut.** Given open interest halves the size of an entry, when the entry is told, then the message says the size was halved and why.

### Rule 3 — A daily summary says the bot is alive even when nothing happened

- **Scenario: a day with trades.** Given it is 08:00 in Madrid, when the summary is sent, then Ivan sees, for each configuration, yesterday's result, the result since the start, the drawdown, the open positions and how it compares with the backtest.
- **Scenario: a quiet day.** Given no trade happened yesterday, when the summary is sent, then it still arrives and says so, so that a quiet market never looks like a stopped bot.

### Rule 4 — Messages are short enough to read on a lock screen

- **Scenario: several trades at once.** Given five configurations enter at the same 4-hour close, when the service runs, then Ivan receives one message that lists them, not five separate ones.

## Answers in use (Claude's proposal, 2026-12-02)

Ivan asked to go on without answering, so the proposals stand until he changes them:

1. **During the day,** only configuration A, the candidate for real money: about 5 messages a week instead of 25. The others are in the summary.
2. **The daily summary** arrives at 08:00 Madrid time, on the first run after that hour.
3. **Vetoes** go in the daily summary, not during the day.

Built in `src/investment_bot/alerts.py`. The service compares each run with the previous one, so an entry, exit or stop is told once even after a restart. A veto is told in the next morning's summary.
