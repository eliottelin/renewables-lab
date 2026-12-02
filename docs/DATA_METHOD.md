# M1 dataset method and reproducibility

## Scope and execution

This is an illustrative CAISO-wide generation/SP15 day-ahead market-value dataset, not actual plant settlements. The pipeline covers M1 acquisition, alignment, and quality checks. The student subsequently explicitly authorized calculating both export capture price and a signed-net sensitivity; that narrow M2 calculation is provided separately, without starting models or a dashboard.

Open `scripts/build_dataset.py` in VS Code and choose **Run Python File in Terminal** with `.venv` selected. It defaults to June 2025. Alternatively, from the project root:

```bash
.venv/bin/python scripts/build_dataset.py
.venv/bin/python scripts/build_dataset.py --offline
.venv/bin/python scripts/build_dataset.py --start 2025-01-01 --end 2026-01-01
.venv/bin/python scripts/compare_values.py
.venv/bin/python -m pytest -q
```

`--end` is exclusive. The annual command includes every Pacific calendar day of 2025. Run shell commands at the terminal prompt, not inside Python's `>>>` prompt; `exit()` leaves that interactive session. The scripts work independently of variables left in an earlier interactive session.

## Acquisition and provenance

- Fuel: daily unchanged CSV bytes from `https://www.caiso.com/outlook/history/YYYYMMDD/fuelsource.csv`.
- Prices: unchanged ZIP bytes from `https://oasis.caiso.com/oasisapi/SingleZip`, with `PRC_LMP`, version 12, market `DAM`, and only node `TH_SP15_GEN-APND`. Requests cover at most 14 calendar days, below the general OASIS 31-day maximum; actual limits vary by report. See [CAISO's access FAQ](https://www.caiso.com/Documents/OASIS-Frequently-Asked-Questions.pdf).
- Requests use connect/read timeouts of 10/45 seconds, at most three attempts for connection failures, timeouts, HTTP 429 and HTTP 5xx, and exponential backoff. Read timeout is inactivity per read, not a strict whole-request wall-clock deadline. HTTP 4xx other than 429 are recorded, not repeatedly requested. Server errors are not reclassified as valid zero generation.
- Requests start at least five seconds apart for OASIS and 0.25 seconds apart for Outlook. Numeric `Retry-After` is respected up to 60 seconds. Larger or date-form values stop that retrieval with an explicit error for a later run. The pipeline is sequential.
- `data/raw/caiso/` stores source files with JSON sidecars: exact query, resolved URL, retrieval UTC, HTTP status, byte count, SHA256, ETag and Last-Modified when supplied. These bytes are not edited. Source metadata dates are not historical publication vintages.
- Existing files are reused after checking their checksum and query identity. A `.part` file is atomically replaced after a successful download. `--offline` performs no HTTP requests. `--refresh` explicitly replaces snapshots and their metadata; use only deliberately because historical data can be revised. A source/parser failure is listed in the report and makes the command exit nonzero after writing partial coverage.
- Requests is already installed as a gridstatus dependency and is now explicitly listed because the pipeline imports it directly. Direct HTTP preserves raw bytes and avoids the installed per-dataset method's all-node request and absent timeout. gridstatus remains useful for learning and comparison.

## Time interpretation and energy integration

The date in each fuel URL and its Pacific `Time` labels define local wall times. We use **America/Los_Angeles** and convert to UTC for alignment. The provisional convention treats `Time` as the start of a five-minute interval, matching the inspected gridstatus reader. CAISO calls values five-minute averages, but documentation reviewed here does not independently certify the historical start/end labeling convention. This is a methodological assumption, not a proven property; revisit boundary alignment before presenting final capture-price results.

Each complete hour needs **12 finite, distinct, on-grid observations**. For average power \(P_i\) in MW:

\[
E_h = \sum_{i\in h} P_i\times(5/60)\quad\text{MWh}.
\]

Six intervals at 60 MW plus six at 120 MW produce **90 MWh**, not 180 MWh. No summing MW directly into MWh, forward filling, interpolation, or treating missing values as zero. An incomplete hour has null energy and an observation-count flag. Duplicates reject the affected input instead of silently choosing or adding values.

OASIS provides explicit UTC start/end timestamps. Only one-hour intervals for the requested market, node, and date range are accepted. `LMP_TYPE=LMP` is total $/MWh; the misleading raw column name `MW` contains prices for this report. Other components are pivoted into separate price fields. Duplicate timestamp/component observations are rejected.

The output is the full expected UTC hourly grid for the requested Pacific dates. It keeps local timezone-aware timestamps alongside UTC; June has 720 hours and calendar 2025 has 8,760. Local spring/fall days have 23/25 hours, not always 24.

## DST source limitations

Raw probes showed 288 rows on both March 9 and November 2, 2025:

- Spring: 12 non-existent `02:xx` labels have empty fuel fields. Drop wholly empty source rows, leaving the expected 276 valid five-minute observations for 23 hours. Do not synthesize a missing local hour.
- Fall: the source provides only one set of `01:xx` labels with no offsets. We cannot tell which occurrence they describe. Quarantine all ambiguous labels, leaving **both** candidate UTC hours unavailable rather than assigning readings to one arbitrarily. The year report records the resulting gaps. It is not a completely observed year merely because every date downloaded.
- Tests also cover an ideal, fully identified 25-hour input to prove the integration itself can handle both hours when the source actually identifies them.

## Negative generation and review policy

The student approved calculating both definitions, with **export-only capture price as the headline**. Raw negative values and signed hourly energy remain preserved. Derived export energy uses max(MW,0) and import magnitude uses max(−MW,0), applied at each five-minute observation before integration. Export minus import equals signed MWh. This replaces the temporary policy of null weights for any negative-containing hour; complete negative-containing hours are now retained. Missing values remain missing through the split.

The source aggregates net output over a fleet. Positive/negative parts of that aggregate cannot recover the sum of individual plant exports/imports or gross generation. The headline is therefore explicitly an **export-only capture-price proxy based on reported aggregate output**, not a measured export price for every plant.

June's observed negative Solar values span −78 to −1 MW, concentrated in local hours 00–05 and 20–23. Their summed contribution is −8,936.4167 MWh; the signed monthly sum is 6,620,992.6667 MWh. These are descriptive energy checks, not capture-price results or proof of the cause.

[EIA explains](https://www.eia.gov/electricity/annual/html/epa_03_21.html) that negative **net** generation can occur when plant consumption exceeds gross generation. That makes auxiliary consumption a plausible hypothesis, but it does not establish the definition of this particular CAISO telemetry series. The [CAISO supply page](https://www.caiso.com/todays-outlook/supply) does not resolve that historical field-level question. The agreed split defines metrics without claiming negative values are measurement errors.

Prices remain signed. Negative prices are valid possibilities and are not removed. Absolute prices over $1,000/MWh receive a review flag, not automatic exclusion. A component residual measures LMP minus Energy, Congestion and Loss; inspect nontrivial residuals, including any nonzero GHG component, rather than force equality. No price-unit inference comes from observed magnitude alone.

## Agreed metric formulas and coverage

Let E⁺ be hourly export-proxy MWh, E⁻ hourly import-magnitude MWh, E = E⁺ − E⁻ signed energy, and p hourly SP15 day-ahead price in $/MWh.

- **Headline export capture price:** sum(E⁺ × p) / sum(E⁺).
- **Signed sensitivity:** sum(E × p) / sum(E), labeled **net market value per net MWh exported**. Applying the same hub price to imports is a benchmark assumption, not a claim about station-service tariffs, nodal settlements, or contracts.
- **Worked check:** 10 MWh exported at $50/MWh and 1 MWh imported at −$20/MWh gives export value $500 and signed value $520. Headline = $50/MWh; signed sensitivity = $520/9 = $57.7778/net MWh. Negative weights mean the signed ratio can lie outside the observed price range.
- **Completeness:** `src/market_value.py` requires every expected hour of each local day/month for both metrics, including 23/25-hour DST days. A period with any missing generation or price is unavailable, not computed on the remaining subset. November's two missing fuel hours invalidate that month and November 2; the other daily results remain available. No annual complete-period value is claimed.
- **Denominators:** Headline requires exports above 0.000001 MWh. Signed sensitivity requires net exports above that tolerance and net/(exports+imports) at least 1%; otherwise label nonpositive or near-cancellation and leave the ratio unavailable. The 1% threshold is an explicit numerical diagnostic, not a market rule. Numerators and energy totals are retained for audit.

`scripts/compare_values.py` validates the hourly file checksum and writes daily/monthly tables plus a calculation manifest with the input dataset ID, metric-code hash, policies, and CSV checksums. Re-run it after rebuilding the hourly dataset. Headline future solar forecasting refers to the daily export-only metric; forecast issuance and feature availability are still M3 decisions.

## Outputs and audit

Each range gets `data/processed/START_END/` containing `hourly.parquet`, `review_hours.csv`, and `manifest.json`. Raw and processed files are Git-ignored. The manifest identifies processing version/code hash, raw paths/checksums, selected dates, policy, and processed file checksum. Dataset IDs change with code, input bytes, or date range; retrieval timestamps alone do not change the content identity. This is a local data version, not a dependency lock or archival source-vintage reconstruction.

`reports/m1_START_END.md` and `.json` contain monthly coverage, incomplete generation/price hours, negative generation/price counts, zero-output hours, review flags, source exceptions, and parsing exceptions. Review rows retain timestamps for investigating every flagged hour. See [DATA_DICTIONARY.md](DATA_DICTIONARY.md) for column definitions and [SOURCE_COMPATIBILITY.md](SOURCE_COMPATIBILITY.md) for geographic/field-overlap limits.

Original publication vintages are unavailable. Actual generation and later-downloaded prices may define a historical outcome but are not automatically available features at forecast issuance. Missing data and the weighting policy must be resolved or explicitly carried as limitations before any model experiment.
