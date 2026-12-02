# Story 2 — Computed values added one family at a time

Each step adds a family of computed values as a specialist that can only reduce or veto the baseline's trades. Every step is validated as in story 1 (combinatorial purged cross-validation on unseen data); the Deflated Sharpe counts every variant tried up to that step.

| Step | Variants | Trials so far | Net profit unseen | Max drawdown unseen (limit 10%) | Deflated Sharpe (min 95%) | PBO (max 20%) | Trades per month | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| baseline | 12 | 12 | 88.7% | 21.7% | 94.3% | 20.6% | 15.2 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |
| + regime | 24 | 36 | 26.0% | 26.3% | 67.4% | 65.9% | 8.5 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |
| + funding | 48 | 84 | 25.7% | 26.3% | 68.5% | 65.5% | 5.4 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |
| + open interest | 96 | 180 | 29.9% | 25.3% | 71.6% | 61.9% | 5.4 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |
| + cross-market | 192 | 372 | 30.3% | 25.3% | 69.3% | 62.3% | 5.4 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |
| baseline + funding only | 24 | 396 | 115.4% | 22.4% | 91.7% | 19.8% | 15.1 | does not pass: drawdown above the 10% live loss limit |
| baseline + open interest only | 24 | 420 | 160.7% | 18.5% | 97.8% | 6.7% | 15.3 | does not pass: drawdown above the 10% live loss limit |
| baseline + cross-market only | 24 | 444 | 86.6% | 19.8% | 85.9% | 21.8% | 15.2 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |
| baseline + BTC exposure limit | 24 | 468 | 77.0% | 21.2% | 82.6% | 13.1% | 15.0 | does not pass: drawdown above the 10% live loss limit |
| baseline + open interest + BTC exposure limit | 48 | 516 | 117.9% | 17.7% | 93.3% | 11.9% | 15.1 | does not pass: drawdown above the 10% live loss limit |
| baseline + entry trigger | 48 | 564 | 77.0% | 27.0% | 61.5% | 24.2% | 11.8 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |
| baseline + entry trigger + open interest | 96 | 660 | 137.9% | 27.2% | 74.7% | 16.7% | 11.8 | does not pass: drawdown above the 10% live loss limit |
| baseline + pullback trigger (ATR stop) | 12 | 672 | 74.4% | 20.3% | 62.3% | 10.7% | 11.8 | does not pass: drawdown above the 10% live loss limit |
| baseline + pullback trigger (ATR stop) + open interest | 24 | 696 | 134.5% | 17.9% | 81.2% | 4.8% | 11.8 | does not pass: drawdown above the 10% live loss limit |
| baseline + breakout trigger (ATR stop) | 12 | 708 | 21.4% | 15.8% | 29.0% | 62.3% | 3.9 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |

Code: `64857e6131e2bb6330433cb850f432b3b8fd13741817b355acc88ece7a938b88`
Data `data/binance/manifest.json`: `9b684c29589b3f31a24c8160fa31ccc7cfd76d6fa65f85a9495f479295dfce1f`
Data `data/intraday/manifest.json`: `f4d2f46b80f6707563ba41c81ccb5eee72f3791a29bc69291464afcc6fd9a109`
Data `data/kraken/manifest.json`: `534fe4046d30b18e2c90b5c4e110dc9d02796b60d48632b8be4ab3ba5c475acb`
Data `data/macro/manifest.json`: `d2048c855be96ada80220601cf6fe785d8f1dda3beae0874b7d5c1a36c13e774`
