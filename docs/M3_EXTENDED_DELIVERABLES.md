# Expanded M3 walkthrough

This extension tests the student's question: do longer histories and additional ML methods yield useful next-day solar capture-price skill? It preserves original M3, treats its inspected January–March 2026 results as development data, and uses April–September 2026 as a newly acquired final test. M4 remains pending.

## Deliverables

| Deliverable | Location | Use |
|---|---|---|
| Visual report | `reports/m3_extended_review.html` | Browser-readable standalone review with six embedded plots. |
| Family comparison detail | `reports/m3_extended_family_comparisons.csv` | Primary locked comparison plus explicitly exploratory, unadjusted intervals for every locked family representative. |
| Findings | `reports/M3_EXTENDED_FINDINGS.md` | Actual results, uncertainty, controlled history/input comparison and fixed June 15 example. |
| Dashboard | `app.py`, **Forecast results** tab | Explore fresh-test months separately from the original M3 tab and 2025 market sidebar. |
| Protocol / research references | `docs/M3_EXTENDED_PROTOCOL.md` | Methods, information sets, finite search, fresh-test boundary and conclusions allowed. |
| Data/model definitions | `docs/M3_EXTENDED_MODEL_CARD.md` | Feature, timing, baseline, model and metric assumptions. |
| Source-quality report | `reports/m1_2023-10-01_2025-01-01.md` and fresh-test M1 report | The reused ingestion pipeline's missingness, DST and raw provenance checks. |
| New raw/processed source data | `data/raw/caiso/`; `data/processed/2023-10-01_2025-01-01/`; `data/processed/2026-04-01_2026-10-01/` | Locally cached source bytes and integrated hourly observations. These are ignored by Git. |
| Experiment artifacts | `data/processed/m3_extended_v1/` | CSV predictions/scores/feature audit, immutable selection lock and output manifest. |
| Reusable model code | `src/forecasting_extended.py` | Causal features, training-only preprocessing, model selection, daily refits and scoring. Original `src/forecasting.py` stays unchanged. |
| Price component check | `reports/m3_extended_price_components.csv` | Reconciles reported LMP to four components, including separately reported GHG from May 2026. The target uses total LMP directly. |
| Interpretation | `reports/m3_extended_feature_importance.csv`; `reports/figures/m3_extended/` | Validation-only shuffle importance and six PNGs. Model reliance, not causation. |
| Environment | `reports/m3_extended_environment.txt` | Installed package versions used by this experiment, not a clean-environment guarantee. |

## Commands

From the project folder:

```bash
.venv/bin/python -m pip install -r requirements-ml.txt
.venv/bin/python scripts/run_dashboard.py
```

Open **http://127.0.0.1:8501** and select **Forecast results**. Ctrl+C stops the server. On this Mac, XGBoost required the native OpenMP runtime (`brew install libomp`); installing its Python wheel alone was insufficient. The runtime was installed with approval, then all model families were fit-tested. The code uses the standard XGBoost import after installing its required runtime.

Rebuild from saved caches without retuning:

```bash
.venv/bin/python scripts/build_m3_extended.py --offline
.venv/bin/python -m pytest -q
```

Stages are `history`, `select`, `fetch`, `evaluate`, `report`. `select` reuses/verifies its existing lock; `fetch` requires a lock before new test retrieval. `--stage report` regenerates only the review/interpretation. Never remove the lock to search on the test. A code-only checkout requires the ignored M1/M2/original M3 source caches before these commands can reproduce the full study.

## Interpret the results in this order

1. Compare the **validation-selected** archived-history model and baseline on fresh-test MAE. Lower is better; the percentage is reduction in error relative to a named baseline, not a percentage of forecasts that are “correct.”
2. Read the paired interval and month wins. An uncertain average gain or one successful month does not establish repeatability. The interval is not tomorrow's price range.
3. Inspect the **controlled history/features table**. The same ridge settings and dates test whether older history helped and whether delayed past information helped beyond calendar features. History windows overlap and are not independent experiments.
4. Check errors on negative-capture and high-output days with sample counts. The sign table distinguishes negative-day recall and precision; a classifier always predicting nonnegative can have a misleadingly high overall accuracy.
5. Read the fixed June 15 briefing example. It shows how a market analyst would compare an issued forecast with a baseline and later observed value. No project-specific revenue or trading recommendation follows.
6. Keep the archived-readiness caveat attached to all lag-feature results: D−3 event timing is enforced, but original publication/revision vintages were not recovered.

## Main CSV columns

`delivery_date`: Pacific calendar delivery date D. `issued_at`: offset-aware 08:00 D−1. `training_cutoff`: D−3; `last_training_label`: latest usable training target; `n_train`: target count (ensemble row reports minimum among members, whose windows are recorded in the lock). `family` and `track`: algorithm and calendar/conditional-archived information set. `window_days`: rolling calendar window, blank means all available (ensemble row intentionally blank). `prediction`/`actual`: daily capture, $/MWh. Missing actuals remain missing for every model. `partition`: development or test.

`scores.csv` reports n, MAE, RMSE and bias (prediction−actual). `monthly_scores.csv` reports monthly folds. `history_feature_comparison.csv` keeps matched ridge alpha=100 controls. `error_slices.csv` reports overlapping retrospective regimes; `regime_coverage.csv` explicitly includes n=0 slices. `negative_sign_scores.csv` gives negative class counts/precision/recall. `candidate_scores_and_configs.csv` is development selection evidence. `selection_lock.json` records all fixed choices, ensemble members, input/software/code hashes and lock time. `experiment_manifest.json` records final test ID and output hashes. `all_features_and_outcomes.csv` includes audit-only actual fields that never enter forecasts directly; accepted feature whitelists appear in the protocol and feature audit.

## Recorded result

The locked two-year ridge model and selected latest/weekly blend both scored about $9.12/MWh fresh-test MAE. The ridge won 13/15 development months but only 3/6 test months; its paired interval includes zero. XGBoost's locked representative had the lowest observed test MAE ($8.37/MWh; 8.2% below the selected baseline), but its exploratory unadjusted error-reduction interval [−0.67, 2.30] $/MWh also spans zero. It is promising, not independently confirmed as an overall winner. Do not substitute it into the primary result after reviewing test rankings.

## Interactive replay and simplified navigation

The dashboard now has three main views: **Forecast results**, **Try a model**, and **Explore the market**. See [Dashboard quick guide](DASHBOARD_GUIDE.md). XGBoost is on the default chart and in the static prediction/monthly figures; its exploratory status remains explicit. Detailed tables and technical methods are folded by default.

**Try a model** runs actual fitting only when requested, using saved configurations and the integrity-checked daily dataset. It masks actuals after D−3 before feature construction, fits preprocessing/model on earlier observations, and checks parity with saved predictions. It needs ML dependencies and the local processed experiment bundle; it does not re-download sources or re-aggregate the hourly dataset on each click. Result revelation is a teaching control, not a new blind test. The earlier Q1 experiment is under Forecast results → Earlier experiment. Market date errors no longer block forecast or replay views.
