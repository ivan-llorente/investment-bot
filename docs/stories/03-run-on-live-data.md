# Story 3 — Run the strategy in simulation on live data

**Status:** refined, waiting for Ivan's review (2026-12-02).

As Ivan, I want the strategy to trade on live market data without real money, and to compare its results with the backtest, so that I know whether the backtest was realistic. If market data stops arriving or goes stale, no new position is opened and I am told.

**What is simulated.** Two configurations run side by side on the same live data, with the same rules as the backtest in story 2:

- **Configuration A:** the pullback trigger on 4-hour candles with the ATR stop, plus open interest.
- **Configuration B:** configuration A plus the BTC bull/bear regime.

Next to them runs the same strategy without any computed value (the pullback trigger only). This is the counterfactual the story map asks for: every decision records what would have happened without the specialists. The strategy parameters are the variant the cross-validation chose most often in story 2; they are frozen for the whole simulation.

## Rules and scenarios

### Rule 1 — The bot decides only with what it could have known at that moment

- **Scenario: a decision waits for the candle to close.** Given that the 4-hour candle of 08:00 to 12:00 UTC is still open at 11:30, when the bot runs, then it takes no decision on that candle; it decides once the candle has closed at 12:00.
- **Scenario: the daily setup uses the closed day.** Given that today's daily candle is still open, when the bot arms or disarms a setup, then it uses yesterday's close, as the backtest does.

### Rule 2 — Simulated trades are filled as Kraken would fill them

- **Scenario: an entry is filled at the next open.** Given a pullback trigger on the candle that closes at 12:00, when the bot enters, then the simulated fill is the price at 12:00 on Kraken plus the slippage assumption, and the taker fee is charged.
- **Scenario: funding is the funding Kraken really charged.** Given a long position held while Kraken's hourly funding is positive, when the position is closed, then the simulated result subtracts the funding Kraken actually published for those hours, not an estimate.
- **Scenario: the slippage assumption is checked.** Given an entry at 12:00, when it is simulated, then the record also keeps Kraken's best bid and ask at that moment, so that the 0.10% slippage assumption can be compared with the real spread.
- **Scenario: an order below Kraken's minimum is flagged.** Given a simulated capital of EUR 100 and a position of EUR 2.20 in BTC, when the entry is simulated, then the trade is recorded and marked "below Kraken's minimum order", so that the problem for live trading is measured, not hidden.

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

- **Scenario: no keys, no orders.** Given the simulation is running, when it decides to enter, then no order is sent to Kraken, and the simulation holds no API key that can trade.

## Decisions taken from the design document and earlier stories

- **Shadow mode on live public data, not Kraken's demo environment.** The story map lists both. Shadow mode uses the same engine as the backtest, so rule 5's replay check is possible, and it needs no account. Whether Kraken's demo environment still exists is uncertain (story map assumption).
- **It runs in GitHub Actions every hour**, like the downloads. Ivan prefers not to depend on his computer, and the strategy only decides every 4 hours.
- **Frozen parameters.** Changing them during the simulation would make it one more trial on data already seen.

## Questions for Ivan

1. **How long should the simulation run before you decide on real money?** A period of time (for example three months), a number of trades (for example 30), or both, whichever comes later?
2. **How do you want to be told when data is stale or the bot is silent?** Email, a message on your phone, or something else you already look at? (Story 4 builds the full alerts; this story needs only these two warnings.)
3. **Where do you want to see the simulation's results?** A page you open from the phone, or a file in the repo you read with me?
4. **What capital should the simulation assume?** EUR 100, as in the live story (most positions would be below Kraken's minimum, which the simulation would measure), or a larger amount so that every trade could really be placed?
