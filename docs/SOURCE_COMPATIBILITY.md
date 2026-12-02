# Source compatibility: CAISO fuel mix and SP15 day-ahead prices

Task: **P1-M1-T04** · Source documentation reviewed November 26, 2026.

## Definitions and compatibility

| Property | Fuel mix | Price |
|---|---|---|
| Source | CAISO Today's Outlook historical fuel-source CSV, accessed through gridstatus | CAISO OASIS PRC_LMP, day-ahead market |
| Geographic meaning | Reported generation by fuel within the CAISO system; not all California generation or an SP15-only fleet | SP15 generation trading hub, `TH_SP15_GEN-APND`; not an individual project's node |
| Units | Power in MW, described by CAISO as five-minute averages | Total LMP in $/MWh, hourly |
| Selected fields | `Solar` and `Wind`, treated separately | `LMP`; energy, congestion, and loss fields are price components |
| Vintage | Historical observations downloaded later; publication-time vintages not retained | Historical delivery prices downloaded later; original publication vintage not established |

CAISO's [supply documentation](https://www.caiso.com/todays-outlook/supply) describes resource values as five-minute averages and displays solar/wind power in MW. Its chart describes generation delivered by resource type. This supports using each five-minute average MW value to represent interval energy: MW × (5/60 hours). Actual conversion and hourly alignment remain P1-M1-T06 work.

The installed gridstatus 0.37.0 historical reader adds `Interval Start = Time` and `Interval End = Time + 5 minutes`, with timezone-aware timestamps. These are the library's interval conventions, not independent proof of historical timestamp semantics. Check boundary conventions against source evidence before relying on them for hourly alignment. Preserve timezone awareness and handle DST explicitly; a single June day does not validate DST behavior.

CAISO's [full-network-model manual](https://bpmcm.caiso.com/BPM%20Document%20Library/Managing%20Full%20Network%20Model/Managing%20Full%20Network%20Model%20BPM%20Version%2025_redline.pdf) describes trading-hub prices as nodal prices aggregated using generation distribution factors. A hub's geographic aggregation is distinct from our generation weighting across time. See also [CAISO price definitions](https://www.caiso.com/todays-outlook/prices).

## Avoid double-counting

- Use the reported **Solar** series for solar and **Wind** for wind. Compute technology-specific benchmarks separately.
- CAISO states that hybrid solar, wind, and battery components are included in their respective fuel types in supply/renewables charts. Do **not** add separately reported hybrid solar to Solar, or hybrid wind to Wind.
- Do not add a renewables total to its component fuels. Do not sum every numeric column: timestamps, totals, and other categories need distinct treatment.
- Do not label battery discharge as new solar generation or allocate imports to solar/wind without a defensible source breakdown. This project makes no such allocation.
- CAISO notes that hybrid telemetry/reporting migrated from battery charts starting February 1, 2023 and that some hybrids remained. Current documentation does not prove a complete, consistently classified solar fleet for every historical date. Keep this as a sample/definition limitation; do not repair it by adding an entire battery or hybrid total.
- Use total **LMP** once. Adding Energy/Congestion/Loss to LMP would double-count price components.

## What the benchmark can support

After temporal alignment, system-wide solar or wind MWh weighted by SP15 day-ahead LMPs gives an **illustrative technology capture-price benchmark**. The geographic mismatch is an explicit approximation. It does not reproduce actual project settlements: local node prices, plant generation, day-ahead schedules, real-time deviations, and contracts differ. It does not establish causal effects.

Today's Outlook is informational, subject to revision, and explicitly unsuitable for billing or operational planning. Its definitions do not establish complete behind-the-meter generation coverage. Do not describe this sample as all California solar or as a complete measure of every solar resource.

Historical generation is useful for calculating the realized benchmark target, but tomorrow's actual output is unavailable as today's forecast input. Later downloads do not establish historical feature availability. Publication timing and source vintages remain required forecasting checks.

## Repeatable inspection

Open `scripts/inspect_sources.py` and choose **Run Python File in Terminal** with the project's `.venv` interpreter. It requests only June 1, 2025 and the SP15 hub, and prints schemas, timezones, interval durations, and sample values. It writes no datasets and performs no merge. Its deprecated single-hub price method is a documented gridstatus 0.37.0 workaround; the network call can still stall.

## Observed script validation

The agent ran the script successfully against the live sources on November 26, 2026 after allowing network access. It returned 288 fuel-mix rows and 24 single-hub price rows. Both tables use `datetime64[ns, US/Pacific]`; observed interval durations and start spacing were five minutes for fuel mix and one hour for prices. Returned price location was exclusively `TH_SP15_GEN-APND`. Exact fuel fields are `Solar` and `Wind`, both integer-valued in this sample. No data were merged or converted.

The first five Solar readings were −50, −50, −51, −51, and −51 MW. Preserve these source values for now. Their interpretation (for example, net consumption versus a reporting artifact) has not been verified. A treatment policy must be documented before using them as generation weights; neither automatic clipping nor a physical explanation is established here.

The student subsequently selected an explicit policy: headline export capture price from the positive part of reported five-minute aggregate output, plus a signed-net value sensitivity. Raw signed readings remain unchanged. This metric definition does not establish their physical cause. See [the agreed formulas and import-pricing assumption](DATA_METHOD.md).

Syntax parsing and live execution passed. Subsequent M1 implementation adds cached month/year acquisition, raw timestamp parsing, and tested hourly integration in `scripts/build_dataset.py`; see [DATA_METHOD.md](DATA_METHOD.md) and the generated quality reports. Technical checks do not replace student review of methodological limitations. The original inspection script remains a small, read-only learning example; the pipeline is the repeatable acquisition path.
