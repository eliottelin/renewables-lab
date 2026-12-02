# Berkeley Lab comparison: scope, values, and reproducible evidence

Reviewed November 30, 2026. This is an external context check, not a reconciliation of identical estimands.

## Published reference

The [2026 Utility-Scale Solar release](https://emp.lbl.gov/utility-scale-solar) provides an official [public workbook](https://emp.lbl.gov/sites/default/files/2026-10/Utility%20Scale%20Solar%202026%20Edition%20Datafile.xlsx). In **Market Value (PV only)**:

| Year | Region | Energy value | Capacity value | Total value | Exact source cells |
|---|---|---:|---:|---:|---|
| 2024 | CAISO | $8.74/MWh | $9.30/MWh | $18.04/MWh | D71, E71, F71 |
| 2025 | CAISO | $14.22/MWh | $26.36/MWh | $40.58/MWh | D72, E72, F72 |

Workbook headers specify **2025 dollars/MWh**. The 2025 energy value is the relevant energy-only reference; total value includes a separate capacity component and is not a capture-price comparator. The workbook and its retrieval-time/checksum sidecar are cached under `data/raw/external/`. `src/m2_reference.py` extracts cells by sheet/BA/year and rejects an unexpected layout; `lbl_reference.csv` retains the cell addresses. The original workbook is not edited.

## Why values need not match

Our June 2025 SP15 solar export capture price is **$14.01/MWh**, but comparing that month numerically with the Lab's annual energy value would confound the period. A strict full-year capture price is unavailable here because two fuel hours are unidentified. Complete monthly SP15 solar values span **−$5.35 to $29.71/MWh**; this range is context, not an error bound around the Lab estimate.

The Lab's [2026 slides, printed page 56](https://eta-publications.lbl.gov/sites/default/files/2026-10/utility_scale_solar_2026_edition_slides.pdf#page=56) describe plant-level profiles and real-time nodal pricing. Its energy-value formula divides post-curtailment energy value by pre-curtailment generation; ours divides hub-priced exports by those same exported MWh. Its capacity value is additional and excluded from our benchmark.

The [generation/market-value user guide](https://emp.lbl.gov/sites/default/files/2026-10/User%20guide%20for%20Utility-Scale%20Solar%20Generation%20and%20Market%20Value%20Data%20File%202026.pdf) explains modeled plant profiles, corrections to reported generation, and separate curtailment series. Our input is reported CAISO-wide telemetry, with negative values preserved and a derived positive-part proxy. Those profiles, coverage and weighting populations differ from individual plant estimates.

Consequently: annual real-time nodal energy value and monthly day-ahead hub capture price are different quantities. We do not calculate a percentage “validation error,” add capacity value to our capture price, assume PPA revenue, or explain numerical differences as model accuracy. A like-for-like replication would require aligned plant-level profiles, prices, periods, curtailment definitions and source vintages beyond M2's scope.

## Source register

| Source | Use | Local evidence |
|---|---|---|
| Berkeley Lab official release and workbook (links above) | CAISO energy/capacity/total values | Raw `.xlsx` plus SHA256 sidecar; analysis manifest records workbook/code/output hashes |
| Berkeley Lab 2026 slide deck, printed pages 56–61 | Valuation and geographic methodology | Linked primary document; no chart value was eyeballed |
| Berkeley Lab user guide (link above) | Generation-profile construction and separate fields | Linked primary document |
| [CAISO demand page](https://www.caiso.com/todays-outlook/demand) | Demand definition and five-minute frequency | 365 unchanged `demand.csv` files and sidecars |
| [CAISO OASIS](https://oasis.caiso.com/) | NP15/ZP26 day-ahead LMPs | 27 original ZIP requests with node/window metadata |

The comparison remains qualitative because methods and coverage differ. The source's 2025-dollar reference and this project's 2025 delivery-price sample do not remove the other differences. Findings are descriptive; correlations are not causal evidence.
