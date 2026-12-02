# Story 1 — Validation of the baseline strategy

**Verdict: does not pass.** Reasons: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%).

## Portfolio

Figures on unseen data come from combinatorial purged cross-validation (median of the unseen paths for the profit, worst path for the drawdown). Trades and costs come from the full-history run of the variant chosen most often.

| Measure | Value | Limit |
| --- | --- | --- |
| Net profit on unseen data | 4.7% | above 0 |
| Net profit on tuning data (mean) | 21.2% | for comparison |
| Maximum drawdown on unseen data | 16.6% | at most 10.0% |
| Deflated Sharpe confidence | 40.1% | at least 95.0% |
| Probability of backtest overfitting | 55.2% | at most 20.0% |
| Trades | 945 | |
| Trades per month | 11.4 | |
| Costs paid (EUR, from EUR 100) | fees 4.76, slippage 9.52, funding 5.09, liquidations 1 | |
| Period | 2020-01-01 to 2026-12-01 | |

## Markets (for information only)

| Market | Net profit | Trades | Trades per month | Fees + slippage + funding (EUR) | Period | Price sources | Funding sources |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PF_XBTUSD | 14.6% | 156 | 1.9 | 5.22 | 2020-01-01 to 2026-12-01 | binance-usdm: 2020-01-01 to 2022-03-22; kraken: 2022-03-23 to 2026-12-02 | binance-usdm: 2020-01-01 to 2025-11-25; kraken: 2025-11-26 to 2026-12-02 |
| PF_SOLUSD | 25.8% | 119 | 1.6 | 2.89 | 2020-09-14 to 2026-12-01 | binance-usdm: 2020-09-14 to 2022-03-22; kraken: 2022-03-23 to 2026-12-02 | binance-usdm: 2020-09-14 to 2025-11-25; kraken: 2025-11-26 to 2026-12-02 |
| PF_LINKUSD | 0.0% | 140 | 1.7 | 1.75 | 2020-01-17 to 2026-12-01 | binance-usdm: 2020-01-17 to 2022-03-22; kraken: 2022-03-23 to 2026-12-02 | binance-usdm: 2020-01-17 to 2025-11-25; kraken: 2025-11-26 to 2026-12-02 |
| PF_NEARUSD | 1.7% | 112 | 1.5 | 1.72 | 2020-10-15 to 2026-12-01 | binance-usdm: 2020-10-15 to 2022-06-12; kraken: 2022-06-13 to 2026-12-02 | binance-usdm: 2020-10-15 to 2025-11-25; kraken: 2025-11-26 to 2026-12-02 |
| PF_XRPUSD | -9.1% | 128 | 1.5 | 1.64 | 2020-01-06 to 2026-12-01 | binance-usdm: 2020-01-06 to 2022-03-22; kraken: 2022-03-23 to 2026-12-02 | binance-usdm: 2020-01-06 to 2025-11-25; kraken: 2025-11-26 to 2026-12-02 |
| PF_XLMUSD | -3.2% | 113 | 1.4 | 1.57 | 2020-01-20 to 2026-12-01 | binance-usdm: 2020-01-20 to 2022-07-05; kraken: 2022-07-06 to 2026-12-02 | binance-usdm: 2020-01-20 to 2025-11-25; kraken: 2025-11-26 to 2026-12-02 |
| PF_AAVEUSD | -7.3% | 103 | 1.4 | 0.99 | 2020-10-16 to 2026-12-01 | binance-usdm: 2020-10-16 to 2022-06-26; kraken: 2022-06-27 to 2026-12-02 | binance-usdm: 2020-10-16 to 2025-11-25; kraken: 2025-11-26 to 2026-12-02 |
| PF_PAXGUSD | 7.2% | 74 | 1.9 | 3.59 | 2023-08-16 to 2026-12-01 | kraken: 2023-08-16 to 2026-12-02 | kraken mark/spot reconstruction: 2023-08-16 to 2025-11-25; kraken: 2025-11-26 to 2026-12-02 |

## What produced this report

- Variants tried: 12; representative variant: `{"horizons": [10, 42, 126], "stop_atr": 3.0, "trail_atr": 4.0, "atr_period": 20, "time_exit_days": 20}`
- Costs: `{"taker_fee": 0.0005, "slippage": 0.001}`; risk rules: `{"risk_per_trade": 0.01, "max_leverage": 2.0, "volatility_target": 0.05, "volatility_window": 60, "btc_exposure_limit": null, "beta_window": 60, "btc_symbol": "PF_XBTUSD"}`
- Cross-validation: `{"groups": 6, "test_groups": 2, "purge_days": 20, "embargo_days": 5}`; PBO blocks: 10
- Code: `e9716145ce81f8e7f7588c78c03fd593a22e18b51031df164969bcf94de31ed2`
- Data `data/binance/manifest.json`: `9b684c29589b3f31a24c8160fa31ccc7cfd76d6fa65f85a9495f479295dfce1f`
- Data `data/intraday/manifest.json`: `1f41d95e859b47495b9a65cb32f162728487f8ea81d05af044caa084034aea2e`
- Data `data/kraken/manifest.json`: `34d7367d9de1805c8a0594593bf6cd5f7b851c9ec40531050437e54191b16712`
- Data `data/macro/manifest.json`: `95b7efcde8819dc966356477258a5524f52a35c6bd542a2391745ad895a16a62`
