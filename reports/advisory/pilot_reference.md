# Advisory pilot reference results

These are numerical reference checks for scoring the [two public briefs](../../advisory/examples/briefs.md).

| Brief | Reference result |
|---|---|
| SP15, November 30, 2026 | Across 24 Pacific delivery hours, flat day-ahead price was $36.28/MWh and solar capture was $22.77/MWh. The solar-weighted discount was $13.51/MWh. This benchmark pairs regional solar output with a hub price. |
| 100 MW AC partial-PPA case | 229,424.4 MWh of first-year exports, −$147.43M project NPV, 0.48× minimum debt coverage, and **Defer** under the entered criteria. The 20% installed PV cost increase reduced NPV by $38.40M. EPC and grid upgrade quotes would improve the cost input. |

The SP15 check independently averaged hourly prices and divided price-weighted export value by total exports. It matched the stored Phase 1 evidence. The investment check reran `screen_investment` from the documented inputs and also reproduced the combined downside NPV of −$212.12M. [Market exhibit](../m4/hourly_example.csv) · [Investment method](../../docs/P2_INVESTMENT_API.md)

The independent manual and general-purpose LLM baseline sessions are pending. Compare accuracy, evidence quality, analyst correction time, and run cost using the same inputs.
