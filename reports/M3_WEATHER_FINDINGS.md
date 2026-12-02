# M3: weather inputs, hourly forecasts, fresh test

**Weather XGBoost did not establish a dependable advantage.** On 60 observed October–November 2026 days, its average absolute error was **$8.54/MWh**, versus **$10.86/MWh** for the development-selected simple forecast (Recent + weekly blend): **21.4% error reduction**. Paired seven-day block-bootstrap 95% interval for average error reduction: **[-1.17, 5.80] $/MWh**. It won 1/2 fresh months. Two months are limited confirmation even if criteria pass.

## The three improvements

1. **Better inputs:** Original NOAA HRRR forecasts for sunlight and temperature at three fixed California proxy locations. Required source objects were published no later than 08:00 Pacific D−1, verified against source Last-Modified timestamps. Missing/late weather is excluded and imputed from training data only. Mean complete-weather share on test hours: 100.0%. This is weather-proxy coverage, not verified actual-generation publication vintages. Official load/solar forecast files without original timestamps remain excluded.
2. **Hourly route:** Separate regressors predict hourly SP15 total prices and exported solar MWh. Forecast capture uses predicted energy weights; actual next-day generation never enters the calculation. Negative predicted prices are retained. Predicted exported solar is nonnegative; a nonpositive predicted daily energy denominator invokes the named baseline with an explicit fallback flag.
3. **Fresh evaluation:** Choices were frozen before new October–November target/weather acquisition. Earlier inspected periods are development data. Seven fixed learners, six baselines, weekly refits, common observed scoring dates; no search until a model wins.

## Did these changes help?

Daily XGBoost without new weather: **$10.94/MWh MAE**. With weather: **$8.54**, a 21.9% change in average error (negative means worse). Hourly price/solar XGBoost: **$10.02**, 17.3% higher than the daily weather route. The hourly route also changes target granularity and feature representation; this is a route comparison, not a pure causal effect of aggregation. All routes share the same period and eligible input rules. These descriptive comparisons do not replace the primary preselected comparison.

A forecast is not “correct” or “wrong” by one universal percentage. MAE measures the average miss; RMSE weights large misses more; bias is prediction minus observed. Lower is better for MAE/RMSE. The bootstrap interval concerns comparative average error, not tomorrow's possible price range.

## Fixed example: October 15

Issued October 14 at 08:00 Pacific: daily weather XGBoost **$20.19/MWh**, hourly XGBoost **$29.34**, simple forecast **$36.37**; later observed **$13.90**. The hourly figure shows the two forecast components. A single good/bad day does not establish overall superiority.

## Limits and provenance

Raw five-minute generation remains signed; headline exported energy is integrated from positive aggregate output using MW × 5/60 hours. Targets retain negative LMPs. Source/fall-back gaps are not filled as actuals. The price target is reported total LMP, including the separate GHG component in the post-May market. This system-generation/hub-price combination is a benchmark, not a specific plant's revenue.

Actual-based history uses the original D−3 readiness/revision assumption. NOAA weather publication times are checked, but this does not recover original actual-price/fuel vintages. Proxy weather is not capacity-weighted solar weather or a true load forecast. The component ratio is an engineering estimate, not generally the conditional expectation of a random ratio. Weekly refits and a two-month test limit inference. Model selection used development MAE only; test-family rankings are descriptive.

Protocol and source references: [M3_WEATHER_PROTOCOL](../docs/M3_WEATHER_PROTOCOL.md). Source [NOAA HRRR archive](https://rapidrefresh.noaa.gov/hrrr/); no NOAA endorsement implied. Locked 2026-12-01T23:58:23.338835+00:00; experiment `3fd9413ce0c8b945`. All previous M3 studies remain unchanged. M4 remains pending.
