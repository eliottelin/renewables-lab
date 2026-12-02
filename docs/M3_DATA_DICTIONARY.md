# M3 artifact dictionary

Folder: `data/processed/m3_2025_2026/`. Dates without offsets are **Pacific calendar date labels**, not UTC instants; `issued_at` includes the correct UTC offset. The source hourly index is timezone aware. Five-minute source MW becomes MWh using MW × 5/60 hours, then sums hourly. A delivery day can have 23, 24 or 25 hours. Negative prices are retained; actual capture requires complete usable generation and price coverage.

| File | Meaning |
|---|---|
| `selection_lock.json` | Pre-test settings, nine candidates, selected baseline/ML, protocol, UTC lock time and validation/code/input hashes. |
| `feature_audit.csv` | Every proposed feature's eligibility and reason; lagged candidates are excluded for unverified publication vintages. |
| `validation_features.csv` | 2025 calendar features, archived outcomes and rejected lag candidates. |
| `all_features_and_outcomes.csv` | Same audit dataset including the new test quarter; outcome columns are not prediction inputs. |
| `validation_candidates.csv` | Nine candidate daily forecasts used only for 2025 selection. |
| `selection_scores.csv` | Validation MAE/RMSE/bias and count for each candidate. |
| `test_predictions.csv` | Six frozen model/baseline configurations on the 2026 holdout. |
| `predictions.csv` | Selected two model families plus four baselines, validation and test together. |
| `scores.csv` | Metrics by partition/model on observed actual targets. |
| `monthly_scores.csv` | Chronological monthly error folds, including three test months. |
| `error_slices.csv` | Metrics by partition/model/retrospective regime, with n. |
| `ridge_coefficients.csv` | Standardized coefficients, validation-only August-training/September interpretation snapshot. |
| `forest_importance.csv` | September permutation mean/std MAE increase, 20 repeats. |
| `conclusion.json` | Locked-champion comparison, paired bootstrap interval, predeclared decision and sample counts. |
| `experiment_manifest.json` | Experiment ID, holdout ID, code/software versions and output SHA256 hashes. |

Forecast rows: `delivery_date` is day D; `issued_at` is 08:00 Pacific D−1; `training_cutoff` is D−3; `last_training_label` is the latest actually usable historical target; `n_train` counts usable labels. `prediction` and `actual` are $/MWh. Missing actual targets remain missing, never zero. `partition` separates validation/test. `month` is a reporting group. Models produce forecasts even when actual targets are unavailable; scores exclude those dates for all models.

Metrics: **MAE** = mean(abs(prediction−actual)); **RMSE** = sqrt(mean((prediction−actual)^2)); **bias** = mean(prediction−actual). All are $/MWh. `n` counts observed scored targets. `mae_improvement_pct` = 100 × (baseline MAE − ML MAE)/baseline MAE. Bootstrap error reduction is baseline absolute error minus ML absolute error: positive favors ML. The 95% interval uses 2,000 circular seven-calendar-day block resamples with seed 2025, preserving within-block temporal dependence. It is not an individual forecast interval.

Accepted features: `doy_sin/cos` encode seasonal position using the year's 365/366 days; `dow_sin/cos` encode weekday; `is_weekend` is 0/1; `delivery_hours` is known physical day length. All are known at issuance. Rejected lag candidates use three **calendar** days, preserving missing dates; `capture_mean7_lag3` uses a full seven-day window ending D−3. Baselines have their own explicit delayed-label rules in the protocol; trailing means use available eligible observations, so their window can span more than seven calendar days.

Error regimes: negative/nonnegative **daily capture**, any negative **hourly price**, and high solar exported energy (pre-test 75th percentile); DJF/MAM/JJA/SON are calendar seasons. These outcomes are never feature inputs. The quarter contains DJF/MAM only; no test claim for summer or autumn follows. Load is absent from the newly fetched holdout and remains missing in audit-only load fields; no load feature enters the model.
