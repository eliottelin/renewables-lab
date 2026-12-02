# M1 deliverables: where to start and how to use them

Updated November 30, 2026. M1 covers market definitions, source access, a reproducible aligned dataset, quality checks, and initial exploration. No forecasting model or dashboard is included. The export/signed value comparison was separately authorized and is linked for reference.

## Suggested reading order

1. **Open [the HTML review](../reports/m1_review.html) in a web browser.** It contains the executed notebook's tables, four figures, explanations, and a learning checkpoint. It needs no Python session and embeds its chart images.
2. **Read [the annual quality report](../reports/m1_2025-01-01_2026-01-01.md).** This establishes which measurements are present and what was flagged. For the smaller example, use [June's report](../reports/m1_2025-06-01_2025-07-01.md).
3. **Open [the notebook](../notebooks/01_m1_data_review.ipynb) in VS Code** to explore the code behind the review. Select the project's `.venv` as the notebook kernel. Saved outputs are already included; **Run All** executes the cells in order. Change the displayed sample week only after running the loading cell.
4. Consult [the data dictionary](DATA_DICTIONARY.md) for a column's meaning, and [the method](DATA_METHOD.md) for units, time alignment, assumptions, and formulas.

## Files and what they mean

| Deliverable | Location | Use / interpretation |
|---|---|---|
| Original and working PRD | `docs/PRD_ORIGINAL.md`, `docs/PRD.md` | Original requirements and the working scope/metric decisions. The original is preserved unchanged. |
| Market glossary | `docs/ENERGY_GLOSSARY.md` | ISO, LMP, node/hub, market timing, MW/MWh, capture price, and curtailment. |
| Source definitions | `docs/SOURCE_COMPATIBILITY.md` | Why system generation plus one hub is a proxy; fields not to add together. |
| Unchanged source bytes | `data/raw/caiso/fuel/`, `data/raw/caiso/prices/` | Daily fuel CSVs and single-hub OASIS ZIPs. Each has a `.json` sidecar with URL/query, retrieval time, and SHA256 checksum. Git-ignored. |
| June hourly dataset | `data/processed/2025-06-01_2025-07-01/hourly.parquet` | 720 expected hours; all generation and price hours available. |
| Annual hourly dataset | `data/processed/2025-01-01_2026-01-01/hourly.parquet` | 8,760 expected rows; 8,758 complete generation hours and all 8,760 prices. Missing measurements remain in the grid. |
| Dataset manifest | `manifest.json` beside each hourly file | Input checksums, processing-code hash, software versions, policy, dataset ID, and output checksum. An ID identifies this exact local data version, not historical publication availability. |
| Flagged hours | `review_hours.csv` beside each hourly file | An audit list, not a list to delete. Includes missing data, negative generation, negative prices, and price review flags. A flagged negative price is retained. |
| Machine-readable quality summary | `reports/m1_START_END.json` | Counts, parsing exceptions, errors, and monthly coverage for reuse without copying numbers from prose. |
| Exploration | `notebooks/01_m1_data_review.ipynb`, `reports/m1_review.html` | Executable learning document and browser reading copy. |
| Standalone figures | `reports/figures/m1/01_june_week.png` through `04_dst_coverage.png` | Shareable PNGs; meaning explained below. |
| Agreed paired metrics | `reports/value_comparison_2025-01-01_2026-01-01.md` | Monthly headline export capture price versus signed-net sensitivity. Daily/monthly CSVs and `value_manifest.json` live beside the hourly data. |
| Reusable calculations and checks | `src/caiso_pipeline.py`, `src/market_value.py`, `tests/` | Read after the notebook if you want to inspect or change the implementation. |

The raw cache covers all 365 dates of 2025. The original PRD's broader 2023–2026 period remains conditional; this delivered sample meets the minimum one-year requirement and does not claim to cover that full period.

## How to interpret the plots

- **`01_june_week.png`:** solar and wind energy during each hour of June 8–14, followed by the SP15 price for that delivery hour. Axes are separate because energy (MWh per hourly interval) and price ($/MWh) have different units. Red shading marks negative prices. This week is selected to illustrate both signs of price, not to represent the entire year.
- **`02_hourly_profiles.png`:** observed means by Pacific clock hour across 2025, plus the share of available prices that are negative. Mean LMP is an arithmetic average, **not capture price**. Do not infer that generation caused a price pattern from these descriptive curves.
- **`03_monthly_overview.png`:** observed mean hourly generation and price by month. Using means avoids comparing a 28-day month with a 31-day month solely through total size. Missing observations are excluded from these descriptive means and exposed in the notebook's coverage table.
- **`04_dst_coverage.png`:** observation counts around the clock changes. Twelve observations make a complete generation hour. The fall-back `01:00 -0700` and `01:00 -0800` are distinct physical hours; both are unavailable because the raw file cannot identify its ambiguous readings. Zero observations do not mean zero output.

## How to regenerate

**Simplest:** open `scripts/run_m1_review.py` in VS Code and click **Run Python File in Terminal**, with `.venv` selected. It executes the notebook, updates its saved outputs and the four PNGs, and rewrites the HTML copy. It uses the current cached datasets and checks their manifests. No network download or kernel installation is needed; Jupyter uses local kernel sockets. Running this script is different from running a selected fragment inside the interactive `>>>` prompt.

From the project root, equivalent terminal commands are:

```bash
# Rebuild both delivered samples from the saved raw bytes, with no HTTP requests.
.venv/bin/python scripts/build_dataset.py --offline
.venv/bin/python scripts/build_dataset.py --start 2025-01-01 --end 2026-01-01 --offline

# Recompute the already-agreed metrics after rebuilding the data.
.venv/bin/python scripts/compare_values.py
.venv/bin/python scripts/compare_values.py --start 2025-06-01 --end 2025-07-01

# Execute the learning notebook and export its browser copy.
.venv/bin/python scripts/run_m1_review.py

# Verify energy, timestamp, missing-data, price, and metric behavior.
.venv/bin/python -m pytest -q
```

Dates use inclusive Pacific start and exclusive Pacific end. If caches are absent on a different computer, run the build commands without `--offline` to download the same requested period, then regenerate comparisons and exploration. Later source revisions can change checksums and results. `--refresh` deliberately replaces snapshots; ordinary reruns reuse the cache. Raw and processed data are not committed by default, so a code checkout alone does not contain them.

If a checksum or processing-code check fails, stop and rebuild the appropriate dataset/comparison rather than bypassing validation. If the notebook lacks a package, select `.venv` first; the required notebook packages are present in the verified project environment. Headless execution stops on a cell error rather than exporting a successful-looking review.

## Analysis rules to carry forward

The headline export weight is the positive part of the **reported aggregate** five-minute output, integrated into hourly MWh. Signed source energy is retained for the second metric. Both use signed prices, including all 976 negative-price hours in this 2025 sample. This does not reconstruct every plant's gross production or actual settlements.

Complete local periods are required for capture-price ratios. Both November 2 daily ratios and November monthly ratios are unavailable because of the DST gaps. Other November daily ratios are still available. Descriptive means over available observations and a complete-period capture price have different coverage rules; the notebook labels that distinction.

Source interval labels are provisionally interpreted as interval starts, following the inspected library; that historical convention is not independently source-certified. Original publication vintages are unavailable. These are explicit methodological limitations, not evidence that future actual generation could have been used at forecast issuance. M1 delivers data and exploratory evidence; it does not establish causality, prediction quality, or investment suitability.
