# Where the maximum drawdown comes from (story 2, 2026-12-02)

Question: why does no computed value bring the drawdown under the 10% limit? Reproduce with `PYTHONPATH=src python analysis/diagnose_drawdown.py [baseline|regime]`.

## Baseline: worst unseen path

The 21.7% drawdown runs from 2024-03-14 to 2024-11-05 (236 days): the months after the March 2024 high, when crypto moved sideways. It is a slow bleed, not an accident.

| Cut | Contribution to the fall (sum of daily returns) |
| --- | --- |
| By market | AAVE −5.5%, NEAR −5.0%, BTC −3.7%, XRP −3.3%, XLM −2.6%, LINK −2.5%, SOL −2.3%, PAXG +0.8% |
| By side | longs −14.9%, shorts −9.3% |
| By exit | trend signal ends −16.7%, stop −7.2%, time exit −0.2% |

- **No single market or trade explains it.** All seven crypto markets lose a little, and the largest single loss is about EUR 1.6 on EUR 100. The seven crypto markets moved together (mean pairwise correlation of daily returns in 2024: 0.51, from 0.32 to 0.75).
- **Stops work as designed.** A stopped loss is a median 1.04 times the planned risk (90th percentile 1.25). Gaps, slippage and liquidations are not the cause.
- **Concentration is moderate.** In the window, on average about 3 positions are open, with 1.7% of equity at risk to their stops (at most 5.3%).
- **What loses is whipsaw.** Most of the fall comes from trades that close because the horizons stop agreeing: the trend starts, the bot enters, the trend fades, the bot leaves at a loss. This is what the design document says about trend following: long drawdowns of up to 25%, losses in sideways markets, and a Sharpe that relies on diversifying across many markets.
- **Shorts lose money in most years.** In the main variant, shorts made money only in 2022 and 2026. Across the full history, longs made about EUR +98 and shorts about EUR −13.

Over the full history, every baseline variant has its deepest drawdown in the 2022 bear market and the 2023 recovery (between 15.1% and 29.1%, from 2021-09 or 2022-06 to 2023-06 or 2023-10).

## With the regime filter

The worst path moves to 2021-09-08 to 2023-10-16 (24.6%). SOL alone accounts for −11.9%, and the losses come from stops (−20.3%). The efficiency-ratio filter removes trades in clean trends as well. For example, in 2022 the baseline's shorts made EUR +4.4, and with the filter they lose EUR −5.0. It cuts profit without targeting the sideways months.

## Gaps against the design document

- **The design document's portfolio risk control is only half implemented.** The document controls risk at portfolio level, with a portfolio volatility target and a limit on exposure to BTC shared by all layers. Story 1 implemented the volatility target and gross exposure (2×), but not the limit on exposure to BTC. That limit is the design document's own answer to seven markets that move together.
- **Carry is missing** (already noted in story 1).
- **The universe is crypto only**, which is a recorded deviation from the design document's diversified baseline. The design document says the trend-following Sharpe relies on many markets. With seven correlated crypto markets and PAXG, the 10% limit asks more of the strategy than the evidence the design document cites supports.
