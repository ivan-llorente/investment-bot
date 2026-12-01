# Story 1 — Validate a strategy on history, net of costs

**Status:** refining (example mapping draft, pending Ivan's review).

As Ivan, I want to see whether the baseline strategy would have made a net profit on BTC and ETH futures on Kraken, judged on data that was not used to tune it, so that I decide whether it deserves a simulation.

The baseline strategy follows the market's direction: it goes long when prices have been rising over several horizons, short when they have been falling, and stays out when the signals disagree. Position size adapts to volatility so that each trade risks a similar amount.

## Rules and scenarios

### Rule 1 — Every trade pays what Kraken would really charge

- **Scenario: a strategy that wins before costs but loses after them fails.** Given a strategy that earns 4% before costs on the unseen period, when its trading fees, slippage and funding add up to 6%, then the result is a 2% loss and the strategy does not pass.
- **Scenario: holding a position over time pays funding.** Given a long position held for 10 days while the funding rate is positive, when the result is calculated, then the funding paid over those 10 days is subtracted from the profit.

### Rule 2 — The strategy is judged only on data it never saw

- **Scenario: a strategy tuned to the past is caught.** Given a strategy that earns 30% on the period used to tune it, when it loses 5% on the later period it never saw, then the strategy does not pass and the report says it fits the past only.
- **Scenario: the verdict comes from the unseen period.** Given a strategy that earns 12% on the tuning period and 6% on the unseen period, when the report is shown, then the verdict is based on the 6%.

### Rule 3 — A result needs enough trades to mean something

- **Scenario: too few trades is inconclusive.** Given a strategy that is profitable on the unseen period with only 3 trades, when the report is shown, then the verdict is "inconclusive", not "passes".

### Rule 4 — The report answers the decision in one look

- **Scenario: a passing strategy.** Given a strategy that makes a net profit on the unseen period with enough trades, when Ivan opens the report, then he sees the verdict, the net profit, the maximum drawdown, the number of trades, the trades per month, the total costs paid and the period used, for BTC and ETH separately.
- **Scenario: trades per month warns about the live test.** Given a strategy that trades twice a month, when Ivan reads the report, then he can see that a few weeks with EUR 100 will produce too few trades to judge the edge.

### Rule 5 — The same inputs always give the same result

- **Scenario: re-running gives the same answer.** Given the same data, strategy and settings, when the validation is run twice, then both reports are identical, and the report records which data, strategy version and settings produced it.

## Open questions

1. **Which timeframe first: daily or intraday?** Recommendation: daily. It has more evidence behind it and lower costs per trade; intraday comes as the next story.
2. **How many trades make a result meaningful?** Recommendation: at least 30 trades in the unseen period.
3. **Is there a maximum drawdown that makes a profitable strategy fail?** Recommendation: fail if the drawdown on the unseen period exceeds 25%, the order of magnitude documented for trend following.
4. **How much history?** Recommendation: all available history, as long as it includes at least one bull and one bear market.
