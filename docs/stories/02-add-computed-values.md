# Story 2 — Add the computed values, one family at a time, and measure each step

**Status:** refined (2026-12-02), in progress.

As Ivan, I want the computed values of the design document to review every trade the baseline proposes, added one family at a time, so that I see with the same validation as story 1 how much each family improves the result, if it improves it.

This is the design's agentic strategy built step by step, without the LLM yet: each family of computed values acts as a specialist whose opinion is a deterministic function (as the design says for the specialists' base score). The specialists can only reduce or veto a trade the baseline proposes, never create one, which is the role the design gives the AI (a bounded multiplier from 0 to 1, or a veto). The LLM comes afterwards, on top of these opinions, and is measured forward in shadow mode, because it remembers market history.

## Order of the families

Following the design document, from the data already downloaded to the data still to fetch:

1. **Regime from price:** Kaufman's efficiency ratio (clean trend or noise) and the short/long volatility ratio.
2. **Derivatives positioning:** funding z-score (euphoria or panic of leveraged traders).
3. **Open interest:** the open interest and price change quadrant (new longs, new shorts, squeezes).
4. **Cross-market:** BTC's beta and correlation with equities and the VIX/VIX3M ratio (global risk switch).
5. **On-chain:** stablecoin net flows to exchanges, when a usable source is available.

## Rules and scenarios

### Rule 1 — Each family is added on top of the previous ones and measured with story 1's validation

- **Scenario: the report shows the progression.** Given the baseline and the first two families, when the validation runs, then the report has one row per step (baseline, + regime, + funding) with net profit, maximum drawdown, Deflated Sharpe, PBO, trades per month and verdict on unseen data.
- **Scenario: a family that does not help is kept visible.** Given a family whose step makes the drawdown worse, when the report is shown, then that row stays in the report with its figures; nothing is hidden because it did not help.

### Rule 2 — Every variant ever tried counts

- **Scenario: trials accumulate.** Given 12 baseline variants, 24 variants with the regime family and 48 with the funding family, when the Deflated Sharpe of the funding step is computed, then it accounts for all 84 variants tried so far.

### Rule 3 — A specialist can only reduce or veto a trade the baseline proposes

- **Scenario: euphoria vetoes a long.** Given the baseline wants to go long on BTC, when BTC's funding is 2.8 standard deviations above its 90-day average, then the trade is not opened and the reason is recorded.
- **Scenario: noise vetoes an entry.** Given the baseline wants to go long on SOL, when SOL's efficiency ratio over 20 days is 0.15 (mostly noise), then the trade is not opened.
- **Scenario: no specialist creates a trade.** Given the baseline wants to stay out, when every specialist is favourable, then no trade is opened.

### Rule 4 — Every value only uses what was known at the time

- **Scenario: today's decision uses data up to today's close.** Given a decision at the close of 10 March, when the funding z-score is computed, then it uses funding up to 10 March and nothing later.

### Rule 5 — Every decision records each specialist's opinion

- **Scenario: the trade says why.** Given a trade opened with a 0.6 size multiplier, when Ivan looks at it, then he sees each specialist's opinion (value, threshold, verdict) that led to the multiplier.

## Progress

Report: `reports/story-2-computed-values.md` (and `.json`). Reproduce with `PYTHONPATH=src python -m investment_bot.report`.

**Steps 1 and 2 (2026-12-02).** Regime from price (efficiency ratio thresholds 0.25 and 0.35, size reduced when volatility expands) and funding z-score (veto at 2.0 or 2.5 standard deviations on the crowded side), both on top of the 12 baseline variants.

| Step | Net profit unseen | Max drawdown unseen | Deflated Sharpe | PBO | Trades per month |
| --- | --- | --- | --- | --- | --- |
| Baseline | 88.7% | 21.7% | 94.3% | 20.6% | 15.2 |
| + regime | 26.0% | 26.3% | 67.4% | 65.9% | 8.5 |
| + funding | 25.7% | 26.3% | 68.5% | 65.5% | 5.4 |
| + open interest | 29.9% | 25.3% | 71.6% | 61.9% | 5.4 |
| + cross-market | 30.3% | 25.3% | 69.3% | 62.3% | 5.4 |
| Baseline + funding only | 115.4% | 22.4% | 91.7% | 19.8% | 15.1 |
| Baseline + open interest only | 160.7% | 18.5% | 97.8% | 6.7% | 15.3 |
| Baseline + cross-market only | 86.6% | 19.8% | 85.9% | 21.8% | 15.2 |
| Baseline + BTC exposure limit | 77.0% | 21.2% | 82.6% | 13.1% | 15.0 |
| Baseline + open interest + BTC exposure limit | 117.9% | 17.7% | 93.3% | 11.9% | 15.1 |
| Baseline + entry trigger | 77.0% | 27.0% | 61.5% | 24.2% | 11.8 |
| Baseline + entry trigger + open interest | 137.9% | 27.2% | 74.7% | 16.7% | 11.8 |
| Baseline + pullback trigger (ATR stop) | 74.4% | 20.3% | 62.3% | 10.7% | 11.8 |
| Baseline + pullback trigger (ATR stop) + open interest | 134.5% | 17.9% | 81.2% | 4.8% | 11.8 |
| Baseline + breakout trigger (ATR stop) | 21.4% | 15.8% | 29.0% | 62.3% | 3.9 |

So far the regime filter removes many of the trades that carried the profit, and the funding veto adds little on top. These rows stay as they are; the next families are added on top and measured the same way.

Next: open interest (Kraken's own analytics) and cross-market values (VIX/VIX3M from Cboe, S&P 500 from FRED), which need new downloads.

**Steps 3 and 4 (2026-12-02).** Open interest from Kraken's analytics (daily, only from 2023-03-07; before that the specialist agrees because it has no data): price and open interest compared over 5 or 10 days, and the size halved when a long would enter on a short squeeze or a short on a long liquidation. Cross-market from Cboe (VIX and VIX3M) and FRED (S&P 500): no new longs when the VIX/VIX3M ratio is above 1.0 or 1.05 (stress curve). The 60-day BTC/S&P 500 correlation is computed and recorded in every opinion but does not act yet: no rule for it was fixed in advance.

Open interest and cross-market recover about 4 points of profit and 1 point of drawdown over the funding step, but every step remains far below the baseline. Trials counted for the Deflated Sharpe: 372.

**Data fix found on the way.** The download stores the candle of the download day, which has not closed yet. Including it moved the baseline from 88.6% to 68.1% with a single extra day, because the cross-validation groups shift. The loader now leaves out every candle from the day of `downloaded_until_utc` onwards. Two things follow: the earlier figures stand (they came from a run where that candle happened not to matter), and the median-path profit is sensitive to the group boundaries, so differences of a few points between steps are not meaningful.

**What the progression does not answer yet.** Each family is stacked on top of the regime filter, which by itself removed two thirds of the profit. Whether funding, open interest or cross-market help on top of the baseline alone has not been measured; doing so adds trials and lowers the Deflated Sharpe of everything measured afterwards.

**Drawdown diagnosis and each family alone (2026-12-02).** See `docs/analysis/drawdown-diagnosis.md`. The baseline's worst drawdown is a slow bleed in the sideways crypto market of March to November 2024, spread across all seven correlated crypto markets. Stops work as planned, and the losses come from trades entered on trends that then faded.

Measured alone on top of the baseline (three extra rows, 444 trials counted in total):

- **Open interest** is the first computed value that improves the baseline on the formal measures. The Deflated Sharpe is 97.8% even with 420 trials counted, PBO is 6.7%, and the drawdown falls from 21.7% to 18.5%. Only the drawdown still fails. Checked variant by variant since its data starts (2023-03-07), it lowers the drawdown in all 24 combinations, by 1 to 2.5 points. Profit is higher in only 7 of the 24, mostly the fast horizons with the 5-day comparison. So the drawdown improvement is robust, and the profit headline of 160.7% depends on which variant the cross-validation chooses.
- **Funding** adds profit (115.4%) without lowering the drawdown.
- **Cross-market** changes little.

The stacked progression was hiding these effects: the regime filter underneath removes the trades that carried the profit.

**Limit on exposure to BTC (2026-12-02).** This is the design document's portfolio risk control, which was missing from the baseline. It is measured as the sum of every open position's notional times its 60-day beta to BTC, using only closes before the decision day, and capped at 0.15 or 0.30 times equity. Neither figure is in the design document. Both were chosen so the limit actually binds: the baseline's net crypto exposure has a median of 0.08 times equity and a 90th percentile of about 0.3. With 516 trials counted, it barely helps. Alone, it lowers profit and leaves the drawdown at 21.2%. With open interest, it gives the lowest drawdown so far (17.7%), but the Deflated Sharpe falls below 95%. This fits the diagnosis: the drawdown does not come from concentrated exposure but from many small losses on trends that fade.

**Entry trigger and structural stop (2026-12-02).** These are the design document's entry and exit rules, missing from the baseline since story 1. The daily setup (the horizons agree and the filters allow it) only arms the trade. A trigger on 4-hour candles picks the moment, and the trade enters at the next 4-hour open. The design document names two triggers:

- **Pullback to the value zone:** the candle dips to its 20-candle exponential average and closes back on the trend's side.
- **Breakout after volatility compression:** the close breaks the high or low of the last 20 candles, right after a candle whose 20-candle volatility was in the lowest fifth of the last 20 days.

The structural stop goes behind the lowest low (or highest high) of the last six 4-hour candles, never closer than half a daily ATR. None of these figures is in the design document; they are the usual definitions. The 4-hour candles are built from hourly candles: Binance's archive before Kraken's first hourly candle, Kraken after, with the source on every row in `data/intraday`. Binance's archive is missing two short periods in 2022 (2022-02-26 to 2022-02-28 and 2022-04-01 to 2022-04-02) for some markets; on those days nothing can enter.

- **The structural stop increases risk.** With the pullback trigger, its median distance is 3.8% instead of 12.1%. Positions are about three times larger for the same 1% risk, and 54% of trades end at the stop (16% with the ATR stop). Over the full history it raises the drawdown in all 12 variants.
- **The pullback trigger with the ATR stop** lowers the full-history drawdown in all 12 variants (median 19.3% to 15.6%) at similar profit (median 91% to 86%). On unseen data, with open interest, the drawdown is 17.9% and the PBO 4.8%. The Deflated Sharpe (81.2%) suffers from the 696 trials counted by then.
- **The breakout trigger** has the lowest drawdown (full-history median 12.3%), but it trades a quarter as often and earns much less.
- The last three rows were chosen after seeing the first two, so they are recorded as such and counted as trials.

**What all the steps show (2026-12-02).** No filter, limit or trigger brings the drawdown on unseen data under 10%. The reason found is in the baseline's sizing. The volatility target is 5% a year, but the baseline's realised volatility is 14.6% to 17%, about three times the target. Its drawdown is 1.4 to 1.7 times its realised volatility, which is what the design document's rule of thumb expects. So the strategy behaves as designed, but the target is not being met. The current volatility scale only shrinks new positions, and only after the portfolio's own last 60 days have already been volatile. Ivan decides whether to fix it (see SESSION.md).

**Volatility target fixed (2026-12-02, approved by Ivan).** Each new position is now sized so that the portfolio's forecast volatility stays within 5% a year. The forecast uses the covariance of the last 60 days of daily returns of the open positions plus the new one, spread over 365 days because crypto trades every day. Before, only new positions shrank, and only after the portfolio had already been volatile. Realised volatility falls from 14.6–17% to 5.6–7.2%. This changes the baseline of story 1, so every row was measured again (`reports/story-2-computed-values.md`; trials are counted as before).

| Step | Net profit unseen | Max drawdown unseen | Deflated Sharpe | PBO | Trades per month |
| --- | --- | --- | --- | --- | --- |
| Baseline | 4.7% | 16.6% | 40.1% | 55.2% | 11.4 |
| Baseline + open interest only | 26.5% | 9.5% | 71.0% | 33.3% | 12.4 |
| Baseline + pullback trigger (ATR stop) | 48.4% | 8.8% | 88.2% | 14.7% | 9.7 |
| Baseline + pullback trigger (ATR stop) + open interest | 52.1% | 8.1% | 88.1% | 8.7% | 10.0 |

With the target actually met, the baseline alone earns almost nothing. The pullback trigger is what makes the difference: for the first time, a configuration has its drawdown under 10% and passes the PBO. Its verdict is "inconclusive": the Deflated Sharpe (88%) is below 95% after 696 trials, and these rows were chosen after seeing earlier steps. The full table is in the report.

**BTC bull/bear regime and confirmations on the pullback (2026-12-02).** These were added one at a time on top of the best combination so far (pullback trigger with the ATR stop and open interest).

- **Bull/bear regime:** BTC above its 200-day average is a bull market, below it a bear market. It is applied to the whole portfolio with two rules: no new shorts in a bull market, or also no new longs in a bear market.
- **Volume:** the pullback candle's volume is above the average of the last 20 candles.
- **RSI:** the 14-candle RSI on 4-hour candles was at or below 40 in the last three candles and is now rising (at or above 60 and falling for shorts).
- **One-hour turn:** the last hourly close of the pullback candle is above the high of the three hourly candles before it.
- **2 of 3:** at least two of those three confirmations.

| Step | Net profit unseen | Max drawdown unseen | Deflated Sharpe | PBO | Trades per month |
| --- | --- | --- | --- | --- | --- |
| Pullback + open interest + BTC bull/bear regime | 48.4% | 8.9% | 83.7% | 2.0% | 8.1 |
| Pullback + volume + open interest | 9.9% | 9.0% | 20.3% | 92.5% | 4.8 |
| Pullback + RSI + open interest | 3.1% | 9.2% | 12.6% | 79.0% | 1.1 |
| Pullback + one-hour turn + open interest | 2.4% | 22.8% | 8.1% | 56.7% | 6.5 |
| Pullback + 2 of 3 confirmations + open interest | 2.8% | 15.1% | 8.8% | 71.4% | 3.4 |

- **The bull/bear regime** keeps the drawdown (8.9%) and gives the lowest PBO measured (2.0%). It earns a little less than the combination without it (48.4% against 52.1%). Its verdict is also "inconclusive".
- **Every confirmation makes the result worse.** They remove most of the trades, and with them the few long trends that carry the profit. The RSI leaves about one trade a month.

**Every variant tried is kept.** `reports/story-2-trials.csv` (and the `trials` list in `reports/story-2-computed-values.json`) has one row per variant, 852 in total. Each row gives its step, specialist and trigger settings, horizons, stops, full-history return, drawdown and daily Sharpe, and how often the cross-validation chose it, so any of them can be found and run again.

**More risk and the trigger on 1-hour candles (2026-12-02, Ivan's decisions).** The live loss limit goes from 10% to 20%, and the volatility target from 5% to 10%. Every row was measured again, and two steps were added with the pullback trigger on 1-hour candles (the daily setup is unchanged). The full table is in the report; the rows that matter:

| Step | Net profit unseen | Max drawdown unseen | Deflated Sharpe | PBO | Trades per month |
| --- | --- | --- | --- | --- | --- |
| Baseline | 21.8% | 20.2% | 63.7% | 46.4% | 12.3 |
| Pullback (4 hours) | 124.7% | 12.9% | 87.2% | 3.6% | 9.9 |
| Pullback (4 hours) + open interest | 120.9% | 14.0% | 85.9% | 1.2% | 10.0 |
| Pullback (4 hours) + open interest + BTC bull/bear regime | 118.5% | 16.7% | 81.7% | 0.0% | 8.2 |
| Pullback on 1-hour candles | 19.2% | 24.5% | 17.0% | 44.4% | 13.7 |
| Pullback on 1-hour candles + open interest | 26.9% | 22.5% | 26.2% | 40.9% | 13.9 |

- **On 4-hour candles,** the pullback configurations stay within the 20% limit and their PBO is between 0% and 3.6%. Only the Deflated Sharpe keeps them "inconclusive", after 888 trials. Over the whole history, the variant chosen most often earns about 134% in seven years, roughly 13% a year, with a 12.4% drawdown.
- **On 1-hour candles** the result is clearly worse, and it does not pass: the drawdown exceeds 20% and the PBO is about 41–44%. It also barely trades more (about 14 trades a month against 10), because the daily setup allows one position per market and the hourly trigger only moves the entry earlier.

**Limit-order entries (2026-12-02).** The aim was to cut costs: a limit order that rests in the book pays the maker fee (0.02%) and no slippage, against 0.05% plus the assumed 0.10% slippage of a market order. Two prices were tried for the order:

- **A limit at the trigger candle's close.** This one is in the report and counted as trials.
  - **On unseen data,** with open interest, it shows 157.5% profit and a 13.2% drawdown (PBO 9.1%).
  - **But it hardly ever rests in the book.** The next candle opens at about that close, so most of these orders fill at once as market orders. Over the full history, the variant chosen most often earns less with the limit than without it (109% against 134%), and its costs barely change. So the better unseen figure comes from which variant the cross-validation chose, not from lower costs.
- **A limit at the value zone (the 20-candle average)**, working for 1, 3 or 6 candles. This was an exploratory check over the full history, not added to the report, and its code was removed afterwards.
  - **It does rest in the book:** costs fall by more than half.
  - **But profit falls from 134% to 35–43%.** The orders that fill are the pullbacks that keep falling, and the good ones, which bounce at once, are missed.

**Conclusion:** entering at once at the next open is what captures the bounce. The simulation keeps market entries, and its record of the best bid and ask will tell whether the 0.10% slippage assumption is too pessimistic.
