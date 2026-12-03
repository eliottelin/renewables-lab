# Guided forecasting

Open **Try a model** and pick a path.

| Path | Steps |
|---|---|
| **Predict → Tomorrow** | Choose models → set training days → **Run forecast**. |
| **Compare forecasts** | Choose models → select the evaluation date range → set training days → **Run comparison**. A one-day range works for a single historical forecast. |

Both paths include the simple forecast for comparison. The slider sets **calendar days**. Gaps in archived inputs can leave fewer usable training days, and each fit needs at least 120. Past-values models use cached history starting in October 2023. Weather models require complete original forecasts, available from January 2025 in the historical archive. Earlier hourly and blend models can still be tried through **Saved experiment replay**.

## Training and evaluation dates

The app fits each model once using the same eligible training rows. The training window ends three calendar days before the first evaluation date. During evaluation, each forecast uses the lagged values available through its own three-day cutoff. Weather models need complete weather, so selecting one limits all models to the common training and evaluation dates. The preview shows how many days will be used. Missing observations stay out of scoring. Original publication and revision timing for archived market actuals remains an assumption.

## Read the results

**MAE** is the typical size of a forecast miss in dollars per megawatt-hour. **RMSE** gives large misses more weight. Both use the same evaluation days for all models and the simple forecast.

After **Run comparison**, choose **Compare training sizes**. It fits several history lengths around your selection and plots MAE against the number of observed training days. The dashed line is the simple forecast. A decrease shows that extra history helped on those evaluation dates. A flat or rising line means the added history offered little benefit or hurt in that run. These comparisons use already-inspected dates.

## Date controls elsewhere

**Forecast results** displays saved study predictions. The final test covers October–November 2026. The full history begins in July 2025 and includes model development. Press **Apply dates** to update the chart and error cards together. **Explore the market** has its own sidebar dates for cached hourly prices and generation. SP15 coverage is broader than NP15, ZP26 and demand coverage.
