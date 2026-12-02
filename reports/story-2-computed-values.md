# Story 2 — Computed values added one family at a time

Each step adds a family of computed values as a specialist that can only reduce or veto the baseline's trades. Every step is validated as in story 1 (combinatorial purged cross-validation on unseen data); the Deflated Sharpe counts every variant tried up to that step.

| Step | Variants | Trials so far | Net profit unseen | Max drawdown unseen (limit 10%) | Deflated Sharpe (min 95%) | PBO (max 20%) | Trades per month | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| baseline | 12 | 12 | 88.7% | 21.7% | 94.3% | 20.6% | 15.2 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |
| + regime | 24 | 36 | 26.0% | 26.3% | 67.4% | 65.9% | 8.5 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |
| + funding | 48 | 84 | 25.7% | 26.3% | 68.5% | 65.5% | 5.4 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |
| + open interest | 96 | 180 | 29.9% | 25.3% | 71.6% | 61.9% | 5.4 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |
| + cross-market | 192 | 372 | 30.3% | 25.3% | 69.3% | 62.3% | 5.4 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |

Code: `23f9293d9e4865b441a098ea43451df09617410b0b95485b9d582020ade10ef6`
Data `data/binance/manifest.json`: `9b684c29589b3f31a24c8160fa31ccc7cfd76d6fa65f85a9495f479295dfce1f`
Data `data/kraken/manifest.json`: `534fe4046d30b18e2c90b5c4e110dc9d02796b60d48632b8be4ab3ba5c475acb`
Data `data/macro/manifest.json`: `d2048c855be96ada80220601cf6fe785d8f1dda3beae0874b7d5c1a36c13e774`
