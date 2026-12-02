# Story 1 — Validation of the baseline strategy

**Verdict: does not pass.** Reasons: drawdown above the 20% live loss limit; overfitting is likely (PBO above 20%).

## Portfolio

Figures on unseen data come from combinatorial purged cross-validation (median of the unseen paths for the profit, worst path for the drawdown). Trades and costs come from the full-history run of the variant chosen most often.

| Measure | Value | Limit |
| --- | --- | --- |
| Net profit on unseen data | 21.8% | above 0 |
| Net profit on tuning data (mean) | 34.2% | for comparison |
| Maximum drawdown on unseen data | 20.2% | at most 20.0% |
| Deflated Sharpe confidence | 63.7% | at least 95.0% |
| Probability of backtest overfitting | 46.4% | at most 20.0% |
| Trades | 1020 | |
| Trades per month | 12.3 | |
| Costs paid (EUR, from EUR 100) | fees 10.47, slippage 20.94, funding 12.91, liquidations 1 | |
| Period | 2020-01-01 to 2026-12-01 | |

## Markets (for information only)

| Market | Net profit | Trades | Trades per month | Fees + slippage + funding (EUR) | Period | Price sources | Funding sources |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PF_XBTUSD | 25.1% | 165 | 2.0 | 10.47 | 2020-01-01 to 2026-12-01 | binance-usdm: 2020-01-01 to 2022-03-22; kraken: 2022-03-23 to 2026-12-02 | binance-usdm: 2020-01-01 to 2025-11-25; kraken: 2025-11-26 to 2026-12-02 |
| PF_SOLUSD | 50.8% | 133 | 1.8 | 7.38 | 2020-09-14 to 2026-12-01 | binance-usdm: 2020-09-14 to 2022-03-22; kraken: 2022-03-23 to 2026-12-02 | binance-usdm: 2020-09-14 to 2025-11-25; kraken: 2025-11-26 to 2026-12-02 |
| PF_LINKUSD | -4.8% | 154 | 1.9 | 3.92 | 2020-01-17 to 2026-12-01 | binance-usdm: 2020-01-17 to 2022-03-22; kraken: 2022-03-23 to 2026-12-02 | binance-usdm: 2020-01-17 to 2025-11-25; kraken: 2025-11-26 to 2026-12-02 |
| PF_NEARUSD | 5.9% | 119 | 1.6 | 3.47 | 2020-10-15 to 2026-12-01 | binance-usdm: 2020-10-15 to 2022-06-12; kraken: 2022-06-13 to 2026-12-02 | binance-usdm: 2020-10-15 to 2025-11-25; kraken: 2025-11-26 to 2026-12-02 |
| PF_XRPUSD | -23.2% | 137 | 1.7 | 3.31 | 2020-01-06 to 2026-12-01 | binance-usdm: 2020-01-06 to 2022-03-22; kraken: 2022-03-23 to 2026-12-02 | binance-usdm: 2020-01-06 to 2025-11-25; kraken: 2025-11-26 to 2026-12-02 |
| PF_XLMUSD | 8.9% | 121 | 1.5 | 3.74 | 2020-01-20 to 2026-12-01 | binance-usdm: 2020-01-20 to 2022-07-05; kraken: 2022-07-06 to 2026-12-02 | binance-usdm: 2020-01-20 to 2025-11-25; kraken: 2025-11-26 to 2026-12-02 |
| PF_AAVEUSD | -7.1% | 117 | 1.6 | 2.75 | 2020-10-16 to 2026-12-01 | binance-usdm: 2020-10-16 to 2022-06-26; kraken: 2022-06-27 to 2026-12-02 | binance-usdm: 2020-10-16 to 2025-11-25; kraken: 2025-11-26 to 2026-12-02 |
| PF_PAXGUSD | 4.0% | 74 | 1.9 | 9.27 | 2023-08-16 to 2026-12-01 | kraken: 2023-08-16 to 2026-12-02 | kraken mark/spot reconstruction: 2023-08-16 to 2025-11-25; kraken: 2025-11-26 to 2026-12-02 |

## What produced this report

- Variants tried: 12; representative variant: `{"horizons": [10, 42, 126], "stop_atr": 2.0, "trail_atr": 4.0, "atr_period": 20, "time_exit_days": 20}`
- Costs: `{"taker_fee": 0.0005, "slippage": 0.001, "maker_fee": 0.0002}`; risk rules: `{"risk_per_trade": 0.01, "max_leverage": 2.0, "volatility_target": 0.1, "volatility_window": 60, "btc_exposure_limit": null, "beta_window": 60, "btc_symbol": "PF_XBTUSD"}`
- Cross-validation: `{"groups": 6, "test_groups": 2, "purge_days": 20, "embargo_days": 5}`; PBO blocks: 10
- Code: `9868e975849ef0de7e3669ecf96ab28ff55eb0d85b88e6c82c0b4489e19a8d18`
- Data `data/binance/manifest.json`: `9b684c29589b3f31a24c8160fa31ccc7cfd76d6fa65f85a9495f479295dfce1f`
- Data `data/intraday/manifest.json`: `1f41d95e859b47495b9a65cb32f162728487f8ea81d05af044caa084034aea2e`
- Data `data/kraken/manifest.json`: `34d7367d9de1805c8a0594593bf6cd5f7b851c9ec40531050437e54191b16712`
- Data `data/macro/manifest.json`: `95b7efcde8819dc966356477258a5524f52a35c6bd542a2391745ad895a16a62`
