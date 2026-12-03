# Phase 2 investment case API

The deterministic financial functions run independently of Streamlit and the market cache. Inputs use `Decimal` for money, prices and fractions, and integers for years. The model uses real 2025 USD, end-of-year operating cash, and a standardized 8,760-hour production year. Regional capture prices are illustrative. A site case should supply export-weighted prices at its own settlement node.

```python
from src.finance.cases import (
    EXAMPLE_EQUITY, EXAMPLE_PPA, EXAMPLE_PROJECT, MARKET_PRICES, capture_price_path,
)
from src.finance.investment import InvestmentCase, StorageAssumptions, screen_investment
from src.finance.investment_report import investment_memo, investment_snapshot

project = EXAMPLE_PROJECT
case = InvestmentCase(
    name="Southern California solar",
    project=project,
    equity=EXAMPLE_EQUITY,
    merchant_prices=capture_price_path(*MARKET_PRICES["Base"], project.operating_years),
    price_source="Base illustrative merchant path",
    ppa=EXAMPLE_PPA,
    storage=StorageAssumptions(),  # Omit for a solar-only case.
)
screen = screen_investment(case)
print(screen.decision)
print(investment_memo(screen))
snapshot = investment_snapshot(screen)
```

## Inputs and validation

| Input | Values and units |
|---|---|
| `InvestmentCase` | Case name of 1–100 characters, nonblank price source, one finite signed `Decimal` $/MWh value per operating year, optional PPA and battery. Additional grid cost is nonnegative USD paid upfront. |
| `SolarProject` | Positive MW AC. Capacity factor and curtailment in [0, 1], degradation in [0, 1). Finite nonnegative installed $/kW AC, fixed $/kW AC/year, and real project discount rate. The operating window fits within years 1–9999. Streamlit limits project life to 20–30 years and first operation to 2027–2070. |
| `FixedPricePpa` | Share in (0, 1], a finite real $/MWh price and a positive whole term within operating life. Use `None` for merchant sales. Streamlit accepts $0–500/MWh for fixed PPA price. |
| `EquityAssumptions` / `TermLoan` | Nonnegative finite real discount and interest rates, cash tax fraction in [0, 1], positive whole depreciation life. Loan share in (0, 1) and loan term within operating life. Use `None` for all equity. |
| `StorageAssumptions` | Positive MW and duration in hours, efficiency in (0, 1], eligible merchant fraction in [0, 1], 0–365 whole cycles/year, finite signed discharge premium in $/MWh, nonnegative installed $/kWh and fixed $/kW/year, positive whole life within solar operating life. |
| `StressAssumptions` | Installed PV cost and generation changes as fractions in [0, 1], positive or zero price swing in $/MWh and extra grid cost in USD, 0–10 whole years of delay, and a finite nonnegative DSCR hurdle. |
| `delayed_prices` | Optional signed prices matching the operating life, indexed from the delayed first year. For case paths that follow project age, omit to reuse the base prices. |

Invalid ranges, nonfinite amounts, missing price years, incompatible terms, and invalid operating calendars raise `ValueError`. Resolve the error and resubmit the complete case. The dashboard retains the input draft on errors. Supply an arbitrary project-level curve by passing a custom annual tuple to `InvestmentCase`.

## Outputs

- `value_investment(case)` returns the project and equity schedules and optional incremental storage rows. Solar rows preserve gross pre-storage merchant and PPA sales. Use `InvestmentValue.annual_sales_usd` for delivered energy sales after adding the battery discharge sales and subtracting displaced merchant sales. Use `cash_flow_rows` for the reconciliation and cumulative cash.
- `screen_investment(case, stresses, delayed_prices=...)` returns the entered case, like-for-like solar-only result, NPV-ranked one-way sensitivities, the price-by-cost matrix, combined downside project returns, decision and reasons. Delay metrics are project returns measured from the original capital commitment. DSCR is absent in an all-equity case. IRR is absent if the modeled cash flows lack a conventional single change from outflows to inflows.
- `investment_snapshot(screen)` exports versioned JSON with exact decimal strings, case assumptions, calendar-aligned price inputs, returns, and stress results. `cash_flow_rows` and `csv_rows` export operations and financing by year, plus separate battery revenue and cost fields. Year-zero investment is in the JSON, while the cash CSV begins in the first operating year. `investment_memo(screen)` exports the decision, risk evidence and diligence items as Markdown.

The [case walkthrough](P2_SOLAR_CASE.md#stress-tests-and-decision) documents the decision criteria, cash timing, market limits and storage assumptions. The [committee deck](../reports/phase2/investment_briefing.pptx) is reproducible using `python scripts/build_investment_briefing.py` in the briefing environment with `python-pptx` and `reportlab`. [Briefing environment](M4_DELIVERABLES.md)
