# Tomorrow forecast

Open **Try a model → Predict → Tomorrow**. Choose one or more models, set the number of calendar days in the training window, and press **Run forecast**. Each fit uses actual history through delivery day minus three days.

Past-values models can run as soon as their actual history is available. Models with weather check for the original HRRR 12 UTC run after 08:00 Pacific. The app checks the University of Utah Zarr archive first and reads the equivalent native NOAA GRIB2 files if the Zarr run is missing, late, or incomplete. It requires complete hourly temperature and solar radiation at the same grid cells used for training, with source publication by 08:00 Pacific. When neither feed supplies eligible weather, the weather model shows its availability status. Any selected past-values models and the simple forecast appear alongside it.

The weather result shows its source and run hour. The forecast carries the actual generation time. Download the table from the result or find its saved forecasts, data and source records under `data/processed/live_forecasts/YYYY-MM-DD/guided/`. Each run has its own timestamped folder.

## Earlier live example

Generated December 1, 2026 at 16:25 Pacific for **December 2**. The archive returned HTTP 404 for that day's required weather metadata. The explicitly labeled past-values XGBoost forecast is **$16.99/MWh**, versus **$15.89/MWh** simple forecast, with actual history through November 29 and 696 training days. These are prospective estimates; the observed December 2 target is not known or used.

## Earlier automatic-mode records

`data/processed/live_forecasts/YYYY-MM-DD/forecast.json` is the latest successful result. Each generation keeps an immutable timestamped `runs/` subdirectory with forecast JSON, model inputs and source metadata. SHA256 verifies saved input snapshots. `last_attempt.json` throttles failures. Newly downloaded source bytes/quality reports stay in the isolated ignored `data/processed/live_workspace/`; the original experiment is unchanged.

The service verifies the frozen experiment, code/software versions and historical input hashes before fitting. No parameter selection or test-result editing occurs. New actual days are acquired only through D−3; required weather for new training days is retrieved from original runs. Existing raw caches prevent repeat downloads. More than 90 days of missing history needs a separate backfill, and the UI reports that limit.

## Interpretation

Capture price is the solar-energy-weighted SP15 hub price ($/MWh), an illustrative system benchmark rather than plant revenue. Negative prices remain valid. Actual historical revision/publication vintages remain unverified; D−3 readiness remains an assumption. Weather publication checks do not resolve actual-label revisions. Data acquired after 08:00 is known at the actual generation time, not claimed to have been known at 08:00.

This feature starts a prospective forecast record. It does not establish live prediction accuracy. Daily live refits and any missing-weather fallback differ from the selected weekly weather experiment; assess these forecasts prospectively against their saved simple baseline as observations become available. No trading or automated decisions are performed.
