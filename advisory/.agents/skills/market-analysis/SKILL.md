---
name: market-analysis
description: Compare renewable capture prices, hub prices, generation profiles, and market scenarios for a public-data advisory brief.
---

# Market analysis

1. Set the market, hub or node, market interval, delivery window, technology, and as-of date. Say whether the brief needs observed prices or a scenario.
2. Use `python -m advisory.tools.market_brief --example` for the bundled SP15 demonstration. For a cached period, use `--start YYYY-MM-DD --end YYYY-MM-DD --hub SP15 --technology solar`. Dates are Pacific and the end is exclusive.
3. Compare time-weighted price with export-MWh-weighted capture price on matched hours. Preserve signed prices and report coverage. State how five-minute MW becomes MWh if using the underlying fuel mix. Check daylight saving when comparing local delivery windows.
4. Report the key price or spread, why it matters to the brief, and which assumption it can support. Treat a region-wide export profile and a hub price as a regional benchmark. Keep any local nodal, contracted, or portfolio price basis explicit.

Use the [source register](../../../references/data_sources.md) and [market method](../../../../docs/DATA_METHOD.md).
