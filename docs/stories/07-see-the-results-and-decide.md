# Story 7 — See the period's results and decide

**Status:** partly built (2026-12-02): period results (week, month, year or free dates) net of costs, the download of every closed trade as a spreadsheet, and a workbook for the income tax return, in the app's Results tab. Recording Ivan's decision needs the passkey of story 5, because it writes. The periods and the spreadsheet are Claude's proposal until Ivan answers.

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

## The record for the tax return (researched 2026-12-02, Ivan asked to make the formats easy to produce)

What was found (sources below; not tax advice, to confirm with a tax adviser):

- **Where it goes.** Gains and losses on derivatives, CFDs and perpetual futures are capital gains and losses in the savings base of the income tax (IRPF). They are declared in Renta Web's section for "other assets", box 1626. Crypto sold for euros goes elsewhere (its own section), but the bot does not sell crypto: it trades perpetual futures.
- **How each one is valued.** Each is the transmission value minus the acquisition value.
- **What Hacienda already sees.** Crypto platforms report their users' balances and operations (forms 172 and 173, and the EU's DAC8 rules from 2026). So the record should match what Kraken reports.

What the app produces (`/api/tax/<year>.xlsx`, button in Results):

- **Summary:** the year, the mode (simulation or real), trades closed, total gains, total losses and the net result, with where it goes in Renta Web.
- **Trades:** for each closed trade:
  - the acquisition and transmission dates and values in euros, with the fees shared between entry and exit; for a short, the sale is the entry and the buy-back the exit;
  - the funding in its own column, for the adviser to decide its treatment;
  - the result.
- **Notes:** what the workbook is and is not.

**Still to do with real money (story 6):**

- **Euros:** convert each dollar amount to euros at the exchange rate of its day.
- **Real figures:** take fees and funding from Kraken's own statements rather than from the simulation.

Sources: [Taxdown, CFDs in the tax return](https://taxdown.es/blog/cfds-que-son-declaracion-renta), [AFCripto, declaring crypto 2025/2026](https://afcripto.com/guia-completa-declarar-criptomonedas-renta-2025/), [Mariano Sevilla, box 1626 and crypto](https://marianosevilla.com/perdidas-patrimoniales-criptomonedas), [Agencia Tributaria, gains in the savings base](https://sede.agenciatributaria.gob.es/Sede/ayuda/manuales-videos-folletos/manuales-practicos/irpf-2024/c11-ganancias-perdidas-patrimoniales/declaracion-tributacion-ganancias-perdidas-patrimoniales/ganancias-perdidas-patrimoniales-que-integran-imponible.html), [El Cronista, forms 172, 173 and 721](https://www.cronista.com/espana/economia-finanzas/confirmado-hacienda-multara-con-hasta-20000-a-todas-las-personas-que-tengan-criptomonedas-y-no-cumplan-esta-condicion).
