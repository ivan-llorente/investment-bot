# Backlog

Prioritised user stories for the **now** slice of the story map: *know whether the strategy has an edge*. Each story is a thin vertical slice that gives Ivan real value on its own. A story is refined with example mapping before it can be implemented.

Source: `docs/discovery/story-map.json` and the design document (https://claude.ai/artifact/UqApWEJc7R5L94MWRC28kv).

| # | Story | Value for Ivan | Status |
| --- | --- | --- | --- |
| 1 | **Validate a strategy on history, net of costs.** As Ivan, I want to see whether the baseline strategy would have made a net profit on BTC futures on Kraken and the rest of the universe still to be chosen, judged on data that was not used to tune it, so that I decide whether it deserves a simulation. | Answers the core hypothesis before any money or infrastructure is at stake. | Refined: [stories/01-validate-strategy-on-history.md](stories/01-validate-strategy-on-history.md) |
| 2 | **Run the strategy in simulation on live data.** As Ivan, I want the strategy to trade on live market data without real money and compare its results with the backtest, so that I know the backtest was realistic. If market data stops arriving or goes stale, no new position is opened and I am told. | Shows whether the validated result holds on data nobody has seen yet. | To refine |
| 3 | **Be told what the bot does.** As Ivan, I want an alert for every entry, exit and stop, and a regular sign of life, so that I know what happens without watching and a silent bot never looks like a quiet market. | Supervision without watching a screen. | To refine |
| 4 | **Stop the bot at any moment.** As Ivan, I want to stop the bot with one action, cancelling its orders and closing or freezing its positions, and I want it to stop by itself on a maximum drawdown, a mismatch with the exchange's positions or a disconnection, so that I can act immediately when something goes wrong. | Safety net required before real money. | To refine |
| 5 | **Trade live with EUR 100 within limits.** As Ivan, I want the strategy to trade with EUR 100 in a dedicated Kraken subaccount, within the design's risk limits (at most 1% per trade, a portfolio volatility target and a limit on exposure to BTC), using API keys without withdrawal permission and restricted to the server's IP, and to stop and warn me if it loses EUR 10, so that I measure real execution and costs with a small, bounded loss. | Real costs and execution, with the loss capped. | To refine |
| 6 | **See the period's results and decide.** As Ivan, I want to see positions, every trade and the results of any period net of costs, so that I decide whether to continue, adjust or retire the strategy. Every trade is kept as the basis for the tax declaration. | Closes the loop: a decision based on real numbers. | To refine |

Next slices (not yet broken into stories): **next** — trust what the bot does (decision explanations, the AI as a bounded multiplier measured with and without it); **later** — hand more to the AI and scale.

## Open question

**Universe of the baseline.** The design document asks for the baseline to run on a diversified universe with futures of different asset classes; a crypto-only universe behaves almost as a single asset, so the expected result is weaker than the evidence cited in the document. On Kraken, the non-crypto perpetuals for EEA clients (tokenised stocks since 2026, forex) have little history to validate on. Options: keep BTC alone for the proof of concept and accept the deviation explicitly, or add asset classes with longer history from another venue.
