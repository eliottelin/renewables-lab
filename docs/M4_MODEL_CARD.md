# M4 model card · Daily solar capture price

| Item | Definition |
|---|---|
| Question | Does original issued weather help estimate next-day solar capture price compared with a simple historical forecast? |
| Target | Daily CAISO-wide solar export weighted SP15 day-ahead LMP in USD/MWh. Negative prices remain signed. The target is a system benchmark. |
| Primary model | Daily XGBoost with original HRRR irradiance and 2 m temperature at three regional proxy points. Includes calendar and eligible lagged price, generation and capture features. |
| Benchmark | Average of the latest eligible capture price and the seven-day lag, with the latest price as fallback. |
| Issuance | 08:00 Pacific on day D−1. Actual-based features and training labels through day D−3. The weather run initializes at 12 UTC on D−1 and must have been published by issuance. |
| Train and select | January–June 2025 warm-up, July 2025–September 2026 development. Training preprocessing fits on eligible earlier observations. During the final test the learned models refit weekly with frozen settings. |
| Final test | October–November 2026. 60 of 61 calendar days had usable observed targets. November 1 was omitted from all scores because the fall-back solar labels were ambiguous. |
| Primary error | Weather XGBoost $8.54/MWh MAE and $10.80/MWh RMSE, simple benchmark $10.86/MWh MAE and $13.78/MWh RMSE. The paired 95% interval for MAE improvement is −$1.17 to +$5.80/MWh. |
| Regime check | October MAE $7.24 vs $13.03, November $9.94 vs $8.54, weather model vs simple. Only one month improved. Past-values XGBoost and hourly XGBoost pooled MAE were $10.94 and $10.02 respectively. |
| Limitations | Two months of final evidence, regional weather proxies, and unverified original vintage of historical generation and price actuals. Official demand forecasts were excluded for lack of verified as-of versions. December live output is pending realized evaluation and fit windows can differ from the locked test. |
| Appropriate use | Educational market screening and monitoring alongside the baseline. Collect dated forecasts and comparable observed results across additional months before relying on the forecast. |
| Provenance | Experiment `3fd9413ce0c8b945`. [Frozen test protocol](M3_WEATHER_PROTOCOL.md) · [Full findings](../reports/M3_WEATHER_FINDINGS.md) · [Live flow](LIVE_FORECAST.md). |

MAE averages absolute misses and weights each scored day equally. RMSE gives larger errors more influence. The 95% interval describes comparative average error, while the dashboard displays point estimates for the next day.
