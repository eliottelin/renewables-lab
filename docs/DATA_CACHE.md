# Dashboard data and cache

Downloaded source files live in `data/raw/`. Validated market tables, weather features, model results, and recent live runs live in `data/processed/`. Git tracks selected evidence and scenario tables under `reports/`.

## What each view uses

| Feature | Inputs |
|---|---|
| Explore the market and Battery scenarios | Local hourly market tables. Dates vary by source and hub. |
| Compare forecasts, Forecast results, and Predict next year | Processed histories, weather features, or saved predictions. |
| Predict tomorrow | Processed training history and recent CAISO and NOAA inputs. The app can request recent inputs and cache them on a forecast run. Solar can fall back to the past-values model when weather is unavailable. |
| Project valuation and Forecast project years | Editable assumptions and bundled Cambium and annual-history tables. |
| Advisory examples | The public hourly example and the bundled investment assumptions. |

See the [dashboard guide](DASHBOARD_GUIDE.md) for navigation and the [live forecast method](LIVE_FORECAST.md) for input timing.

## Historical rebuilds

The optional Phase 1 recovery archive was removed on December 3, 2026. The processed weather features and saved results remain in the local working cache. An exact rebuild from the original raw HRRR files is no longer available from this workspace. A fresh download can differ in source revisions and retrieval timestamps.

The [market build](M2_DELIVERABLES.md) and [weather build](M3_WEATHER_DELIVERABLES.md) describe their public inputs and acquisition commands. Rebuilding the weather dataset can require several GiB of downloads. For a demo using only Git files, use the [briefing evidence snapshot](M4_DELIVERABLES.md#reproduce-the-briefing) or the [advisory examples](../advisory/README.md#tools).
