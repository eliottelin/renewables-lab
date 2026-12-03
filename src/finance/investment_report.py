"""Auditable, in-memory exports for a submitted investment screen."""

from dataclasses import asdict
from decimal import Decimal
import csv
import io
import json

from src.finance.investment import InvestmentScreen


def cash_flow_rows(report: InvestmentScreen) -> list[dict]:
    finance = report.base.finance
    storage = {row.calendar_year: row for row in report.base.storage_years}
    rows = []
    balance = -finance.project.upfront_capex_usd
    for operations, equity, sales in zip(
        finance.project.annual, finance.equity.annual, report.base.annual_sales_usd, strict=True,
    ):
        battery = storage.get(operations.calendar_year)
        balance += operations.operating_cash_flow_usd
        rows.append({
            **asdict(operations), **asdict(equity), "total_energy_sales_usd": sales,
            "battery_charged_mwh": battery.charged_mwh if battery else Decimal(0),
            "battery_discharged_mwh": battery.discharged_mwh if battery else Decimal(0),
            "battery_displaced_merchant_sales_usd": battery.displaced_merchant_sales_usd if battery else Decimal(0),
            "battery_discharge_sales_usd": battery.discharge_sales_usd if battery else Decimal(0),
            "battery_fixed_opex_usd": battery.fixed_opex_usd if battery else Decimal(0),
            "net_grid_delivery_mwh": operations.exports_mwh - (battery.charged_mwh - battery.discharged_mwh)
            if battery else operations.exports_mwh,
            "cumulative_project_cash_usd": balance,
        })
    return rows


def csv_rows(rows: list[dict]) -> str:
    stream = io.StringIO()
    writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def investment_snapshot(report: InvestmentScreen) -> str:
    project = report.base.finance
    return json.dumps({
        "schema_version": 1, "currency_basis": "Real 2025 USD", "case": asdict(report.case),
        "stresses": asdict(report.stresses), "decision": report.decision, "reasons": report.reasons,
        "upfront_investment_usd": project.project.upfront_capex_usd,
        "project_returns": asdict(project.project_returns), "equity_returns": asdict(project.equity.returns),
        "minimum_dscr": project.equity.minimum_dscr, "combined_downside": asdict(report.combined_downside),
        "delayed_price_source": report.delayed_price_source, "delayed_merchant_prices": report.delayed_merchant_prices,
        "solar_only_project_npv_usd": report.solar_only.finance.project_returns.npv_usd,
        "price_cost_interaction_usd": report.price_cost_interaction_usd,
        "sensitivities": [asdict(row) for row in report.sensitivities],
        "price_cost_cases": [asdict(row) for row in report.price_cost_cases],
    }, default=str, indent=2) + "\n"


def money(value: Decimal) -> str:
    amount = (value / 1_000_000).quantize(Decimal(".01"))
    sign = "−" if amount < 0 else ""
    return f"{sign}${abs(amount):,.2f}M"


DILIGENCE = (
    "Obtain a site-specific energy yield, curtailment estimate, and settlement-node price curve.",
    "Price the EPC scope and interconnection upgrades and verify milestones and the expected operating date.",
    "Confirm offtake terms, financing covenants, and project-specific tax treatment.",
)
BATTERY_DILIGENCE = "Test hourly charging and delivery, shared interconnection limits, augmentation, and contracted revenue."


def investment_memo(report: InvestmentScreen) -> str:
    case, finance = report.case, report.base.finance
    first = case.project.first_operating_year
    years = f"{first}–{first + case.project.operating_years - 1}"
    coverage = finance.equity.minimum_dscr
    coverage_label = f"{coverage:.2f}×" if coverage is not None else "No debt"
    ppa = case.ppa
    contract = (f"{ppa.export_share:.0%} PPA for {ppa.term_years} years at ${ppa.real_price_usd_per_mwh:g}/MWh"
                if ppa else "Merchant")
    diligence = DILIGENCE + ((BATTERY_DILIGENCE,) if case.storage is not None else ())
    stress_rows = "\n".join(
        f"- {row.name} ({row.assumption}) changes project NPV by "
        f"{money(row.project_npv_usd - finance.project_returns.npv_usd)}."
        for row in report.sensitivities
    )
    storage = ""
    if case.storage is not None:
        uplift = finance.project_returns.npv_usd - report.solar_only.finance.project_returns.npv_usd
        storage = (f"\n## Storage\n\nIncremental project NPV is **{money(uplift)}**. "
                   "The annual schedule subtracts displaced merchant sales and applies round-trip losses.\n")
    return (
        f"# {case.name}\n\n"
        f"**Modeled screen · {report.decision}**\n\n"
        f"{case.project.capacity_mw_ac:g} MW AC solar · {years} · {contract} · Real 2025 USD\n\n"
        f"Price basis · {case.price_source}. A regional proxy requires site-level settlement evidence.\n\n"
        + "\n".join(f"- {reason}" for reason in report.reasons)
        + f"\n\n| Metric | Result |\n|---|---:|\n"
        f"| Upfront investment | {money(finance.project.upfront_capex_usd)} |\n"
        f"| Project NPV | {money(finance.project_returns.npv_usd)} |\n"
        f"| Equity NPV | {money(finance.equity.returns.npv_usd)} |\n"
        f"| Minimum debt coverage | {coverage_label} |\n"
        f"| Combined downside project NPV | {money(report.combined_downside.npv_usd)} |\n"
        f"\n## Sensitivities\n\n{stress_rows}\n"
        + storage
        + "\n## Diligence before commitment\n\n"
        + "\n".join(f"- {item}" for item in diligence)
        + "\n"
    )
