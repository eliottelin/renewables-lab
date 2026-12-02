# M3 extended — more history, more methods, a fresh test

The validation-selected **ridge_a100_w730** did not meet the predeclared evidence criteria. Across 183 observed April–September 2026 delivery days, its MAE was **$9.12/MWh**, versus **$9.12/MWh** for the validation-selected **latest_weekly_blend** baseline: **-0.04% error reduction**. Paired seven-day block-bootstrap 95% interval for mean error reduction: **[-1.40, 1.41] $/MWh**. The model won 13/15 development months and 3/6 test months. This is conditional archived-data forecasting evidence, not operational certification.

**XGBoost is promising but unconfirmed:** its locked family representative had the lowest test MAE, **$8.37/MWh**, or **8.2%** below the selected baseline. Its exploratory, unadjusted 95% error-reduction interval **[-0.67, 2.30] $/MWh** still spans zero. It was not the overall validation winner, and examining multiple test-family rankings creates selection risk. We report every family's comparison in `reports/m3_extended_family_comparisons.csv`; no test-selected replacement champion or reliable superiority claim follows. Ridge's RMSE fell from $12.67 to $11.70/MWh despite its MAE tie, so the error metric matters; we do not change the primary metric after testing.

## What changed and why

Original M3 supplied ML only calendar fields. This finite extension compares that control with past capture prices, rolling statistics, delayed flat prices/output and historical baseline estimates under the **same D−3 archived-readiness assumption used by the baselines**. It tests 31 fixed candidates: six baselines, ridge, elastic net, random forest, histogram boosting, XGBoost, support-vector regression and residual XGBoost; one fixed ensemble combines three validation-selected distinct families. Solar capture remains a daily export-weighted SP15 benchmark, with negative prices retained.

New public history runs October 2023–December 2024, joined to existing January 2025–March 2026. The 913-day development grid has 906 usable targets, including 454 scored validation dates. Seven source-incomplete days are not imputed. January 2023 prices were outside accessible retention; late-2023 prices were verified. Choices were locked before first fresh April–September test acquisition. Original M3 remains preserved; its January–March 2026 test is now explicitly development data here.

## Did more training data help?

With identical ridge alpha=100 and the same development dates, calendar-only MAE was $10.17 using 365 days, $9.71 using 730 days, and $9.78 using all available history. With conditional archived features, the corresponding MAEs were $9.20, $8.85, and $8.92/MWh. More observations are not automatically better under changing market conditions. These comparisons support only the shown model, windows and dates; overlapping daily targets are not independent experiments.

## How to read accuracy

MAE is the average absolute miss in $/MWh; RMSE emphasizes large misses; bias is prediction minus actual. A capture forecast does not have a single universal “accuracy percentage,” especially around zero/negative prices. Percentage **error reduction** compares MAE with a specified baseline. The negative-sign table separately measures whether capture is below zero and reports precision, recall and actual negative-day counts; class imbalance can make overall sign accuracy misleading. The bootstrap interval concerns average comparative error, not tomorrow's price range.

Start with the locked champion versus the locked baseline, then inspect monthly errors, large misses and regime counts. The calendar-only selected control scored $10.37/MWh MAE on the fresh test. Other family test rankings are descriptive; changing the selected winner now would require another untouched test period. A result here does not establish an advantage in other markets, years or issuance times.

## Realistic scenario: June 15, 2026

On June 14 at 08:00 Pacific, an analyst preparing a next-day solar market-value briefing would have obtained **$15.40/MWh** from the selected model versus **$7.78/MWh** from the baseline, with actual-based information through June 12. Subsequently observed capture was **$21.14/MWh**; absolute misses were $5.74 and $13.36/MWh. This fixed example illustrates interpretation rather than selecting a showcase day. For an assumed 1,000 MWh, a $1/MWh miss corresponds arithmetically to $1,000 of benchmark value; it is not a real plant settlement forecast.

## What established methods suggest next

Electricity-price research benchmarks include penalized autoregression (LEAR) and neural networks. Boosted trees, kernels and combinations are other testable methods; our daily capture adaptation is not an exact hourly LEAR reproduction. Weather-driven hourly price and generation forecasts can be combined into a capture estimate, but a ratio of predicted components is not generally the expected true capture ratio; dependence and uncertainty matter. Historical official solar forecast probes lacked original issuance/revision timestamps, so those next-day features were excluded. Realized weather/reanalysis was not substituted for a forecast.

See [protocol and research sources](../docs/M3_EXTENDED_PROTOCOL.md) for the literature and exact finite search. Large neural-network searches and probabilistic forecasts remain options, not fitted successes. The validation-only feature interpretation describes model reliance and is not causal.

## Limits and conclusion

Archived source publication/revision vintages remain missing. Calendar-only inputs are known beforehand, while archived-history skill is conditional on D−3 readiness. Historical fuel labels retain a provisional interval-start interpretation; incomplete coverage, aggregate generation/hub-price mismatch and changing solar/storage penetration limit inference. This is a historical educational benchmark, not a live trading or project-revenue model. We do not continue testing until a model wins. M4 remains pending.

Post-acquisition source checks found a price-formation change within the test. CAISO's [May 2026 EDAM performance report, pp. 30–33](https://www.caiso.com/documents/monthly-extended-day-ahead-market-edam-performance-report-for-may-2026.pdf) explains the separate positive California GHG component from May 1. The legacy three-component residual therefore rises to $35.65/MWh; including the already-preserved GHG field reconciles every fresh-test hour within $0.001/MWh. The target always uses reported total LMP, so no target correction or test-driven model change was made. This is relevant regime context, not a causal explanation of model errors. See `reports/m3_extended_price_components.csv`.

Experiment `bfd93c246409ae6a`; selection lock `fd8d6a4c2366bbc4`. The portable HTML review embeds six figures; machine-readable tables and hashes are under `data/processed/m3_extended_v1/`.
