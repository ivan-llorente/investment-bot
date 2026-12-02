# Story 1 — Validate a strategy on history, net of costs

**Status:** implemented. Result: the baseline strategy **does not pass** (see `reports/story-1-validation.md`).

As Ivan, I want to see whether the baseline strategy would have made a net profit on Kraken perpetual futures for BTC, SOL, LINK, NEAR, XRP, XLM, AAVE and PAXG (gold), judged on data that was not used to tune it, so that I decide whether it deserves a simulation.

The baseline strategy is the one defined in the design document: multi-horizon trend following with volatility targeting. It goes long when prices have been rising over several horizons, short when they have been falling, and stays out when the signals disagree. Exits follow the design's trend layer: a stop behind the structure or at a multiple of the ATR, a trailing stop by ATR and a time exit, with no fixed partial take-profit, because the profit comes from a few long trends.

## Rules and scenarios

### Rule 1 — Every trade pays what Kraken would really charge

- **Scenario: a strategy that wins before costs but loses after them fails.** Given a strategy that earns 4% before costs on the unseen period, when its trading fees, slippage and funding add up to 6%, then the result is a 2% loss and the strategy does not pass.
- **Scenario: a position close to liquidation is closed as the exchange would.** Given a position whose loss reaches Kraken's liquidation level, when the history is replayed, then the position is closed at that level with its liquidation cost.
- **Scenario: holding a position over time pays funding.** Given a long position held for 10 days while the funding rate is positive, when the result is calculated, then the funding paid over those 10 days is subtracted from the profit.

### Rule 2 — The strategy is judged only on data it never saw

As the design document requires, the history is split many times into tuning and unseen periods (combinatorial cross-validation with purging and embargo), so the verdict does not depend on one lucky split.

- **Scenario: a strategy tuned to the past is caught.** Given a strategy that earns 30% on the period used to tune it, when it loses 5% on the later period it never saw, then the strategy does not pass and the report says it fits the past only.
- **Scenario: the verdict comes from the unseen period.** Given a strategy that earns 12% on the tuning period and 6% on the unseen period, when the report is shown, then the verdict is based on the 6%.

### Rule 3 — A result must be unlikely to be luck

As the design document requires, every report includes the Deflated Sharpe ratio and the probability of backtest overfitting (PBO).

- **Scenario: a profit that could be luck is inconclusive.** Given a strategy that is profitable on the unseen periods, when the Deflated Sharpe ratio gives less than 95% confidence that the result is not luck, then the verdict is "inconclusive", not "passes".
- **Scenario: a strategy chosen among many is penalised.** Given that ten variants of the strategy were tried, when the result of the best one is assessed, then the assessment accounts for the ten attempts, not only the winner.
- **Scenario: overfitting is likely.** Given a strategy whose probability of backtest overfitting is above 20%, when the report is shown, then the strategy does not pass.

### Rule 3b — The strategy must respect the live loss limit on history

The live test stops for review at a 10% loss, so a strategy whose history already shows a larger fall would hit that limit as a matter of course and the review would tell nothing. Trades are sized with the risk rules of the design: at most 1% of capital at risk per trade, with a volatility target.

- **Scenario: profitable but beyond the live limit.** Given a strategy that earns 15% on the unseen period with a maximum drawdown of 12%, when the report is shown, then the strategy does not pass because the drawdown exceeds 10%.
- **Scenario: within the limit.** Given a strategy that earns 8% on the unseen periods with a maximum drawdown of 7%, a Deflated Sharpe confidence of 97% and a probability of overfitting of 10%, when the report is shown, then the strategy passes.
- **Scenario: each trade risks at most 1%.** Given a capital of EUR 100 and a stop 5% away from the entry, when the position is sized, then the position is EUR 20, so that hitting the stop loses EUR 1.

### Rule 4 — The report answers the decision in one look

- **Scenario: a passing strategy.** Given a strategy that makes a net profit on the unseen period with enough trades, when Ivan opens the report, then he sees the verdict, the net profit, the maximum drawdown, the Deflated Sharpe ratio, the probability of overfitting, the number of trades, the trades per month, the total costs paid and the period used, for each market and for the whole portfolio.
- **Scenario: trades per month warns about the live test.** Given a strategy that trades twice a month, when Ivan reads the report, then he can see that a few weeks with EUR 100 will produce too few trades to judge the edge.

### Rule 5 — The same inputs always give the same result

- **Scenario: re-running gives the same answer.** Given the same data, strategy and settings, when the validation is run twice, then both reports are identical, and the report records which data, strategy version and settings produced it.

## Decisions

Ivan accepted the recommendations on 2026-12-01.

1. **Timeframe:** daily first; intraday comes as a later story.
2. **Meaningful result:** replaced on 2026-12-01 by the design document's requirement: Deflated Sharpe ratio with at least 95% confidence and probability of overfitting at most 20% (thresholds proposed by Claude; the document requires the measures but sets no thresholds).
3. **Drawdown limit:** a strategy fails if its maximum drawdown on the unseen period exceeds the live loss limit. Raised by Ivan on 2026-12-02 from 10% to 20%, to take more risk for more return; the volatility target went from 5% to 10% with it. Originally 10%, the same loss that stops the live test for review. Corrected on 2026-12-01: the first proposal (25%) came from diversified trend-following portfolios and contradicted the project's own guardrail and risk rules.
4. **History:** all available history, as long as it includes at least one bull and one bear market.
5. **Universe:** BTC, SOL, LINK, NEAR, XRP, XLM, AAVE and PAXG (gold), chosen by criteria fixed in advance and traded as one portfolio. Per-market results are shown for information only; removing a market later counts as an extra trial in the Deflated Sharpe and PBO.

## Decision on a question found while implementing

**Funding history is shorter than price history.** Kraken's public API returns hourly funding only from late November 2025, while daily prices start in 2022. Rule 1 requires funding costs over the whole period. Options: estimate the missing funding from the premium between the mark and spot prices (both available from Kraken's charts API), or apply the baseline rate the design document cites (about 0.01% every 8 hours) as a conservative estimate, marking those periods in the report.

**Decision (2026-12-02):** reconstruct the missing funding from the premium between the mark and spot prices. A constant 0.01% every 8 hours would understate costs in euphoric periods such as 2024, when funding ran far above that level, and would overstate the strategy's profit, against rule 1. The reconstruction is checked against the year of real funding available (from November 2025): if it deviates materially, the report flags it.

**Update (2026-12-02):** Ivan allows data from any available source, while Kraken remains the venue whose costs are simulated. So:

- **Funding before November 2025:** two candidates are compared against the year of real Kraken funding: the reconstruction from Kraken's mark/spot premium, and the real funding history of a larger venue (for example Binance's public data, available from 2019). The one that tracks Kraken's real funding more closely is used. This is a data-quality check, not a choice based on strategy results.
- **Longer price history:** daily prices from other venues can extend the history before 2022, so the validation covers more bull and bear cycles (2018, 2020–2021). Fees and slippage are always Kraken's.
- **Traceability:** every row keeps its source, and the report shows which periods use Kraken data and which use another venue's.

**Result (2026-12-02):** see `docs/analysis/funding-sources.md`. Binance's funding is used for BTC, SOL, LINK, NEAR, XRP, XLM and AAVE, and the mark/spot reconstruction for PAXG. History now starts in 2020 for most markets (Binance's archive), covering the 2020–2021 bull market, the 2022 bear market and the 2024 bull market.

## Implementation decisions (2026-12-02)

- **Engine (Ivan's choice):** the strategy's rules (signal, exits, sizing, costs) are plain domain code. Story 1 runs them with a simple, fast daily simulator, because the cross-validation runs the strategy many times. In story 2, NautilusTrader runs the same domain code on live data, and its results must match this backtest. This departs slightly from the letter of the design document, which has Nautilus running the backtest too.
- **Execution assumptions:** signals are computed on the daily close and executed at the next day's open as taker orders. A stop is filled at its level when the day's range reaches it, or at the open if the price gaps through it.
- **Kraken costs:** taker fee 0.05% per side, Kraken's lowest-volume tier for EEA derivatives clients. Slippage: 0.10% per fill for every market, a conservative assumption to be checked against real fills in story 2.
- **Liquidation:** positions use at most 2:1 leverage (the EU retail cap). A liquidated position is closed losing its whole margin, a conservative stand-in for Kraken's liquidation fee, whose EEA figure is not published per contract.
- **Time exit:** a position that has not gained at least one ATR after 20 trading days is closed ("the thesis is not progressing").
- **Volatility target:** new positions shrink when the portfolio's volatility over the last 60 trading days exceeds 5% a year. The 5% is fixed in advance from the 10% live loss limit (a trend portfolio's drawdowns commonly reach about twice its annual volatility); it is not tuned. It was missing from the first run and was added because rule 3b requires it.
- **Variants tried:** 12, every combination of two sets of trend horizons (1, 3 and 12 months; 2 weeks, 2 months and 6 months), three stop distances (2, 3 and 4 ATR) and two trailing distances (3 and 4 ATR). All 12 count as trials in the Deflated Sharpe and the PBO.

## Result (2026-12-02)

Report: `reports/story-1-validation.md` (and `.json`). Reproduce with `PYTHONPATH=src python -m investment_bot.report`.

**Verdict: does not pass.** On unseen data the portfolio makes a net profit of 88.6% over 2020–2026, but its worst drawdown on unseen data is 21.7% (limit 10%) and the probability of overfitting is 20.6% (limit 20%). The Deflated Sharpe confidence is 94.3%, just under the 95% required.

Findings to keep in mind:

- **The first run had no volatility target** (drawdown 38.7%, PBO 40.5%). Adding it, as rule 3b requires, roughly halved the drawdown. Further changes made after seeing results would be new trials and must be counted in the Deflated Sharpe and the PBO.
- **Trades per month:** about 15 for the whole portfolio (about 2 per market). A few weeks live with EUR 100 will not tell edge from luck, as the riskiest assumption of the story map warned.
- **Minimum order sizes:** with EUR 100, a large share of the trades would be smaller than Kraken's minimum order (for example 73 of 190 in BTC and 72 of 149 in NEAR). This matters for story 5 (live with EUR 100).
- **One liquidation:** an XRP short in January 2021 whose stop was farther away than the liquidation level after a volatility spike. The model treats each position as isolated margin at 2:1, which is conservative; Kraken's multi-collateral wallet is cross-margined.
- **Per-market figures** are given for information only (decision 5); the Deflated Sharpe and PBO are computed for the portfolio.
- **Difference with the design document:** its validation section describes the baseline as trend following *with carry* and volatility targeting. Story 1 was refined without carry; carry is not implemented.
