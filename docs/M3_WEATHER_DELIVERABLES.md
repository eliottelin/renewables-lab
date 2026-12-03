# Updated M3: the three requested improvements

## What changed

1. **Weather inputs:** original NOAA sunlight and temperature forecasts at three California proxy points, with source publication timestamps checked against issuance.
2. **Hourly models:** predict hourly prices and solar energy, then calculate capture value using predicted energy weights.
3. **Fresh test:** locked choices before retrieving October–November 2026 outcomes. All previous experiments are preserved.

The actual dashboard error was a cached old UI module in the running server, causing `cannot import name model_labels` and an older chart without XGBoost. The UI loader now refreshes changed UI helpers while excluding frozen model code. The same running localhost server was checked after the fix. Main charts show both XGBoost routes by default, with a Lines on chart selector and clickable legend to hide/show individual lines; repeated callout boxes and introductory paragraphs were removed.

## Open / run

```bash
.venv/bin/python scripts/run_dashboard.py
```

Open or refresh **http://127.0.0.1:8501**. Forecast results opens the updated October–November comparison. Blue is daily weather XGBoost; orange is hourly XGBoost; purple is observed; dashed is the simple forecast. **Try a model** fits one historical forecast on request. Methods and earlier studies are folded.

| Deliverable | Where |
|---|---|
| Updated visual report | `reports/m3_weather_review.html` |
| Findings / actual results | `reports/M3_WEATHER_FINDINGS.md` |
| Frozen method / source references | `docs/M3_WEATHER_PROTOCOL.md` |
| Weather extraction | `src/weather_inputs.py`, `scripts/fetch_weather.py` |
| Model experiment | `src/forecasting_weather.py`, `scripts/build_m3_weather.py` |
| Local data, predictions and lock | `data/processed/m3_weather_v1/` |
| Raw NOAA cache | `data/raw/weather/hrrr/` (live inputs may be cached locally, historical surface files were removed) |
| Fresh CAISO hourly data / quality | `data/processed/2026-10-01_2026-12-01/`; corresponding `reports/m1_...` files |
| Three figures | `reports/figures/m3_weather/` |

## Results in simple terms

On 60 observed fresh days, the simple forecast's average miss was **$10.86/MWh**. The preselected daily weather XGBoost model's was **$8.54**, about **21% lower**. The same daily XGBoost without weather scored **$10.94**; the hourly XGBoost route scored **$10.02**. Weather helped the point result; the hourly route did not improve on the daily weather model.

The gain was inconsistent: October MAE was $7.24 versus $13.03 for the simple forecast, while November was $9.94 versus $8.54. The paired interval [−1.17, 5.80] $/MWh includes no improvement. Two months and a missing fall-back daily target limit conclusions. These results do not establish dependable superiority. All rows use the same observed dates; missing actuals never become zero.

## Reproduce

The saved results are available in **Forecast results** when the processed cache is present. The [static forecast review](../reports/m3_weather_review.html) and Phase 1 briefing are bundled in Git. With the required local source files and `requirements-ml.txt` installed, the original offline build used these stages:

```bash
.venv/bin/python scripts/build_m3_weather.py --stage weather --offline
.venv/bin/python scripts/build_m3_weather.py --stage select
.venv/bin/python scripts/build_m3_weather.py --stage evaluate --offline
.venv/bin/python scripts/build_m3_weather.py --stage report
.venv/bin/python -m pytest -q
```

`select` verifies and reuses the existing immutable lock. The `--offline` full build reprocesses cached target and weather inputs and requires local source files. The historical HRRR surface files used for the original experiment are no longer in the working cache. Use the existing processed features and saved results for replay, or obtain inputs for a new build. Preserve the lock when evaluating the original test period. [Data cache](DATA_CACHE.md)

## Interpret / inspect

`predictions.csv`: daily predictions, actuals, feature cutoff, model-fit cutoff, eligible target counts, fallback flag and weather share. Models refit weekly; baselines update daily. `n_train` is usable daily target count; `n_price_hours` and `n_solar_hours` describe component-model samples.

`test_components.parquet`: hourly predicted price, predicted exported MWh and observed values for diagnosis. A nonpositive forecast energy denominator uses the named simple baseline and flags fallback (zero fallback days in this run).

`validation_scores.csv`, `scores.csv`, `monthly_scores.csv`: development, whole-test and monthly MAE/RMSE/bias. MAE is average miss size; RMSE emphasizes large misses; bias is prediction minus actual. Percent error reduction is not a percentage of correct predictions.

`selection_lock.json` / `experiment_manifest.json`: fixed choices, input/code/software hashes and output integrity. Weather JSON manifests record source URLs, SHA256, source Last-Modified and retrieval UTC for every original object. Late or missing weather is excluded. Development weather: 15,311/15,311 hours; fresh weather: 1,465/1,465 hours.

Original actual-price and generation revision vintages remain unverified under the D−3 readiness assumption. The weather proxies are regional. The hourly component ratio is an engineering estimate whose expected value can differ from expected daily capture price. See the [Phase 1 briefing](M4_DELIVERABLES.md) for the commercial walkthrough.
