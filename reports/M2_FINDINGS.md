# M2 findings memo — 2025 renewable capture value

**Question:** How do generation timing, negative-price exposure, and the chosen hub change the illustrative value captured by CAISO solar and wind?

**1. Solar captured less than the flat benchmark in June.** Solar export capture was **$14.01/MWh**, versus a **$27.53/MWh** SP15 time-weighted price: a **$13.52/MWh discount** (49.1%). Wind captured **$29.97/MWh**. These are generation-weighted prices, not plant revenue.

**2. Negative prices are consequential and remain in the calculation.** There were **976 negative SP15 price hours**. Across 8758 matched generation/price hours, **26.49% of observed solar export energy** and **11.59% of wind energy** occurred at negative prices. Solar monthly capture was negative in **2025-03, 2025-04**. This is exposure diagnosis on available observations, not a complete-year capture result or an estimate of curtailment.

**3. Hub choice changes the benchmark.** Across the 11 complete months, NP15 minus SP15 solar capture ranged from **$4.11 to $27.34/MWh**. Holding the same generation profile fixed isolates the effect of changing the price benchmark; it does not recreate nodal project settlements.

**4. High-output days have a different observed price profile.** The 91 top-quartile solar-output days had mean daily capture of **$19.41/MWh**, versus **$13.61/MWh** for the other 273 complete days. Season, demand, weather and other conditions differ. This is an association, not a causal solar-price effect or a forecasting feature.

**External context:** Berkeley Lab's 2026 workbook reports 2025 CAISO solar energy value of **$14.22/MWh**, capacity value **$26.36/MWh**, and total **$40.58/MWh** (2025 dollars). Its real-time nodal prices, plant profiles and pre-curtailment energy denominator differ from our day-ahead aggregate export proxy. Comparing energy separately is informative; numerical proximity would not validate our methodology. See [source comparison](../docs/M2_SOURCE_COMPARISON.md) for workbook cells and primary sources.

**Limits and next decision:** Two unidentified fall-back hours make November and a complete-year capture ratio unavailable. Fuel/load interval starts remain a provisional source convention; publication vintages are absent. The positive-part aggregate is not gross generation. These results motivate M3's chronological baseline-versus-ML experiment; they do not demonstrate predictive skill. The user-approved headline is export capture price, with signed-net value as a sensitivity. No model has been trained.

Evidence: `data/processed/m2_2025/` tables; analysis `1bcd9ff95bad93c3`. No investment recommendation is supported.
