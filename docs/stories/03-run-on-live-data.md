# Story 3 — Run the strategy in simulation on live data

**Status:** built (2026-12-02); waiting for the server to start. The Kraken minimum order flag (rule 2) uses Kraken's contract specifications, downloaded with the market history (`data/kraken_raw/instruments.json`): a size below one step of the contract's size precision (0.0001 BTC, 0.01 SOL, 1 XRP…) is marked on the trade and in the app. How to deploy: `docs/deploy.md`.

As Ivan, I want the strategy to trade on live market data without real money, and to compare its results with the backtest, so that I know whether the backtest was realistic. If market data stops arriving or goes stale, no new position is opened and I am told.

**How it runs (decided by Ivan, 2026-12-02).** The simulation is done by the same service that will later trade with real money, with one switch: in simulation mode orders are filled inside the service and never reach Kraken; in real mode they go to the exchange. The service runs on the small always-on server (VPS) that the design document plans for live trading, not on Ivan's computer. It uses the strategy engine of stories 1 and 2, extended to live data, so the backtest and the simulation run the same code. Sending real orders (NautilusTrader or a direct connection to Kraken) comes with story 6. This story builds the thinnest version of that service: live data, decisions when each candle closes, saved state and simulated fills. No web page or AI agents yet.

**What is simulated.** Ivan asked for the pullback trigger on 1-hour candles, to trade more often. The backtest at the new risk shows that on 1-hour candles the strategy is clearly worse and does not pass, and that it trades only about 40% more often (story 2). So the simulation runs the 1-hour configuration next to the 4-hour ones, on the same live data, and Ivan decides with live results too. The configurations (`config/simulation.json`), with the parameters the cross-validation chose most often, frozen for the whole simulation:

- **A:** pullback on 4-hour candles with the ATR stop, plus open interest.
- **B:** A plus the BTC bull/bear regime.
- **C:** pullback on 1-hour candles with the ATR stop, plus open interest.
- **A and C without specialists:** the counterfactual the story map asks for; every decision can be compared with what would have happened without the computed values.

Risk follows Ivan's decision of the same day: a 20% live loss limit and a 10% annual volatility target. The simulated capital is EUR 1,000.

## Rules and scenarios

### Rule 1 — The bot decides only with what it could have known at that moment

- **Scenario: a decision waits for the candle to close.** Given that the 4-hour candle of 08:00 to 12:00 UTC is still open at 11:30, when the bot runs, then it takes no decision on that candle; it decides once the candle has closed at 12:00.
- **Scenario: the daily setup uses the closed day.** Given that today's daily candle is still open, when the bot arms or disarms a setup, then it uses yesterday's close, as the backtest does.

### Rule 2 — Simulated trades are filled as Kraken would fill them

- **Scenario: an entry is filled at the next open.** Given a pullback trigger on the candle that closes at 12:00, when the bot enters, then the simulated fill is the price at 12:00 on Kraken plus the slippage assumption, and the taker fee is charged.
- **Scenario: funding is the funding Kraken really charged.** Given a long position held while Kraken's hourly funding is positive, when the position is closed, then the simulated result subtracts the funding Kraken actually published for those hours, not an estimate.
- **Scenario: the slippage assumption is checked.** Given an entry at 12:00, when it is simulated, then the record also keeps Kraken's best bid and ask at that moment, so that the 0.10% slippage assumption can be compared with the real spread.
- **Scenario: an order below Kraken's minimum is flagged.** Given a simulated capital of EUR 1,000 and a position in a market whose size is below Kraken's minimum order, when the entry is simulated, then the trade is recorded and marked "below Kraken's minimum order", so that the problem for live trading is measured, not hidden.

### Rule 3 — Without fresh data, no new position is opened, and Ivan is told

- **Scenario: market data stops arriving.** Given that the last 4-hour candle received for SOL is older than one candle period, when the bot runs, then it opens no new position in SOL, keeps managing the stops of open positions with the data it has, and tells Ivan which market is stale and since when.
- **Scenario: the bot itself stops running.** Given that the bot has not run for more than two hours, when Ivan looks, then he can tell that the bot is silent, so that silence never looks like a quiet market.
- **Scenario: data comes back.** Given that SOL's data was stale and is fresh again, when the bot runs, then it opens positions again and tells Ivan that SOL is back.

### Rule 4 — Every decision can be explained afterwards

- **Scenario: a trade keeps its reasons.** Given an entry in NEAR, when Ivan looks at it later, then he sees the setup (the trend horizons), the trigger candle, each specialist's opinion with its values, the size and why it had that size (risk, volatility target, exposure), and what the counterfactual without specialists did.
- **Scenario: a trade not taken is recorded too.** Given a setup vetoed by the BTC regime in configuration B, when Ivan looks at the day, then he sees the veto and its reason, and what configuration A did instead.

### Rule 5 — The simulation is compared with what the backtest expected

- **Scenario: the simulation behaves like the backtest.** Given three months of simulation, when Ivan opens the comparison, then he sees, for each configuration, the trades per month, the average size, the costs per trade, the return and the drawdown, next to the range the backtest gave for a period of the same length.
- **Scenario: the simulation diverges.** Given a simulated drawdown deeper than the worst three-month drawdown in the backtest, when the comparison is updated, then it marks the divergence and Ivan is told.
- **Scenario: replaying the live period gives the same trades.** Given the live period's data, when the backtest engine replays it, then it produces the same trades as the simulation; any difference is a bug in one of them and is reported.

### Rule 6 — Nothing touches real money

- **Scenario: no keys, no orders.** Given the service is in simulation mode, when it decides to enter, then no order is sent to Kraken, and the service holds no API key that can trade.
- **Scenario: the mode is visible.** Given the service is running, when Ivan looks at its state or at any trade, then he sees that it is in simulation mode.

### Rule 7 — The service survives a restart

- **Scenario: the server restarts with positions open.** Given the service has two simulated positions open and the server restarts, when the service starts again, then it continues with the same positions, stops and armed setups, and decides on the candles that closed while it was down, without opening a position twice.

## Decisions taken from the design document and earlier stories

- **Simulation inside the service on live public data, not Kraken's demo environment.** The story map lists both. Simulating inside the service uses the same engine as the backtest, so rule 5's replay check is possible, and it needs no account. Whether Kraken's demo environment still exists is uncertain (story map assumption).
- **One service for simulation and real trading, on the VPS** (Ivan, 2026-12-02). GitHub Actions was proposed first and rejected: it would validate the strategy but not the service that will trade, it cannot give the fixed IP that story 6 needs, and it deviated from the design document. The design document says everything starts locally; Ivan prefers not to depend on his computer, so the VPS planned for live trading comes forward to this story.
- **Frozen parameters.** Changing them during the simulation would make it one more trial on data already seen.

## Ivan's answers (2026-12-02)

- **Warnings** (stale data, silent service, divergence): a message on his phone.
- **Results:** a page he opens from his phone, updated by the service, with the comparison against the backtest.
- **Simulated capital:** EUR 1,000. Orders below Kraken's minimum are still flagged (rule 2).
- **Duration:** Ivan wants something faster than three months, so the trigger moves to 1-hour candles to trade more often. Claude's proposal, for Ivan to confirm when he reviews the first results: the decision on real money can be taken after at least four weeks and 20 trades per configuration without a divergence from the backtest or a failure of the service; the simulation keeps running after that to gather evidence of edge on new data.
- **Risk:** the live loss limit goes from 10% to 20%, and the volatility target from 5% to 10% (Ivan, 2026-12-02).

## What Ivan has to set up

- **The server (VPS):** an account with a provider and a small server in the region of Kraken's engine, as the design document says. Claude prepares everything else.
- **Tailscale** on the server and on his phone, so the results page opens only from his devices.
- **A Telegram bot** for the phone messages: created with Telegram's BotFather in a minute; its token and his chat id go into the server's secrets.
- **A dead man's switch** (for example healthchecks.io, free): the service checks in every hour, and if it stops checking in, the switch sends the "the bot is silent" message. A stopped service cannot warn about itself.

