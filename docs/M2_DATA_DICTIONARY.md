# M2 output dictionary

M1 generation and price-component columns retain their [existing definitions](DATA_DICTIONARY.md). New outputs are in `data/processed/m2_2025/`. The index is the UTC start of a one-hour interval; calendar period labels use Pacific time.

| Field | Unit / meaning |
|---|---|
| `load_mw` | Mean of 12 finite five-minute `Current demand` readings, in MW. Null for an incomplete or unidentified hour. |
| `load_observations` | Number of identified finite demand observations in the hour, 0–12. |
| `SP15`, `NP15`, `ZP26` | Day-ahead total hub LMP, $/MWh. Negative prices retained. SP15 is the original M1 series. |
| `period`, `technology`, `hub` | Local calendar day/month or named 2025 seasonal group; solar/wind; hub scenario. |
| `expected_hours`, `available_hours`, `coverage` | Expected physical hours, hours with all required energy/price values, and their fraction. A complete row grid alone is not complete observation coverage. |
| `export_mwh`, `import_mwh`, `net_mwh` | Complete-period sums of source-interval positive-part output, negative-part magnitude, and their signed difference. |
| `export_value_usd`, `net_value_usd` | Complete-period hub-priced dollar numerators, not realized revenue. |
| `export_capture_price` | Headline export-weighted $/MWh. |
| `net_value_per_net_mwh` | Signed sensitivity, $/net MWh, with documented denominator guards. |
| `difference_usd_per_mwh` | Signed sensitivity minus headline capture price. |
| `arithmetic_price`, `time_weighted_price` | Ordinary interval-average and duration-weighted prices in $/MWh. They agree for this validated one-hour price grid. |
| `capture_discount_usd_per_mwh` | Time-weighted benchmark minus export capture. Positive is a discount; negative a premium. |
| `capture_ratio`, `capture_discount_pct` | Capture/benchmark and 100×discount/benchmark. Null unless benchmark >$1/MWh and capture is available. |
| `status`, `net_status`, `ratio_status` | Availability or denominator explanation. These are not model accuracy labels. |

The period energy/value fields are null for incomplete periods, even if the flat-price benchmark is available. In the negative-exposure table, `matched_hours` and `observed_export_mwh` instead identify an explicitly observed subset; they do not claim complete-period capture coverage.

| Diagnostic field | Meaning |
|---|---|
| `negative_price_hours` | Negative-price count among matched generation/price observations for that technology and hub. |
| `negative_price_export_mwh` | Observed export energy during negative-price intervals. |
| `negative_price_value_usd` | Sum(export MWh × original negative price), an illustrative negative dollar contribution. |
| `export_share_at_negative_prices_pct` | Percentage of observed exported MWh produced at negative prices. |
| `zero_price_floor_uplift_usd_per_mwh` | Hypothetical value/observed-MWh change from flooring negative prices at zero; prices are not actually altered. Not recoverable profit or a causal policy result. |
| `group`, `solar_output_threshold_mwh` | Top-quartile solar-output-day label and 2025 retrospective 75th-percentile threshold, defined using complete days only. |
| `mean_load_mw` | Mean demand across a fully identified local day; otherwise null. Descriptive, not an issuance-time feature. |

`lbl_reference.csv` contains reference year, region, energy/capacity/total values in **2025 dollars/MWh**, and exact workbook cell addresses. These values use different prices/profiles/denominators from our benchmark. See [the comparison](M2_SOURCE_COMPARISON.md).

`inputs_manifest.json` records supplementary raw hashes, code, parsing details, coverage, and source errors. `analysis_manifest.json` records input IDs, calculation/reference hashes, threshold policy, and every analysis-output checksum. `reports/m2_build_manifest.json` records figure/HTML/memo hashes and the producing analysis version. Regeneration updates derived outputs, not the cached original bytes.
