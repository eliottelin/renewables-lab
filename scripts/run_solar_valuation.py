"""Run the documented Phase 2 solar project example and optionally export its annual rows."""

import argparse
import csv
from dataclasses import asdict, fields, replace
from decimal import Decimal
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.finance.cases import (
    EXAMPLE_EQUITY, EXAMPLE_PPA, EXAMPLE_PROJECT, MARKET_PRICES, capture_price_path, evaluate_case,
)
from src.finance.financing import AnnualFinancing
from src.finance.solar import AnnualCashFlow


def metric(value: Decimal | None, format_spec: str) -> str:
    return format(value, format_spec) if value is not None else "—"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annual-csv", type=Path, help="Write all years and cases to this CSV.")
    args = parser.parse_args()
    output_rows = []
    million = Decimal(1_000_000)
    print("Annual capture scenarios for 100 MW AC | 2030–2054 | real 2025 USD")
    print("Sales and NPV in millions of dollars | Payback in years | — = no applicable result")
    print("Case       Offtake     Y1 sales  Y1–10 sales  Project NPV  Proj IRR  Payback  Equity NPV  Eq IRR  Eq payback  Min DSCR")
    for scenario, (first_price, year_ten_price) in MARKET_PRICES.items():
        prices = capture_price_path(first_price, year_ten_price, EXAMPLE_PROJECT.operating_years)
        full_ppa = replace(EXAMPLE_PPA, export_share=Decimal(1))
        for offtake, ppa in (("Merchant", None), ("Hybrid PPA", EXAMPLE_PPA), ("Full PPA", full_ppa)):
            case = evaluate_case(EXAMPLE_PROJECT, prices, ppa, EXAMPLE_EQUITY)
            result, project_returns, equity = case.project, case.project_returns, case.equity
            year_one = result.annual[0]
            first_year_sales = year_one.ppa_revenue_usd + year_one.merchant_revenue_usd
            decade_sales = sum(row.ppa_revenue_usd + row.merchant_revenue_usd for row in result.annual[:10])
            print(
                f"{scenario:<10} {offtake:<10} {first_year_sales / million:>8,.2f} "
                f"{decade_sales / million:>12,.2f} {result.npv_usd / million:>12,.2f} "
                f"{metric(project_returns.irr, '.1%'):>9} {metric(project_returns.payback_years, '.1f'):>8} "
                f"{equity.returns.npv_usd / million:>11,.2f} "
                f"{metric(equity.returns.irr, '.1%'):>7} {metric(equity.returns.payback_years, '.1f'):>11} "
                f"{metric(equity.minimum_dscr, '.2f'):>9}"
            )
            if args.annual_csv:
                output_rows.extend(
                    {"scenario": scenario, "offtake": offtake, **asdict(row), **asdict(finance)}
                    for row, finance in zip(result.annual, equity.annual, strict=True)
                )

    if args.annual_csv:
        with args.annual_csv.open("w", newline="") as stream:
            columns = ["scenario", "offtake", *(field.name for field in fields(AnnualCashFlow))]
            columns.extend(field.name for field in fields(AnnualFinancing) if field.name != "calendar_year")
            writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
            writer.writeheader()
            writer.writerows(output_rows)
        print(f"Annual cash flows written to {args.annual_csv}")


if __name__ == "__main__":
    main()
