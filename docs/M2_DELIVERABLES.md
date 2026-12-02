# M2 deliverables: where to start, run commands, and interpretation

Updated November 30, 2026. M2 covers historical capture values, benchmarks, regimes, hub sensitivity, a source comparison, and a local dashboard. It does not train models or evaluate forecasting skill.

## Start here

1. Open [m2_review.html](../reports/m2_review.html) in a web browser for the formulas, hand example, calendar-month tables, six plots and findings memo. It embeds the figures and needs no running Python session.
2. Read [M2_FINDINGS.md](../reports/M2_FINDINGS.md), the one-page evidence-backed memo. It identifies observations, comparison populations, and limitations rather than attributing causes.
3. Start [scripts/run_dashboard.py](../scripts/run_dashboard.py) with VS Code's **Run Python File in Terminal**, using `.venv`. Open **http://127.0.0.1:8501** after the server starts. Ctrl+C in that terminal stops it. This runs locally and does not publish the project.
4. Read [M2_METHOD.md](M2_METHOD.md) for formulas/coverage rules, [M2_DATA_DICTIONARY.md](M2_DATA_DICTIONARY.md) for column definitions, and [M2_SOURCE_COMPARISON.md](M2_SOURCE_COMPARISON.md) for the Berkeley Lab comparison.

## Dashboard controls

- **Technology** selects solar or wind. **Price hub** selects SP15, NP15 or ZP26 while holding CAISO-wide generation fixed.
- **Date range** offers all twelve months, **Full year 2025**, and **Custom dates**. Separate **Start date (Pacific)** and **End date (Pacific)** controls are always editable; editing either switches to Custom dates. Both dates are inclusive and persist when other filters change. The initial view is June 1–30, 2025. The overview's horizontal axis is explicitly UTC to avoid browser-dependent local clock labels.
- **Explore the market → Market activity** shows energy per hourly interval (MWh), system load (MW), and day-ahead prices ($/MWh) on separate axes. Do not sum load MW into generation MWh.
- **Capture values** shows headline export capture, signed-net sensitivity, flat-price benchmarks, dollar discounts and guarded ratios. Switch daily/monthly aggregation and download the displayed table as CSV.
- **Regimes and sensitivity** diagnoses selected-window negative-price exposure, then provides clearly labeled full-2025 hub and high-output-day context. Those annual context displays do not change with the date filter; the selected-window exposure does.
- Missing capture values are shown as unavailable, not zero. November has 719/721 identified complete generation hours, so its monthly ratio is unavailable. A partial calendar month selected through the controls is also unavailable in the monthly table, even if an exact selected-window card is valid.

## Deliverable map

| Artifact | Location | Purpose |
|---|---|---|
| Local interactive dashboard | `app.py`; launcher `scripts/run_dashboard.py` | Cached, integrity-checked market overview and capture analysis with date/technology/hub controls |
| Standalone reading copy | `reports/m2_review.html` | Shareable HTML with six embedded figures and tables; no server needed |
| Findings memo | `reports/M2_FINDINGS.md` | Four evidence-backed observations, external context, limitations and next research decision |
| Static figures | `reports/figures/m2/01_monthly_capture.png` through `06_seasonal_capture.png` | Monthly prices/capture, hourly generation/load/price profiles, high-output association, negative exposure, hub sensitivity, seasonal capture |
| Main analysis dataset | `data/processed/m2_2025/analysis_hourly.parquet` | M1 generation/SP15 plus load MW and NP15/ZP26 prices, indexed in UTC |
| Period results | `daily_capture.csv`, `monthly_capture.csv`, `seasonal_capture.csv` in the same folder | Both value definitions, benchmark prices, dollar/percent discounts, ratios, coverage/status |
| Diagnostics | `negative_exposure.csv`, `high_output_days.csv` in the same folder | Explicit matched-hour exposure and retrospective complete-day comparisons |
| Provenance | `inputs_manifest.json`, `analysis_manifest.json` in the same folder; `reports/m2_build_manifest.json` | Supplementary-input/code versions and input/output/report checksums |
| External comparison | `docs/M2_SOURCE_COMPARISON.md`; `lbl_reference.csv` | Reference workbook cells and why methods/periods do not match exactly |
| Raw additions | `data/raw/caiso/demand/`, `data/raw/caiso/other_hubs/`, `data/raw/external/` | Original demand CSVs, two-hub price ZIPs, workbook and retrieval/checksum sidecars; Git-ignored |
| Reusable implementation | `src/m2_data.py`, `src/m2_analysis.py`, `src/m2_reference.py`, `src/m2_report.py` | Acquisition, deterministic analysis, reference extraction, and report generation |

The raw and processed datasets are local and Git-ignored, like M1. The code alone does not carry them to a different computer.

## Regenerate and verify

The current `.venv` has Streamlit and Plotly installed. For another environment, install the dashboard requirements; no scikit-learn/XGBoost packages are necessary for M2.

```bash
.venv/bin/python -m pip install -r requirements-dashboard.txt

# Reconstruct supplementary inputs from their cached raw files, with no HTTP.
.venv/bin/python scripts/fetch_m2_inputs.py --offline

# Rebuild all M2 tables, figures, memo, and static HTML from the cached inputs.
.venv/bin/python scripts/build_m2.py

# Start the local dashboard, then open http://127.0.0.1:8501.
.venv/bin/python scripts/run_dashboard.py

# Run core calculations and local dashboard integration tests.
.venv/bin/python -m pytest -q
```

On a new computer, first recreate M1 using its guide, then run `fetch_m2_inputs.py` without `--offline` to download the added demand/hub/reference inputs. It uses paced requests, timeouts, retries, caches, and metadata for CAISO. Rebuilding/using the dashboard itself makes no source requests. Later source revisions may change results; do not use `--refresh` or replace original bytes unintentionally. Checksum/code mismatches require rebuilding rather than bypassing validation.

Dashboard tests are skipped on code-only checkouts without local M2 data or Streamlit; the delivered local-data validation ran them. Plot checks inspect generated figures, while deterministic tests check arithmetic, guards, time alignment and incomplete periods. App tests check filter behavior and display values; a localhost server health check is additional startup validation, not a claim of browser automation.

## Interpretation checkpoint

June's solar export capture is **$14.01/MWh**, compared with a **$27.53/MWh** flat-price benchmark: a **$13.52/MWh discount**, or **49.1%**. Wind's **$29.97/MWh** is above that benchmark, so its dollar discount is negative—a premium. Ratios/percent discounts are hidden when the benchmark is ≤$1/MWh; dollar differences remain available. A negative solar capture price in March or April is retained and can make the percent discount exceed 100%.

The headline uses positive reported aggregate output. Signed sensitivity prices imports and exports at the same hub, an explicit assumption rather than actual bills. Export capture, average market price, energy value, capacity value and PPA revenue are different quantities. Berkeley Lab's annual reference is a contextual comparison, not an accuracy target for this pipeline.

High-output-day groups, seasonal profiles and load colors are associations; other conditions vary and no causal design has been applied. No curtailment series was acquired. Missing DST hours, source-vintage gaps, provisional interval starts, single-year coverage and system-generation/one-hub geography remain limitations. M3 will test forecasting separately; these historical findings establish no predictive advantage.

**Current dashboard navigation:** Open **Explore the market** for the M2 overview/capture/context views; the sidebar filters apply there only. Forecast results and on-demand model replay have separate top-level views. See [Dashboard quick guide](DASHBOARD_GUIDE.md).
