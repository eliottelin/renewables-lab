# M2: capture value, flat-price benchmarks, and comparisons

## From energy to capture price

The M1 dataset contains hourly export-proxy MWh, import-magnitude MWh, signed MWh, and SP15 day-ahead $/MWh prices. Export/import parts are split from reported aggregate MW at five-minute resolution, then integrated using MW × 5/60 hours. M2 does not change these agreed definitions.

For hourly exports E and price p, total illustrative export value is sum(E × p), in dollars. Dividing by total exported MWh yields capture price C = sum(E × p)/sum(E), in $/MWh. Equivalently, weights E/sum(E) are nonnegative and sum to one, so capture lies within the period's observed price range. More generation gives an hour more weight; a simple price average gives equal-duration hours equal weight.

Hand example: 10 MWh at $60/MWh and 30 MWh at $20/MWh gives ($600+$600)/40 MWh = **$30/MWh**, not the ordinary average of $40/MWh. No positive exports means capture price is undefined, not zero.

Signed sensitivity uses net E = exports − imports in both numerator and denominator. With 10 MWh exported at $50/MWh and 1 MWh imported at −$20/MWh, headline export capture is $50/MWh while signed net value is $520/9 = $57.7778/net MWh. It assumes the same hub price for imports and exports, which is not actual station-service settlement. Negative weights can make this ratio exceed observed prices. Nonpositive net exports and near-cancellation (net below 1% of exports+imports) produce unavailable ratios.

## Benchmarks and discounts

- **Arithmetic price:** sum(prices)/number of intervals.
- **Time-weighted price B:** sum(price × duration)/sum(duration). This is the value per MWh of a constant-power delivery profile. All validated prices here cover one physical hour, so the two averages agree, including on 23/25-hour Pacific days. Hand check with prices $10/$30 and durations 1/3 hours: arithmetic $20; time-weighted $25/MWh.
- **Dollar capture discount:** B − C, in $/MWh. Positive means capture below the flat benchmark; negative means a premium. This remains defined with negative benchmark prices if observations are complete.
- **Capture ratio:** C/B. **Percent discount:** 100 × (B−C)/B. Only reported when B > $1/MWh. This threshold is a reporting guard, not a market rule. Near-zero or negative benchmarks make relative interpretation unstable or misleading, so show dollar differences instead. A negative capture price with positive benchmark can legitimately imply a discount above 100%.

Each daily/monthly capture and discount requires every expected generation/price hour in the local calendar period. A full price series can have a benchmark even when generation is missing; that does not create a capture price. Partial calendar months selected in the dashboard remain unavailable in its calendar-month table; its selected-window cards use the exact inclusive date range selected. No missing value is filled with zero.

## Seasonal and regime definitions

Seasonal groups use 2025 only: DJF = January, February and December 2025; MAM = March–May; JJA = June–August; SON = September–November. DJF is not a continuous cross-year winter. Capture is weighted from all grouped energy, not the mean of monthly capture prices. SON is incomplete because November has missing fuel hours.

High-output days are the top quartile of solar export MWh among the 364 complete SP15 solar days. The threshold is estimated retrospectively from this sample. Compare group counts and mean daily captures; do not treat this as a causal effect, a train/test split, or a publication-time feature. Source-vintage availability must be established separately in M3.

Negative-price exposure uses matched, observed generation/price hours (8,758 here), explicitly not a complete-year capture result. Export share at negative prices is sum(E where p<0)/sum(E) over that sample. Negative-price dollar contribution is sum(E×p where p<0). The zero-price-floor uplift is the hypothetical arithmetic change in value per observed export MWh from replacing negative prices by zero; actual calculations retain original prices. This is not an estimate of recoverable profit or a curtailment policy effect.

## Supplementary data

M2 fetches 2025 raw `demand.csv` files and OASIS day-ahead `PRC_LMP` ZIPs for **TH_NP15_GEN-APND** and **TH_ZP26_GEN-APND**. SP15 and generation remain the unchanged M1 version. Raw bytes and retrieval metadata are in `data/raw/caiso/demand/` and `data/raw/caiso/other_hubs/`, using M1's paced requests, connection/read timeouts, retries, and checksums.

Load is `Current demand` in MW. Each hourly load is the mean of 12 finite five-minute values, not their sum and not generation MWh. The parser applies the same provisional Pacific interval-start convention and quarantines ambiguous clock labels. Result: 8,758 complete load hours and 8,760 NP15/ZP26 price hours. The [CAISO demand definition](https://www.caiso.com/todays-outlook/demand) describes system demand and excludes dispatchable pump load and charging batteries; it is not total California end-use consumption.

Hub sensitivity reuses the identical CAISO-wide generation series with three different hub price series. Complete-period comparisons therefore isolate the chosen price benchmark. They do not estimate a specific project's location, generation, contract revenue, or causal basis effects. No curtailment time series was acquired; negative prices or low output do not themselves measure curtailment.

## Outputs and integrity

`data/processed/m2_2025/inputs.parquet` contains load MW, observation counts, and NP15/ZP26 prices with a separate input manifest. `analysis_hourly.parquet` joins them to the M1 grid and includes SP15. `daily_capture.csv`, `monthly_capture.csv`, `seasonal_capture.csv`, `negative_exposure.csv`, `high_output_days.csv`, and `lbl_reference.csv` hold analysis tables. `analysis_manifest.json` identifies input versions, code and reference hashes, output checksums and ratio policy. CSV energy is MWh, values dollars, prices/discounts $/MWh, ratios dimensionless, percentages explicitly named.

The dashboard caches integrity-checked files, keyed by manifest hash and output file timestamps/sizes. It performs no downloads. `scripts/build_m2.py` rebuilds calculations, memo, PNGs and standalone HTML from cached inputs; its build manifest checksums the reports. `scripts/fetch_m2_inputs.py --offline` reconstructs supplementary inputs without HTTP. Berkeley Lab reference extraction uses cached workbook values and explicit cell addresses, not chart estimates or a new Excel dependency.

Original publication vintages and independently certified historical interval-boundary semantics remain unavailable. The sample is calendar 2025, not the original conditional 2023–2026 target in full. Source generation is a system-wide net aggregate, and its positive part cannot recover every individual plant's exports. No forecasting model, investment recommendation or actual project revenue result is produced in M2.
