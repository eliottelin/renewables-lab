# M1 hourly dataset dictionary

One row represents one UTC hour. Ranges are specified using Pacific calendar dates, inclusive start and exclusive end. Read with `pandas.read_parquet`; timezone information is preserved.

| Field | Unit / type | Definition |
|---|---|---|
| `interval_start_utc` (index) | timezone-aware UTC timestamp | Unique start of the one-hour interval, retained even if observations are missing. |
| `interval_start_local` | timezone-aware Pacific timestamp | Same instant in America/Los_Angeles, with its historical UTC offset. |
| `solar_observations`, `wind_observations` | integer 0–12 | Number of finite five-minute source values in the hour for the specified technology. |
| `solar_complete`, `wind_complete` | boolean | Exactly 12 finite observations, whether positive, negative, or zero. |
| `solar_negative_intervals`, `wind_negative_intervals` | integer 0–12 | Count of negative source MW readings within the hour. Missing values do not count as negative. |
| `solar_mwh_signed`, `wind_mwh_signed` | MWh, nullable | Sum of signed average MW × 5/60 hours, only for complete hours. Preserves negative readings. |
| `solar_mwh_export`, `wind_mwh_export` | MWh, nullable | Sum of max(reported MW, 0) × 5/60 at the five-minute level. Available for all complete hours, including those containing negative readings. Export proxy from aggregate output, not reconstructed plant gross generation. |
| `solar_mwh_import`, `wind_mwh_import` | MWh, nullable | Sum of max(−reported MW, 0) × 5/60. Positive magnitude of the negative part of aggregate output. Export minus import equals signed MWh. |
| `solar_mwh`, `wind_mwh` | MWh, nullable | Compatibility aliases of the explicit `*_mwh_export` columns, selected for headline capture-price weights. |
| `solar_zero_output`, `wind_zero_output` | boolean | Export proxy is exactly zero with complete observations; may include negative signed output. Missing energy is not zero. |
| `lmp_usd_per_mwh` | $/MWh, nullable | Total SP15 day-ahead LMP. Negative values retained. Nonfinite or missing values become null. |
| `energy_price` | $/MWh, nullable | System marginal energy component (raw `MCE`). |
| `congestion_price` | $/MWh, nullable | Marginal congestion component (raw `MCC`). |
| `loss_price` | $/MWh, nullable | Marginal transmission loss component (raw `MCL`); can be negative. |
| `ghg_price` | $/MWh, nullable, if supplied | Raw `MGHG` component. No claim that it is nonzero or separately incremental in every report. |
| `price_available` | boolean | Total LMP is finite. |
| `negative_price` | boolean | Total LMP is below zero; missing price yields false, so check `price_available` too. |
| `price_outlier_review` | boolean | Absolute LMP exceeds the documented diagnostic threshold of $1,000/MWh. No automatic removal. |
| `price_component_residual` | $/MWh, nullable, if components supplied | Total LMP minus energy, congestion, and loss components. Null if any of those components is missing; rounding can cause tiny nonzero residuals. |
| `solar_usable`, `wind_usable` | boolean | Export-proxy MWh and total price are available. Negative readings or prices do not invalidate a complete hour. Full daily/monthly coverage and positive total exports are checked separately for ratios. |

Only raw `Solar`/`Wind` fields contribute to their respective energy columns; no battery, hybrid, imports, or aggregate total is added. A full calendar's expected rows are not evidence of full observation coverage. Missing generation/price remains explicit.

Raw fuel fields remain unchanged in cached CSVs, including all other fuel types. Raw price ZIPs retain original CSV labels and all returned components. Units and interpretation: [DATA_METHOD.md](DATA_METHOD.md). No load, weather, curtailment, generation forecast, model target, capture price, or project revenue column is constructed in M1.

## User-authorized value comparison outputs

`scripts/compare_values.py` writes `daily_values.csv`, `monthly_values.csv`, and `value_manifest.json` beside the hourly dataset. Each CSV row identifies `period`, `technology`, `expected_hours`, `available_hours`, and `coverage`. `export_mwh`, `import_mwh`, and `net_mwh` are period energy totals; `export_value_usd` and `net_value_usd` are illustrative benchmark dollar numerators, not actual revenue. `export_capture_price` is the headline $/MWh ratio; `net_value_per_net_mwh` is the signed sensitivity in $/net MWh. `difference_usd_per_mwh` is signed sensitivity minus headline. `status` and `net_status` explain unavailable/incomplete/zero-denominator results. Full periods are required; no silently reduced coverage. See the method for near-cancellation guards.
