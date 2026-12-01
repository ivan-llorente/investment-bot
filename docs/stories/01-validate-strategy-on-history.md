# Story 1 — Validate a strategy on history, net of costs

**Status:** refined, ready to implement.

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

### Rule 3b — The strategy must respect the live loss limit on history

The live test stops for review at a 10% loss, so a strategy whose history already shows a larger fall would hit that limit as a matter of course and the review would tell nothing. Trades are sized with the risk rules of the design: at most 1% of capital at risk per trade, with a volatility target.

- **Scenario: profitable but beyond the live limit.** Given a strategy that earns 15% on the unseen period with a maximum drawdown of 12%, when the report is shown, then the strategy does not pass because the drawdown exceeds 10%.
- **Scenario: within the limit.** Given a strategy that earns 8% on the unseen period with a maximum drawdown of 7% and 40 trades, when the report is shown, then the strategy passes.
- **Scenario: each trade risks at most 1%.** Given a capital of EUR 100 and a stop 5% away from the entry, when the position is sized, then the position is EUR 20, so that hitting the stop loses EUR 1.

### Rule 4 — The report answers the decision in one look

- **Scenario: a passing strategy.** Given a strategy that makes a net profit on the unseen period with enough trades, when Ivan opens the report, then he sees the verdict, the net profit, the maximum drawdown, the number of trades, the trades per month, the total costs paid and the period used, for BTC and ETH separately.
- **Scenario: trades per month warns about the live test.** Given a strategy that trades twice a month, when Ivan reads the report, then he can see that a few weeks with EUR 100 will produce too few trades to judge the edge.

### Rule 5 — The same inputs always give the same result

- **Scenario: re-running gives the same answer.** Given the same data, strategy and settings, when the validation is run twice, then both reports are identical, and the report records which data, strategy version and settings produced it.

## Decisions

Ivan accepted the recommendations on 2026-12-01.

1. **Timeframe:** daily first; intraday comes as a later story.
2. **Meaningful result:** at least 30 trades in the unseen period; fewer makes the verdict "inconclusive".
3. **Drawdown limit:** a strategy fails if its maximum drawdown on the unseen period exceeds 10%, the same loss that stops the live test for review. Corrected on 2026-12-01: the first proposal (25%) came from diversified trend-following portfolios and contradicted the project's own guardrail and risk rules.
4. **History:** all available history, as long as it includes at least one bull and one bear market.
