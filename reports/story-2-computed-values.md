# Story 2 — Computed values added one family at a time

Each step adds a family of computed values as a specialist that can only reduce or veto the baseline's trades. Every step is validated as in story 1 (combinatorial purged cross-validation on unseen data); the Deflated Sharpe counts every variant tried up to that step.

| Step | Variants | Trials so far | Net profit unseen | Max drawdown unseen (limit 20%) | Deflated Sharpe (min 95%) | PBO (max 20%) | Trades per month | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| baseline | 12 | 12 | 21.8% | 20.2% | 63.7% | 46.4% | 12.3 | does not pass: drawdown above the 20% live loss limit; overfitting is likely (PBO above 20%) |
| + regime | 24 | 36 | 21.4% | 18.2% | 62.6% | 58.3% | 5.2 | does not pass: overfitting is likely (PBO above 20%) |
| + funding | 48 | 84 | 18.2% | 20.5% | 52.6% | 61.5% | 5.2 | does not pass: drawdown above the 20% live loss limit; overfitting is likely (PBO above 20%) |
| + open interest | 96 | 180 | 28.9% | 14.2% | 59.1% | 50.8% | 5.2 | does not pass: overfitting is likely (PBO above 20%) |
| + cross-market | 192 | 372 | 24.4% | 15.9% | 45.6% | 51.2% | 5.2 | does not pass: overfitting is likely (PBO above 20%) |
| baseline + funding only | 24 | 396 | 17.8% | 24.9% | 27.3% | 67.1% | 9.5 | does not pass: drawdown above the 20% live loss limit; overfitting is likely (PBO above 20%) |
| baseline + open interest only | 24 | 420 | 61.0% | 14.2% | 62.4% | 20.2% | 13.0 | does not pass: overfitting is likely (PBO above 20%) |
| baseline + cross-market only | 24 | 444 | 14.1% | 23.3% | 20.3% | 48.8% | 14.5 | does not pass: drawdown above the 20% live loss limit; overfitting is likely (PBO above 20%) |
| baseline + BTC exposure limit | 24 | 468 | 11.7% | 25.8% | 17.3% | 49.6% | 14.1 | does not pass: drawdown above the 20% live loss limit; overfitting is likely (PBO above 20%) |
| baseline + open interest + BTC exposure limit | 48 | 516 | 60.1% | 14.2% | 56.2% | 14.3% | 13.0 | inconclusive: the profit could be luck (Deflated Sharpe confidence below 95%) |
| baseline + entry trigger | 48 | 564 | 57.8% | 22.9% | 66.9% | 30.6% | 9.9 | does not pass: drawdown above the 20% live loss limit; overfitting is likely (PBO above 20%) |
| baseline + entry trigger + open interest | 96 | 660 | 111.6% | 22.0% | 84.0% | 23.8% | 10.0 | does not pass: drawdown above the 20% live loss limit; overfitting is likely (PBO above 20%) |
| baseline + pullback trigger (ATR stop) | 12 | 672 | 124.7% | 12.9% | 87.2% | 3.6% | 9.9 | inconclusive: the profit could be luck (Deflated Sharpe confidence below 95%) |
| baseline + pullback trigger (ATR stop) + open interest | 24 | 696 | 120.9% | 14.0% | 85.9% | 1.2% | 10.0 | inconclusive: the profit could be luck (Deflated Sharpe confidence below 95%) |
| baseline + breakout trigger (ATR stop) | 12 | 708 | 6.1% | 20.0% | 10.0% | 68.7% | 3.3 | does not pass: overfitting is likely (PBO above 20%) |
| pullback + open interest + BTC bull/bear regime | 48 | 756 | 118.5% | 16.7% | 81.7% | 0.0% | 8.2 | inconclusive: the profit could be luck (Deflated Sharpe confidence below 95%) |
| pullback + volume + open interest | 24 | 780 | 12.2% | 17.2% | 11.2% | 77.8% | 8.1 | does not pass: overfitting is likely (PBO above 20%) |
| pullback + rsi + open interest | 24 | 804 | 8.0% | 8.7% | 14.5% | 67.1% | 1.8 | does not pass: overfitting is likely (PBO above 20%) |
| pullback + one-hour turn + open interest | 24 | 828 | 5.8% | 21.4% | 7.2% | 77.0% | 6.9 | does not pass: drawdown above the 20% live loss limit; overfitting is likely (PBO above 20%) |
| pullback + 2 of 3 confirmations + open interest | 24 | 852 | 1.8% | 23.1% | 5.0% | 86.5% | 3.8 | does not pass: drawdown above the 20% live loss limit; overfitting is likely (PBO above 20%) |
| baseline + pullback trigger on 1-hour candles | 12 | 864 | 19.2% | 24.5% | 17.0% | 44.4% | 13.7 | does not pass: drawdown above the 20% live loss limit; overfitting is likely (PBO above 20%) |
| baseline + pullback trigger on 1-hour candles + open interest | 24 | 888 | 26.9% | 22.5% | 26.2% | 40.9% | 13.9 | does not pass: drawdown above the 20% live loss limit; overfitting is likely (PBO above 20%) |
| pullback (4 hours) + open interest, limit entry | 24 | 912 | 157.5% | 13.2% | 82.3% | 9.1% | 10.0 | inconclusive: the profit could be luck (Deflated Sharpe confidence below 95%) |
| pullback on 1-hour candles + open interest, limit entry | 24 | 936 | 44.5% | 22.7% | 43.4% | 44.8% | 13.8 | does not pass: drawdown above the 20% live loss limit; overfitting is likely (PBO above 20%) |

Code: `9868e975849ef0de7e3669ecf96ab28ff55eb0d85b88e6c82c0b4489e19a8d18`
Data `data/binance/manifest.json`: `9b684c29589b3f31a24c8160fa31ccc7cfd76d6fa65f85a9495f479295dfce1f`
Data `data/intraday/manifest.json`: `1f41d95e859b47495b9a65cb32f162728487f8ea81d05af044caa084034aea2e`
Data `data/kraken/manifest.json`: `34d7367d9de1805c8a0594593bf6cd5f7b851c9ec40531050437e54191b16712`
Data `data/macro/manifest.json`: `95b7efcde8819dc966356477258a5524f52a35c6bd542a2391745ad895a16a62`
