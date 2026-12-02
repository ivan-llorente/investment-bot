# Story 2 — Computed values added one family at a time

Each step adds a family of computed values as a specialist that can only reduce or veto the baseline's trades. Every step is validated as in story 1 (combinatorial purged cross-validation on unseen data); the Deflated Sharpe counts every variant tried up to that step.

| Step | Variants | Trials so far | Net profit unseen | Max drawdown unseen (limit 10%) | Deflated Sharpe (min 95%) | PBO (max 20%) | Trades per month | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| baseline | 12 | 12 | 88.6% | 21.7% | 94.3% | 20.6% | 15.2 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |
| + regime | 24 | 36 | 26.0% | 26.3% | 67.4% | 65.9% | 8.5 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |
| + funding | 48 | 84 | 25.7% | 26.3% | 68.5% | 65.5% | 5.4 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |

Code: `9025c32dbe400be11a1f552cd451fa1b3ca9c554baf35ad40b8b69a6d4623e6d`
Data `data/binance/manifest.json`: `1a6f5abc3b95822e3a272903b95aef0b205628c7a9c02cb3c80a4cf9eca40812`
Data `data/kraken/manifest.json`: `3880fd25442cb6e7e8dd75490d0b2a2dbc0a276ddf6bd034cfd7dd61b2afdf8a`
