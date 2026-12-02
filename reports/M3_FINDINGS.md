# M3 — Does ML improve tomorrow's solar capture-price forecast?

The locked random_forest model **did not establish material, repeatable improvement** against the validation-selected trailing_7 baseline. On 90 scored delivery days in January–March 2026, baseline MAE was **$10.62/MWh** and ML MAE **$9.93/MWh**: 6.5% error reduction (a negative number means worse). ML won 8 of nine validation months. The paired seven-day block-bootstrap 95% interval for average error reduction was **[-2.83, 4.36] $/MWh**. It is not a daily prediction interval.

The latest-eligible-value baseline had lower test MAE ($9.45/MWh) than the forest; it was not the validation-selected comparator. We report it without switching the locked comparison after seeing test results. Forest March MAE was $11.86/MWh versus $6.08 for trailing-seven, and its quarter bias was −$5.01/MWh. Average improvement therefore hides important failures.

The target is sum(export MWh × SP15 day-ahead price)/sum(export MWh) for one Pacific delivery day. Five-minute MW is integrated using 5/60 hours; negative prices stay signed. Forecasts issue at 08:00 Pacific on D−1. Training labels end at D−3; known calendar features are the only ML inputs. We compared four historical/seasonal baselines, ridge and random forest, with daily expanding-window fits. Choices were locked using April–December 2025 validation before retrieving new 2026 test data. Earlier test outcomes enter later fits only after the same delay.

## How to read the results

Start with held-out MAE: the average absolute miss in $/MWh. RMSE penalizes occasional large misses more heavily; signed bias is prediction minus actual. Compare the fixed baseline and ML champion, then inspect monthly and regime errors with their sample counts. A good-looking line or a single successful day does not demonstrate an improvement.

## Realistic historical scenario

On January 14, 2026 at 08:00 Pacific, an analyst preparing a next-day solar market-value briefing would have seen a January 15 estimate of **$14.72/MWh** from ML versus **$14.14/MWh** from the baseline, using training labels no later than January 12. The subsequently observed benchmark was **$6.77/MWh**. Absolute misses were $7.94/MWh and $7.37/MWh respectively. This preselected example illustrates reading a forecast, not evidence of profitability. For an assumed 1,000 MWh, each $1/MWh forecast miss corresponds arithmetically to $1,000 in benchmark value; plant shape, node, contracts and settlement can differ.

## Limits

Only one training-year seasonal cycle and one held-out quarter are available. Archived target readiness and revisions are unverified: this is not a certified point-in-time backtest. Lagged price/load/output candidates were audited and excluded for that reason. Negative-price and high-output error slices are diagnostic associations, not causal findings. Calendar-only inputs cannot anticipate tomorrow's cloud cover or grid conditions. The benchmark combines system solar with a hub price, not actual plant revenue. No daily prediction intervals or live forecast are provided. XGBoost was deliberately deferred. M4 has not begun.

The test has 23 negative-capture days and 35 days with any negative hourly price. No test day exceeded the pre-test high-output threshold (204,404 MWh/day), so that test slice has **n=0** and no estimable error. Validation has 91 such days. Mean exported solar energy is 131,551 MWh/day in the winter/early-spring test versus 156,868 in full-year 2025; mean target is $11.43 versus $15.06/MWh. This is a sample/season shift, not evidence of a causal change or year-over-year trend. See `reports/m3_data_context.csv`.

Experiment: `e2dd8c1bb043b1f1`. Protocol and references: [M3_PROTOCOL](../docs/M3_PROTOCOL.md).
