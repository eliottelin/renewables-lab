"""Recompute a dashboard investment case or run the documented public example."""

import argparse
from dataclasses import asdict, fields, is_dataclass
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
from typing import TypeVar

from src.finance.cases import EXAMPLE_EQUITY, EXAMPLE_PPA, EXAMPLE_PROJECT, MARKET_PRICES, capture_price_path
from src.finance.financing import EquityAssumptions, TermLoan
from src.finance.investment import InvestmentCase, InvestmentScreen, StorageAssumptions, StressAssumptions, screen_investment
from src.finance.investment_report import cash_flow_rows, csv_rows, investment_memo, investment_snapshot
from src.finance.solar import FixedPricePpa, SolarProject


T = TypeVar("T")
REALIGNED = "Annual price path realigned to delayed calendar years"


def record(data: dict, cls: type[T]) -> T:
    if not is_dataclass(cls):
        raise TypeError("Record schema must be a dataclass.")
    values = dict(data)
    for field in fields(cls):
        if field.type is Decimal and field.name in values:
            values[field.name] = Decimal(str(values[field.name]))
    return cls(**values)


def replay(snapshot: dict) -> InvestmentScreen:
    if snapshot.get("schema_version") != 1 or snapshot.get("currency_basis") != "Real 2025 USD":
        raise ValueError("Use a v1 Phase 2 case export in real 2025 US dollars.")
    inputs = dict(snapshot["case"])
    equity = dict(inputs["equity"])
    if equity["loan"] is not None:
        equity["loan"] = record(equity["loan"], TermLoan)
    inputs["equity"] = record(equity, EquityAssumptions)
    inputs["project"] = record(inputs["project"], SolarProject)
    if inputs["ppa"] is not None:
        inputs["ppa"] = record(inputs["ppa"], FixedPricePpa)
    if inputs["storage"] is not None:
        inputs["storage"] = record(inputs["storage"], StorageAssumptions)
    inputs["merchant_prices"] = tuple(Decimal(str(value)) for value in inputs["merchant_prices"])
    case = record(inputs, InvestmentCase)
    stresses = record(snapshot["stresses"], StressAssumptions)
    shifted = None
    if snapshot["delayed_price_source"] == REALIGNED:
        shifted = tuple(Decimal(str(value)) for value in snapshot["delayed_merchant_prices"])
    return screen_investment(case, stresses, delayed_prices=shifted)


def public_example() -> InvestmentScreen:
    prices = capture_price_path(*MARKET_PRICES["Base"], EXAMPLE_PROJECT.operating_years)
    case = InvestmentCase("Southern California solar", EXAMPLE_PROJECT, EXAMPLE_EQUITY, prices,
                          "Base illustrative merchant path", EXAMPLE_PPA)
    return screen_investment(case)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--example", action="store_true", help="Run the documented 100 MW partial-PPA example.")
    source.add_argument("--case", type=Path, help="Read an investment_case.json exported from the dashboard.")
    parser.add_argument("--verify", action="store_true", help="Compare key recalculated metrics with the saved case results.")
    parser.add_argument("--output-dir", type=Path, help="Write the result packet into a new directory.")
    args = parser.parse_args()
    if args.verify and not args.case:
        parser.error("--verify requires --case.")
    try:
        snapshot = json.loads(args.case.read_text(), parse_float=Decimal) if args.case else None
        if args.case and not isinstance(snapshot, dict):
            raise ValueError("The case export must be a JSON object.")
        report = replay(snapshot) if snapshot is not None else public_example()
        output = investment_snapshot(report)
        if args.verify and snapshot is not None:
            computed = json.loads(output)
            fields_to_check = ("project_returns", "equity_returns", "minimum_dscr", "combined_downside", "decision")
            changed = [key for key in fields_to_check if snapshot[key] != computed[key]]
            if changed:
                parser.error("Saved results differ from the recomputed case: " + ", ".join(changed))
        if args.output_dir:
            files = {
                "investment_case.json": output,
                "investment_cash_flows.csv": csv_rows(cash_flow_rows(report)),
                "investment_sensitivities.csv": csv_rows([asdict(row) for row in report.sensitivities]),
                "investment_memo.md": investment_memo(report),
            }
            args.output_dir.mkdir(parents=True, exist_ok=False)
            for name, content in files.items():
                (args.output_dir / name).write_text(content)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, InvalidOperation) as exc:
        parser.error(str(exc))
    print(output, end="")


if __name__ == "__main__":
    main()
