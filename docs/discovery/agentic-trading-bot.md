# Agentic trading bot

**Problem:** Ivan trades spot manually and at his own discretion: he can only profit when prices rise, his decisions are exposed to emotion, and none of the strategies he has studied has been validated with data.
**Primary user:** Ivan, an individual investor who currently buys and sells spot and has followed trading content for years.
**Outcome:** Ivan trades automatically on intraday and daily timeframes, following the market's direction whether it rises or falls, with a data-validated strategy that makes a net profit after costs; this is measured first in simulation and then with a small live allocation.
**Out of scope:** A product for other users (SaaS), for now. Long-term accumulation: the goal is trading.

## Glossary
- **The AI** (la IA) — The agents inside the system. They act as judgement within validated strategies (regime, exposure, veto) and propose; Ivan decides. Strategy design happens in development sessions with Claude, outside the product.

## Decisions
### Delivery process *[agreed]*
- **Decision:** The roadmap comes from a story mapping session followed by example mapping. Stories are kept in a prioritised backlog; each one is refined before it can be implemented, and implementation follows TDD.
- **Why:** Avoid writing code without a validated plan; work in an agile, incremental way.
- **Instead of:** Start coding directly from the technical design

### Repository reset *[agreed]*
- **Decision:** The investment-bot repository is reused and all of its previous content is removed. Work happens on the discovery/story-mapping branch.
- **Why:** Start clean and do not rely on the previous code, neither for good nor for bad.
- **Instead of:** Create a new private repository, Keep the previous code as a starting point

### No product for other users, for now *[agreed]*
- **Decision:** The bot is built for Ivan's personal use only; offering it to other users as a SaaS is out of scope for now.
- **Why:** Focus on validating the strategy before considering a product.
- **Instead of:** Design for multiple users from the start

### Success is a net trading profit *[agreed]*
- **Decision:** Success means trading and making a net profit after costs, following the market's direction. Beating a buy-and-hold benchmark is not required.
- **Why:** The goal is trading, not accumulation.
- **Instead of:** Require the strategy to beat holding the same assets, Require the same return with a smaller drawdown

### Intraday and daily timeframes *[agreed]*
- **Decision:** The bot trades on intraday and daily timeframes.
- **Why:** These are the timeframes Ivan wants to trade.
- **Instead of:** Position trading over weeks, Microstructure and scalping

### Proof of concept with EUR 100 *[agreed]*
- **Decision:** The live proof of concept uses EUR 100. A 10% loss (EUR 10) triggers a review and adjustment; larger amounts come only after the proof of concept.
- **Why:** Keep the cost of learning small while measuring real results.
- **Instead of:** Start with the full intended capital

### Strategy design happens outside the product *[agreed]*
- **Decision:** Strategies are designed in development sessions with Claude and implemented as code. The map starts when strategies already exist in the system.
- **Why:** An agent that invents and tests strategies would overfit by construction, its value cannot be measured decision by decision, and the proof of concept does not need it. This matches the design document: the AI acts within validated strategies.
- **Instead of:** An agentic strategy creator inside the system

### First slice validates the edge without the AI *[agreed]*
- **Decision:** The first slice proves, net of costs, whether one strategy has an edge, without the agentic layer. The AI enters in the next slice as a bounded multiplier measured against the strategy without it.
- **Why:** The design document requires every piece to beat a deterministic baseline; without a validated strategy there is nothing for the AI to improve or be measured against.
- **Instead of:** Include the AI multiplier in the first slice

### Exchange and markets for the proof of concept *[agreed]*
- **Decision:** Kraken, trading BTC futures (both directions) through its MiFID II licence for EEA retail clients. ETH is excluded at Ivan's request. The rest of the universe is still to be chosen. OKX is the alternative if more markets (gold, indices) are needed.
- **Why:** Since July 2026 only MiCA-authorised platforms may serve Spanish residents, and derivatives also need a MiFID II licence. Kraken has both, offers futures to EEA retail clients and is supported by NautilusTrader for spot and futures. BTC and ETH are the most liquid markets with the longest history.
- **Instead of:** OKX X-Perps (MiFID, five-year expiry futures), Coinbase futures (MiFID, fewer markets), Bybit EU (MiCA only, no derivatives), Binance (no longer serves EU residents)

### Adjustments are decided in the product and implemented in development *[agreed]*
- **Decision:** When the review decides to adjust a strategy, the change is made in development, outside the product.
- **Why:** Strategies are code designed with Claude.
- **Instead of:** Edit strategy parameters from the web app

### Universe chosen by criteria fixed in advance, not by backtest results *[agreed]*
- **Decision:** Proposed universe: BTC, SOL, LINK, NEAR, XRP, XLM, AAVE and gold through PAXG, all as Kraken EEA perpetuals, traded as one portfolio. HYPE, TAO, RENDER and XAUT stay out until their Kraken history covers a full bull and bear cycle. Per-market results are shown for information, and any later removal of a market counts as an extra trial in the Deflated Sharpe and PBO. The proof of concept starts with crypto only (PAXG gives gold exposure as a crypto token); Ivan is also interested in non-crypto markets, which come in a later slice. This is a deliberate, recorded deviation from the design document's diversified baseline.
- **Why:** Picking the markets where the backtest worked best is the selection bias the design document guards against with Deflated Sharpe and PBO. The criteria come from the design and story 1: available to Spanish retail clients, history including a bull and a bear market, and diversification (gold is the only asset in the list outside crypto).
- **Instead of:** Backtest the strategy on all ten markets and keep the best ones, Include all ten markets regardless of history


## Actors
- **Ivan** *(primary)* — Make money trading with the market's direction, following a validated strategy and without emotional decisions.
- **The AI** — Act as judgement inside an already validated strategy: read the market regime, adjust exposure or veto, and propose adjustments that Ivan decides on. It does not invent strategies.
- **The exchange** — Execute orders; it charges fees, imposes limits and is sometimes unavailable.
- **Tax authority (Hacienda)** — Receive a correct declaration of the gains and losses from every trade; never touches the bot.

## Backbone
1. Choose a strategy and a market to test
2. Validate the strategy with historical data
3. Test the strategy in simulation
4. Put the strategy live with real money
5. Follow how the strategy performs
6. Review results and decide whether to continue, adjust or retire
7. Declare the gains and losses

## Know whether the strategy has an edge
*Outcome: Ivan knows, with a backtest net of costs on data not used to tune it, a simulation and EUR 100 live, whether one strategy makes a net profit; any stop or failure reaches him.*

### Choose a strategy and a market to test
- See the available strategies
  - _Strategies are designed with Claude in development and implemented as code; the system lists what exists._
- Pick the market and timeframe
  - _Intraday or daily, per the frame._

### Validate the strategy with historical data
- Run a backtest with real costs
  - _Fees, slippage on stops and funding for positions held over time._
- See the result net of costs
  - _Net profit, maximum drawdown and number of trades._
- Check the result on data not used to tune it
  - _Out-of-sample or walk-forward. A strategy tuned to the past looks good by construction._
- Discard a strategy that does not beat its costs `unhappy path`

### Test the strategy in simulation
- Run the strategy on live data without real money
  - _Shadow mode or paper trading on the exchange._
- Compare simulated results with the backtest
  - _A large gap means the backtest was unrealistic._

### Put the strategy live with real money
- Fund a dedicated subaccount with EUR 100
  - _API keys without withdrawal permission, IP allowlist, secrets in a secrets manager._
- Set the risk limits
  - _Maximum risk per trade and the live loss limit that triggers a review (20% since 2026-12-02; it was 10%)._
- Switch the strategy to live

### Follow how the strategy performs
- Receive alerts of entries, exits and stops
  - _Telegram or similar._
- See open positions and results
  - _A minimal status view is enough for the proof of concept; the full web app comes later._
- Stop the bot when something goes wrong `unhappy path`
  - _Triggered, not sequential. Kill switch: cancels orders and closes or freezes positions._
- Find out that the bot stopped on its own `unhappy path`
  - _Automatic stop on the loss limit, data failure or exchange disconnection must always notify Ivan._
- A silent bot looks like a quiet market `pain`
  - _Absence of a signal is indistinguishable from absence of a problem; a periodic heartbeat is needed._

### Review results and decide whether to continue, adjust or retire
- See the period's results net of costs
- Decide to continue, adjust or retire the strategy
  - _Adjustments go back to development, outside the product._
- Stop and review after losing EUR 10 `unhappy path`

### Declare the gains and losses
- Keep a record of every trade
  - _Date, market, side, price, fees and result; the basis for the tax declaration._

## Trust what the bot does
*Outcome: Ivan understands every decision and knows, decision by decision, whether the AI improves the strategy.*

### Choose a strategy and a market to test
- Read what the strategy does and why
  - _A plain-language description of the rules, so Ivan decides with understanding._
- Find that the market lacks enough history `unhappy path`
  - _Some data exists only since 2019 (crypto futures) or 2024 (ETF flows); validation then covers few market cycles._

### Validate the strategy with historical data
- Compare against the baseline strategy
  - _Baseline: multi-horizon trend following with volatility targeting, as the internal reference._

### Test the strategy in simulation
- Compare decisions with and without the AI
  - _The AI acts as a bounded multiplier (0 to 1, or veto); each decision stores the counterfactual._
- Notice that market data stopped arriving `unhappy path`
  - _The engine must stop opening positions and say so; silence must not look like 'nothing to report'._
- See the simulation diverge from the backtest `unhappy path`

### Put the strategy live with real money
- Find that the exchange rejects an order `unhappy path`
  - _Rate limits, partial fills, insufficient balance._

### Follow how the strategy performs
- Understand why the bot took a decision
  - _Decision journal: snapshot, opinions, risk verdict, outcome with and without the AI._

### Declare the gains and losses
- Export the year's gains and losses
  - _For the Spanish personal income tax return._

## Hand more to the AI and scale
*Outcome: Ivan supervises in minutes a day, approves or delegates, and increases capital when the results justify it.*

### Choose a strategy and a market to test
- Add non-crypto markets `variation`
  - _Indices, gold, stocks or forex with long history, possibly through another venue (for example OKX). Brings the baseline closer to the diversified universe the design document asks for._

### Validate the strategy with historical data
- Check the probability of overfitting
  - _CPCV with purging and embargo, Deflated Sharpe and PBO._
- A backtest looks great only because it fits the past `pain`

### Put the strategy live with real money
- Approve each trade before it executes `variation`
  - _Approval mode; if Ivan does not answer in time, the trade is not placed._

### Follow how the strategy performs
- Ask the bot a question
  - _Read-only chat over the decision journal._

### Review results and decide whether to continue, adjust or retire
- Read the AI reviewer's weekly analysis
  - _The reviewer proposes hypotheses; Ivan approves which ones are tested._
- Check whether each agent adds value
  - _Ablation: the system with and without each agent._
- Increase the capital after the proof of concept

## Assumptions
- **[high]** The EUR 100 live test can prove execution and real costs, but it cannot produce enough trades to tell edge from luck; the evidence of edge must come from the out-of-sample backtest and the simulation. → Claude
- **[high]** A net profit during a bull market reflects the strategy's quality and not only the market's rise. → Claude
- **[medium]** The backtest cost model (fees, slippage, funding) matches what Kraken actually charges. → Claude
- **[medium]** The NautilusTrader Kraken adapter works with Kraken's EEA futures (Kraken MTF) for data and orders. → Claude
- **[low]** Kraken's public futures demo environment is available for the simulation step. The latest support page (October 2026) says it is, although an earlier notice announced its decommissioning; if not, simulation runs in shadow mode on live data. → Claude
- **[low]** Retail leverage on crypto derivatives in the EU is capped at 2:1; the strategy does not need more. → Ivan
- **[high]** The bear market is ending and a bull market is about to start. → Ivan

## Parking lot
- Intervening when something goes wrong (pause or stop) is triggered, not sequential: map it as branches in exploration rather than as a backbone column.
- An agentic strategy creator inside the system, for much later and only if needed, with controls against overfitting (pre-registered hypotheses, a limit on attempts, multiple-testing correction).
