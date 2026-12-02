# Story 2 — Computed values added one family at a time

Each step adds a family of computed values as a specialist that can only reduce or veto the baseline's trades. Every step is validated as in story 1 (combinatorial purged cross-validation on unseen data); the Deflated Sharpe counts every variant tried up to that step.

| Step | Variants | Trials so far | Net profit unseen | Max drawdown unseen (limit 10%) | Deflated Sharpe (min 95%) | PBO (max 20%) | Trades per month | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| baseline | 12 | 12 | 4.7% | 16.6% | 40.1% | 55.2% | 11.4 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |
| + regime | 24 | 36 | 20.0% | 11.1% | 72.8% | 65.5% | 4.5 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |
| + funding | 48 | 84 | 11.6% | 12.0% | 51.4% | 82.5% | 4.5 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |
| + open interest | 96 | 180 | 16.6% | 9.3% | 62.8% | 79.0% | 4.6 | does not pass: overfitting is likely (PBO above 20%) |
| + cross-market | 192 | 372 | 10.7% | 9.6% | 45.7% | 75.4% | 4.7 | does not pass: overfitting is likely (PBO above 20%) |
| baseline + funding only | 24 | 396 | 7.8% | 16.8% | 32.4% | 64.3% | 11.3 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |
| baseline + open interest only | 24 | 420 | 26.5% | 9.5% | 71.0% | 33.3% | 12.4 | does not pass: overfitting is likely (PBO above 20%) |
| baseline + cross-market only | 24 | 444 | 3.6% | 16.8% | 20.7% | 67.9% | 8.8 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |
| baseline + BTC exposure limit | 24 | 468 | 4.2% | 16.7% | 20.5% | 59.1% | 8.7 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |
| baseline + open interest + BTC exposure limit | 48 | 516 | 26.5% | 9.5% | 65.7% | 34.5% | 12.4 | does not pass: overfitting is likely (PBO above 20%) |
| baseline + entry trigger | 48 | 564 | 25.1% | 12.8% | 66.1% | 42.5% | 9.7 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |
| baseline + entry trigger + open interest | 96 | 660 | 28.7% | 11.8% | 73.0% | 30.2% | 10.0 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |
| baseline + pullback trigger (ATR stop) | 12 | 672 | 48.4% | 8.8% | 88.2% | 14.7% | 9.7 | inconclusive: the profit could be luck (Deflated Sharpe confidence below 95%) |
| baseline + pullback trigger (ATR stop) + open interest | 24 | 696 | 52.1% | 8.1% | 88.1% | 8.7% | 10.0 | inconclusive: the profit could be luck (Deflated Sharpe confidence below 95%) |
| baseline + breakout trigger (ATR stop) | 12 | 708 | 4.7% | 11.8% | 17.0% | 94.0% | 3.3 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |
| pullback + open interest + BTC bull/bear regime | 48 | 756 | 48.4% | 8.9% | 83.7% | 2.0% | 8.1 | inconclusive: the profit could be luck (Deflated Sharpe confidence below 95%) |
| pullback + volume + open interest | 24 | 780 | 9.9% | 9.0% | 20.3% | 92.5% | 4.8 | does not pass: overfitting is likely (PBO above 20%) |
| pullback + rsi + open interest | 24 | 804 | 3.1% | 9.2% | 12.6% | 79.0% | 1.1 | does not pass: overfitting is likely (PBO above 20%) |
| pullback + one-hour turn + open interest | 24 | 828 | 2.4% | 22.8% | 8.1% | 56.7% | 6.5 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |
| pullback + 2 of 3 confirmations + open interest | 24 | 852 | 2.8% | 15.1% | 8.8% | 71.4% | 3.4 | does not pass: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%) |

Code: `e9716145ce81f8e7f7588c78c03fd593a22e18b51031df164969bcf94de31ed2`
Data `data/binance/manifest.json`: `9b684c29589b3f31a24c8160fa31ccc7cfd76d6fa65f85a9495f479295dfce1f`
Data `data/intraday/manifest.json`: `1f41d95e859b47495b9a65cb32f162728487f8ea81d05af044caa084034aea2e`
Data `data/kraken/manifest.json`: `34d7367d9de1805c8a0594593bf6cd5f7b851c9ec40531050437e54191b16712`
Data `data/macro/manifest.json`: `95b7efcde8819dc966356477258a5524f52a35c6bd542a2391745ad895a16a62`
