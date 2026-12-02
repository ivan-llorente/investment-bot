# Story 7 — See the period's results and decide

**Status:** partly built (2026-12-02): period results (week, month, year or free dates) net of costs, and the download of every closed trade as a spreadsheet, in the app's Results tab. Recording Ivan's decision needs the passkey of story 5, because it writes. The periods and the spreadsheet are Claude's proposal until Ivan answers.

As Ivan, I want to see positions, every trade and the results of any period net of costs, so that I decide whether to continue, adjust or retire the strategy. Every trade is kept as the basis for the tax declaration.

The web app of story 8 already shows the summary, every decision and the charts. This story adds periods, the decision itself and the record for taxes.

## Rules and scenarios

### Rule 1 — Any period's result, net of every cost

- **Scenario: a month.** Given Ivan picks November, when he opens the results, then he sees for each configuration the result in euros and percent, the drawdown, the number of trades and the share that won, and the fees, slippage and funding paid, next to what the backtest gave for a month.
- **Scenario: simulation and real apart.** Given A traded in simulation and then with real money, when Ivan looks at a period, then the two are never mixed.

### Rule 2 — The decision is recorded with its reasons

- **Scenario: continue, adjust or retire.** Given Ivan reviews a period, when he decides, then the decision, its date and its reasons are kept. An adjustment is made in development, outside the product (story map decision), and counts as a new trial in the backtest.

### Rule 3 — Every real trade is kept for taxes

- **Scenario: the year's record.** Given the year has ended, when Ivan asks for it, then he gets every real trade with its dates, market, side, size, prices, fees and funding, and the result in euros, in a file his tax adviser can use.
- **Scenario: nothing is lost.** Given a trade was closed, when anything changes later (a restart, a new version), then its record does not change.

## Questions for Ivan

1. **Which periods do you want to look at?** Week, month and year, or also a free range?
2. **For taxes: who prepares your declaration, and in what form do they want the trades?** A spreadsheet with one row per trade is the proposal. Kraken's own statements remain the official source.
