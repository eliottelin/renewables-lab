# M3 follow-up: archived weather, hourly components, fresh confirmation

Authorized 2026-12-01: investigate the running-dashboard error first, reduce on-screen text, then implement all three suggested improvements. The original and expanded M3 experiments remain immutable. The live server's mixed cached UI modules caused the model_labels ImportError and older chart; the UI refresh helper fixes that separately from model work.

## Fixed question and splits

Same target: daily solar export-only capture price, CAISO-wide positive aggregate output weighted at reported SP15 day-ahead total LMP, $/MWh. Retain negative prices. Five-minute MW × 5/60 hours → hourly MWh. No actual delivery-day generation weights are used to make a component-model prediction.

Issue 08:00 America/Los_Angeles D−1; actual-based features/labels through D−3, retaining the prior archived-label readiness/revision caveat. Weather uses the original **12 UTC forecast run on D−1**, not analysis/reanalysis or stitched latest-model data. Every required NOAA Zarr object must have a source Last-Modified timestamp no later than issuance. Late, missing or revised-after-cutoff objects are excluded, not treated as available. Run initialization alone is not proof of publication. Source weather bytes, SHA256, source Last-Modified, retrieval UTC and URLs are cached. Source NOAA forecast data published before issuance materially improves the input audit; it does not certify vintages of our actual generation/price labels.

Weather coverage: January 2025–September 2026 development (638 calendar days). Warm-up January–June 2025; validation July 2025–September 2026 (15 monthly folds). This deliberately uses inspected prior test outcomes only as development data now. Do not call those old periods untouched. The new test is **October 1–November 30, 2026**, 61 calendar dates, never previously downloaded/inspected here at protocol creation. Freeze model/baseline choices and code before retrieving any new test target or weather source. Two fresh months provide limited confirmation, not a claim of broad repeatability.

## Improvement 1: issued weather inputs

Use NOAA HRRR Zarr forecast data (`fcst`, not `anl`), surface DSWRF (W/m²) and 2 m temperature (K converted to °C), with three fixed equal-weight California proxies: Kern (35.37,−119.02), Mojave (34.58,−118.12), Imperial (32.85,−115.57). These are regional proxies, not capacity-weighted plant weather or a true CAISO load forecast. Two spatial tiles cover these points. Use the publisher's Lambert conformal grid and nearest grid point; preserve projection/grid metadata.

Read actual forecast valid times from source CF time arrays. Map forecast valid times to delivery interval ends. Native DSWRF is instantaneous (checked against NOAA's original GRIB index), so component models approximate hourly mean irradiance using adjacent forecast endpoints within the same run/day. The first local-midnight interval uses its endpoint twice; irradiance there is normally zero. This is a proxy, not a certified measured radiation integral. Temperature uses the interval-end forecast. The 48-hour 12 UTC run covers all next-day Pacific delivery hours, including DST. Verify units, run/valid-time consistency, finite ranges and object-publication deadlines. Missing weather remains missing, with availability indicators and training-only imputation; no test date is dropped solely because weather is unavailable.

Daily weather inputs: per-region mean/peak irradiance and mean/max temperature, plus equal-proxy means and availability share. Official CAISO next-day load/renewable CSVs lacking original issue/revision fields remain excluded; we do not invent timestamps. Weather inputs and our own predicted solar profile implement the new input route without claiming all desired external forecasts were recovered.

## Improvement 2: hourly price and generation models

Fit price and exported-solar-energy regressors separately using hourly calendar fields, delayed actual daily context, same-local-hour price/solar lags D−3 and D−7, and eligible forecast weather. Train only on hours with eligible observed target labels. Each model's imputer/scaler fits within its training window. Duplicate local-hour lag values are averaged within the known historical local date/hour; unavailable solar values stay missing. There is no positional shift across DST.

Predict all delivery-day hourly prices and solar MWh. Prices remain signed; predicted exported solar is constrained nonnegative, with known zero forecast irradiance enforcing zero only when every proxy is finite and nonpositive. Calculate predicted capture = sum(predicted solar MWh × predicted price)/sum(predicted solar MWh). This plug-in ratio is not generally the conditional expectation of the actual ratio; price/generation dependence and forecast error remain limitations. If predicted solar denominator is nonpositive, use the named simple daily baseline as an explicitly counted fallback, never a zero actual.

## Finite models and refitting

Use existing ridge alpha=100 and XGBoost depth=2 / 200 trees / learning-rate=.05 / min-child=10 / lambda=10 / row+feature subsampling=.8 / seed=2025. Candidate set: daily archived-only ridge and XGBoost controls; daily weather-augmented ridge and XGBoost; hourly-component ridge and XGBoost; a fixed 50/50 daily-weather-XGBoost / hourly-XGBoost combination. All seven candidates use the same training start and 730-calendar-day maximum history. Fixed six earlier baselines remain competitors; choose baseline and ML champion by validation MAE only. No new hyperparameter search or test-dependent blending.

Refit learned models on the first forecast date and then weekly (every seven delivery dates), using labels through that refit's D−3 cutoff; predict each day with its own issuance-eligible weather and delayed features. Baselines update daily. Weekly refitting limits compute and represents a realistic update schedule; it is not described as daily refitting. A new period's first forecast starts a refit. Earlier test labels may enter subsequent fits after the same delay.

## Improvement 3: honest fresh evaluation

The lock contains candidate settings, selected baseline/champion, validation results/hashes, source IDs, weather manifest, software versions and model code hashes. Existing Oct–Nov raw target files before an initial lock invalidate the fresh-acquisition claim. Verify every new raw retrieval timestamp after the lock. Preserve all prior experiment artifacts.

Score every model on common observed actual days; incomplete targets (including unresolved fall-back fuel labels) remain missing for all, not zero. Report MAE, RMSE, bias, sample count, weather availability and denominator-fallback counts; monthly MAE and paired seven-calendar-day block-bootstrap 95% intervals, 2,000 resamples/seed 2025. Primary conclusion concerns the **validation-selected** model versus **validation-selected** baseline. Predeclare useful-evidence criteria: ≥5% test MAE reduction, paired interval lower bound >0 and lower MAE in both fresh months. Even meeting them is provisional given two months. Report all seven candidates descriptively without promoting the best test row. Negative or uncertain results are acceptable; stop after this finite test.

## Sources

- [NOAA HRRR archive](https://rapidrefresh.noaa.gov/hrrr/) and [dataset registry](https://registry.opendata.aws/noaa-hrrr-pds/): operational forecast archive, public use with attribution.
- [Archive publisher's loading guide](https://mesowest.utah.edu/html/hrrr/zarr_documentation/html/python_data_loading.html): forecast Zarr layout, chunks, grid projection and CF coordinates.
- [Open-Meteo single-runs documentation](https://open-meteo.com/en/docs/single-runs-api): explicitly distinguishes initialization from availability and describes retrospective hindcasts in part of its ECMWF history. Those hindcasts are not substituted for original as-of forecasts here.

No NOAA endorsement is implied. M4 remains pending.
