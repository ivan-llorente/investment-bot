# Story 1 — Validation of the baseline strategy

**Verdict: does not pass.** Reasons: drawdown above the 10% live loss limit; overfitting is likely (PBO above 20%).

## Portfolio

Figures on unseen data come from combinatorial purged cross-validation (median of the unseen paths for the profit, worst path for the drawdown). Trades and costs come from the full-history run of the variant chosen most often.

| Measure | Value | Limit |
| --- | --- | --- |
| Net profit on unseen data | 88.7% | above 0 |
| Net profit on tuning data (mean) | 72.9% | for comparison |
| Maximum drawdown on unseen data | 21.7% | at most 10.0% |
| Deflated Sharpe confidence | 94.3% | at least 95.0% |
| Probability of backtest overfitting | 20.6% | at most 20.0% |
| Trades | 1263 | |
| Trades per month | 15.2 | |
| Costs paid (EUR, from EUR 100) | fees 7.49, slippage 14.97, funding 13.47, liquidations 1 | |
| Period | 2020-01-01 to 2026-12-01 | |

## Markets (for information only)

| Market | Net profit | Trades | Trades per month | Fees + slippage + funding (EUR) | Period | Price sources | Funding sources |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PF_XBTUSD | 13.4% | 190 | 2.3 | 6.59 | 2020-01-01 to 2026-12-01 | binance-usdm: 2020-01-01 to 2022-03-22; kraken: 2022-03-23 to 2026-12-02 | binance-usdm: 2020-01-01 to 2025-11-25; kraken: 2025-11-26 to 2026-12-02 |
| PF_SOLUSD | 27.6% | 143 | 1.9 | 4.42 | 2020-09-14 to 2026-12-01 | binance-usdm: 2020-09-14 to 2022-03-22; kraken: 2022-03-23 to 2026-12-02 | binance-usdm: 2020-09-14 to 2025-11-25; kraken: 2025-11-26 to 2026-12-02 |
| PF_LINKUSD | 6.8% | 187 | 2.3 | 3.38 | 2020-01-17 to 2026-12-01 | binance-usdm: 2020-01-17 to 2022-03-22; kraken: 2022-03-23 to 2026-12-02 | binance-usdm: 2020-01-17 to 2025-11-25; kraken: 2025-11-26 to 2026-12-02 |
| PF_NEARUSD | 5.0% | 149 | 2.0 | 2.64 | 2020-10-15 to 2026-12-01 | binance-usdm: 2020-10-15 to 2022-06-12; kraken: 2022-06-13 to 2026-12-02 | binance-usdm: 2020-10-15 to 2025-11-25; kraken: 2025-11-26 to 2026-12-02 |
| PF_XRPUSD | 15.8% | 191 | 2.3 | 4.73 | 2020-01-06 to 2026-12-01 | binance-usdm: 2020-01-06 to 2022-03-22; kraken: 2022-03-23 to 2026-12-02 | binance-usdm: 2020-01-06 to 2025-11-25; kraken: 2025-11-26 to 2026-12-02 |
| PF_XLMUSD | 40.8% | 170 | 2.1 | 5.05 | 2020-01-20 to 2026-12-01 | binance-usdm: 2020-01-20 to 2022-07-05; kraken: 2022-07-06 to 2026-12-02 | binance-usdm: 2020-01-20 to 2025-11-25; kraken: 2025-11-26 to 2026-12-02 |
| PF_AAVEUSD | -3.1% | 151 | 2.1 | 2.32 | 2020-10-16 to 2026-12-01 | binance-usdm: 2020-10-16 to 2022-06-26; kraken: 2022-06-27 to 2026-12-02 | binance-usdm: 2020-10-16 to 2025-11-25; kraken: 2025-11-26 to 2026-12-02 |
| PF_PAXGUSD | 0.2% | 82 | 2.1 | 6.80 | 2023-08-16 to 2026-12-01 | kraken: 2023-08-16 to 2026-12-02 | kraken mark/spot reconstruction: 2023-08-16 to 2025-11-25; kraken: 2025-11-26 to 2026-12-02 |

## What produced this report

- Variants tried: 12; representative variant: `{"horizons": [10, 42, 126], "stop_atr": 4.0, "trail_atr": 4.0, "atr_period": 20, "time_exit_days": 20}`
- Costs: `{"taker_fee": 0.0005, "slippage": 0.001}`; risk rules: `{"risk_per_trade": 0.01, "max_leverage": 2.0, "volatility_target": 0.05, "volatility_window": 60, "btc_exposure_limit": null, "beta_window": 60, "btc_symbol": "PF_XBTUSD"}`
- Cross-validation: `{"groups": 6, "test_groups": 2, "purge_days": 20, "embargo_days": 5}`; PBO blocks: 10
- Code: `64857e6131e2bb6330433cb850f432b3b8fd13741817b355acc88ece7a938b88`
- Data `data/binance/manifest.json`: `9b684c29589b3f31a24c8160fa31ccc7cfd76d6fa65f85a9495f479295dfce1f`
- Data `data/intraday/manifest.json`: `f4d2f46b80f6707563ba41c81ccb5eee72f3791a29bc69291464afcc6fd9a109`
- Data `data/kraken/manifest.json`: `534fe4046d30b18e2c90b5c4e110dc9d02796b60d48632b8be4ab3ba5c475acb`
- Data `data/macro/manifest.json`: `d2048c855be96ada80220601cf6fe785d8f1dda3beae0874b7d5c1a36c13e774`
