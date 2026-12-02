# Story 6 — Trade live with real money, within limits

**Status:** refined (2026-12-02). Started: the Kraken Futures client (`src/investment_bot/kraken_client.py`), written from Kraken's documentation and tested against a stand-in. It signs the private calls, places market orders and the protective stop (reduce only, triggered on the mark price), moves the stop, cancels and reads positions. It has not been run against Kraken: the first use with Ivan's subaccount starts with the read-only calls, to confirm the signature, before any order. The rest (the real mode in the service, reconciliation, euros at each day's rate) comes once the simulation has met its criteria and the account exists.

As Ivan, I want the strategy to trade with real money in a dedicated Kraken subaccount, within the design's risk limits, using API keys without withdrawal permission and restricted to the server's IP, and to stop and warn me if it reaches the loss limit, so that I measure real execution and costs with a bounded loss.

## Rules and scenarios

### Rule 1 — Only the configuration that passed the simulation trades, and only from the subaccount

- **Scenario: one configuration live.** Given configuration A met the simulation's criteria, when real mode starts, then only A sends orders, from the dedicated subaccount, and the other configurations keep running in simulation next to it.
- **Scenario: the mode is visible.** Given A trades with real money, when Ivan opens the app or reads a message, then he sees "REAL" on A.

### Rule 2 — The stop is on the exchange from the first moment

- **Scenario: an entry.** Given A enters long in SOL, when the order fills, then the stop order is placed on Kraken at once, and the trailing stop moves that order, never away from the price.
- **Scenario: the service is down.** Given the server stops with a position open, when the price falls to the stop, then Kraken closes it without the service.

### Rule 3 — The keys can trade, and nothing else

- **Scenario: a stolen key.** Given someone copies the API key, when they try to withdraw or to use it from another IP, then Kraken refuses.

### Rule 4 — The loss is bounded

- **Scenario: the loss limit.** Given A loses 20% of the subaccount's capital, when the service runs, then it closes A's positions, cancels its orders, stops, and tells Ivan (story 5).
- **Scenario: an order below the minimum.** Given a position would be smaller than Kraken's minimum order, when A wants to enter, then it does not enter, the decision is recorded with that reason, and the daily summary counts how often it happened.

### Rule 5 — The bot and the exchange agree

- **Scenario: reconciliation.** Given the positions Kraken reports differ from the bot's, when the service reconciles every run, then it stops and tells Ivan (story 5).
- **Scenario: real costs.** Given a filled order, when it is recorded, then the real fee, the real fill price against the expected one, and the real funding are stored, so the backtest's cost assumptions are checked with real money.

## What Ivan has to set up

- **A Kraken account with derivatives enabled for the EEA,** with its appropriateness test passed, and a **dedicated subaccount** for the bot.
- **An API key on the subaccount** with permission to trade and to read, without permission to withdraw, restricted to the server's IP. It goes into the server's secrets.
- **The capital** in the subaccount.

## Ivan's answers (2026-12-02)

- **Capital:** the simulation runs with EUR 1,000; the amount that goes live is decided from what it shows about Kraken's minimum orders.

## Questions for Ivan

1. **How much capital goes live?** The plan said EUR 100, but with the 10% volatility target, many positions would be below Kraken's minimum order; the simulation with EUR 1,000 will say how many. Options: EUR 100 (the original bounded test, many trades skipped), or the smallest amount at which almost every trade can be placed (the simulation will give the figure).
2. **What must the simulation show before going live?** The proposal from story 3: at least four weeks and 20 trades in configuration A, no divergence from the backtest, and no failure of the service.
