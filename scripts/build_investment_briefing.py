"""Build the editable Phase 2 committee briefing from the case engine."""

import argparse
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.finance.cases import EXAMPLE_EQUITY, EXAMPLE_PPA, EXAMPLE_PROJECT, MARKET_PRICES, capture_price_path
from src.finance.investment import InvestmentCase, StorageAssumptions, screen_investment, value_investment
from src.finance.investment_report import money
from src.m4_briefing import Briefing, DARK_ORANGE, DIVIDER, GREY, INK, ORANGE, PALE_ORANGE, PANEL, WHITE


def build(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    asset = EXAMPLE_PROJECT
    case = InvestmentCase("Southern California solar", asset, EXAMPLE_EQUITY,
                          capture_price_path(*MARKET_PRICES["Base"], asset.operating_years),
                          "Base illustrative merchant path", EXAMPLE_PPA)
    report = screen_investment(case)
    base = report.base.finance
    year = base.project.annual[0]
    merchant = value_investment(replace(case, ppa=None)).finance
    full = value_investment(replace(case, ppa=replace(EXAMPLE_PPA, export_share=Decimal(1)))).finance
    battery = StorageAssumptions()
    hybrid = value_investment(replace(case, storage=battery))
    battery_year = hybrid.storage_years[0]
    delta_npv = hybrid.finance.project_returns.npv_usd - base.project_returns.npv_usd
    base_npv = base.project_returns.npv_usd
    coverage = base.equity.minimum_dscr
    assert coverage is not None
    source = "Source · Renewables Lab deterministic case · Real 2025 USD"
    d = Briefing(output, stem="investment_briefing", title="Screening a solar investment",
                 subject="Renewables Advisory Lab | Phase 2")

    d.start()
    d.text(44, 50, "RENEWABLES ADVISORY LAB  /  INVESTMENT COMMITTEE", 13, GREY, bold=True)
    d.lines(44, 144, "Screening a solar", "investment", size=45, leading=55, bold=True, width=475)
    d.rect(44, 274, 52, 4, ORANGE)
    d.lines(44, 308, "100 MW AC · Southern California", "25 years of operations from 2030",
            size=20, leading=34, width=475)
    d.rect(555, 137, 361, 279, PANEL)
    d.text(581, 172, "BASE CASE SCREEN", 12, GREY, bold=True)
    d.text(581, 208, report.decision, 57, DARK_ORANGE, bold=True)
    d.text(581, 297, money(base_npv), 40, bold=True)
    d.text(581, 356, "Pre-tax project NPV", 18)
    d.finish([
        "Decision sought: whether this illustrative solar case merits a capital commitment under entered assumptions.",
        "The base case sells 70% under a 15-year, $40/MWh power purchase agreement and the balance at market.",
        "Project and equity NPV are below zero. Defer the case and identify the assumptions that would have to improve.",
    ], source)

    d.start("From solar output to cash")
    d.text(44, 112, "First operating year · 70% of exports under contract", 19)
    for i, (label, value, detail) in enumerate((
        ("Solar exports", f"{year.exports_mwh:,.0f} MWh", "After 3% curtailment"),
        ("Energy sales", money(report.base.annual_sales_usd[0]), "Contract and merchant"),
        ("Operating cash", money(year.operating_cash_flow_usd), "After fixed operating cost"),
    )):
        x = 44 + i * 296
        d.rect(x, 164, 279, 145, PALE_ORANGE if i == 2 else PANEL)
        d.text(x + 17, 181, label, 16, GREY, bold=True)
        d.text(x + 17, 218, value, 33, DARK_ORANGE if i == 2 else INK, bold=True)
        d.text(x + 17, 272, detail, 15)
    d.text(44, 365, "Years 1–10 sales", 19, bold=True)
    d.text(250, 359, money(sum(report.base.annual_sales_usd[:10])), 27, bold=True)
    d.line(448, 350, 448, 416, DIVIDER, 1)
    d.text(480, 365, "Lifetime sales", 19, bold=True)
    d.text(654, 359, money(sum(report.base.annual_sales_usd)), 27, bold=True)
    d.finish([
        "Multiply 100 MW by 8,760 hours and a 27% capacity factor, then reduce it by 3% for curtailment.",
        "Contracted exports earn $40/MWh and merchant MWh earn the $20/MWh first-year capture price.",
        "Gross energy sales precede operating expense. Cash falls after contract expiry, as the exposed volume rises.",
        "Project NPV then discounts annual cash at 8% and subtracts the $192M upfront investment.",
    ], source)

    d.start("Contracts improve coverage")
    d.text(44, 106, "Minimum debt service coverage during the loan term", 19)
    x0, width = 218, 555
    target = x0 + width / 1.35 * float(report.stresses.minimum_dscr)
    d.line(target, 153, target, 409, ORANGE, 1.4)
    d.text(target - 75, 139, "1.20× screen", 13, DARK_ORANGE, width=150, align="center")
    for i, (name, finance) in enumerate((("Merchant", merchant), ("70% PPA", base), ("Full PPA", full))):
        y = 190 + i * 77
        ratio = finance.equity.minimum_dscr
        assert ratio is not None
        bar = width / 1.35 * float(ratio)
        d.text(44, y, name, 18, bold=i == 1)
        d.rect(x0, y, bar, 25, DARK_ORANGE if i == 1 else '#ADADAD')
        d.text(x0 + bar + 12, y - 2, f"{ratio:.2f}×", 18, bold=True)
        d.text(779, y - 2, money(finance.project_returns.npv_usd), 20, bold=i == 1)
    d.text(779, 139, "Project NPV", 14, GREY, bold=True)
    d.text(44, 432, "The loan terms require more cash than the project generates in its weakest year.", 18)
    d.finish([
        "Debt service coverage divides cash available after modeled taxes by loan interest and principal due.",
        "At 0.48×, each dollar of the weakest scheduled payment has about 48 cents of cash available.",
        "All three use the same project, merchant path, and 50% debt assumption. The contract changes covered volume.",
        "The 1.20× screen is an illustration. Confirm actual covenant and debt sizing at diligence.",
    ], source)

    d.start("Installed cost drives downside")
    d.text(44, 108, "One-way reduction in project NPV, $M", 19)
    selected = [row for row in report.sensitivities if row.project_npv_usd < base_npv]
    for i, row in enumerate(selected):
        y = 159 + i * 57
        impact = (base_npv - row.project_npv_usd) / 1_000_000
        bar = float(impact) * 9
        d.text(44, y + 1, row.name, 17, bold=i == 0)
        d.text(304, y + 2, row.assumption, 15, GREY)
        d.rect(412, y, bar, 24, DARK_ORANGE if i == 0 else '#ADADAD')
        d.text(423 + bar, y - 2, f"{impact:.2f}", 18, bold=True)
    d.rect(44, 445, 872, 42, PANEL)
    d.text(57, 455, f"All five adverse changes together take project NPV to {money(report.combined_downside.npv_usd)}.",
           17, bold=True)
    d.finish([
        "Compare each bar with the same base case. The installed PV cost moves from $1,920/kW to $2,304/kW.",
        "The delay assumes upfront costs stay committed at the original date and operating cash starts two years later.",
        "The model also varies power price and installed cost together. Their direct interaction is zero in this NPV model.",
        "The combined stress is a scenario, with no assigned probability.",
    ], source)

    d.start("Storage shifts merchant sales")
    d.text(44, 105, "20 MW / 80 MWh battery · first operating year", 19)
    for i, (label, value) in enumerate((
        ("Discharge sales", battery_year.discharge_sales_usd),
        ("Displaced solar sales", -battery_year.displaced_merchant_sales_usd),
        ("Battery operating cost", -battery_year.fixed_opex_usd),
        ("Additional operating cash", battery_year.incremental_cash_usd),
    )):
        y = 160 + i * 68
        d.rect(44, y, 542, 59, PALE_ORANGE if i == 3 else PANEL)
        d.text(58, y + 17, label, 18, bold=i == 3)
        d.text(424, y + 13, money(value), 23, bold=True, width=141, align="right")
    d.line(617, 153, 617, 419, ORANGE, 2)
    d.text(651, 166, "Incremental project NPV", 17, GREY, bold=True)
    d.text(651, 214, money(delta_npv), 40, DARK_ORANGE, bold=True)
    d.lines(651, 294, f"{money(battery.capex_usd)} upfront", "15 years of battery operation",
            size=17, leading=31, width=256)
    d.finish([
        "Divert only merchant solar into storage. The example charges 17,207 MWh and discharges 14,626 MWh at 85% efficiency.",
        "Subtract the solar sales foregone and apply an illustrative $45/MWh discharge uplift and $200,000 in annual fixed costs.",
        "Storage adds positive operating cash in year one. The modeled uplift over fifteen years is insufficient to cover its initial cost.",
        "Test an hourly shared-interconnection schedule and verify revenue contracts before relying on the storage case.",
    ], source)

    d.start(background=INK)
    d.text(44, 61, "Before committing capital", 43, WHITE, bold=True)
    d.rect(44, 133, 56, 4, ORANGE)
    for i, (question, evidence) in enumerate((
        ("Can total installed cost fall?", "Obtain EPC and grid upgrade quotes with a dated schedule."),
        ("Can offtake support debt?", "Compare executed contract terms with a node-level merchant curve."),
        ("Does the revised case clear downside?", "Rerun base and combined downside with site evidence."),
    )):
        top = 179 + i * 97
        d.text(44, top, question, 22, WHITE, bold=True)
        d.text(44, top + 36, evidence, 18, WHITE)
        if i < 2:
            d.line(44, top + 77, 916, top + 77, GREY)
    d.finish([
        "Defer the illustrative case as entered. Use cost and offtake thresholds to decide what evidence warrants reopening it.",
        "Ask which evidence is most likely to change the decision, and who can validate it.",
        "A screened invest decision still depends on resource, grid, commercial, financing, and tax diligence.",
    ], dark=True)

    d.start("Sources and assumptions")
    for i, (label, use, link) in enumerate((
        ("Berkeley Lab · Utility-Scale Solar, 2026", "Installed cost and PPA benchmark context",
         "https://emp.lbl.gov/utility-scale-solar/"),
        ("2025 Annual Technology Baseline · Utility PV", "Capacity factor, degradation and fixed operating cost context",
         "https://atb.nlr.gov/electricity/2025/utility-scale_pv"),
        ("2025 Annual Technology Baseline · Battery", "Duration, fixed O&M and round-trip efficiency context",
         "https://atb.nlr.gov/electricity/2025/utility-scale_battery_storage"),
        ("Berkeley Lab · Queued Up, 2025", "Interconnection lead-time context for the delay stress",
         "https://emp.lbl.gov/queues"),
        ("NLR · Cambium", "Grid scenario context for alternate price paths in the dashboard",
         "https://www.nlr.gov/analysis/cambium"),
    )):
        y = 122 + i * 71
        d.text(44, y, label, 19, DARK_ORANGE, bold=True, link=link)
        d.text(44, y + 29, use, 15)
        d.line(44, y + 53, 916, y + 53, DIVIDER)
    d.finish([
        "The deck uses the default illustrative annual price path and saved case assumptions rather than a nodal forward curve.",
        "Battery CAPEX, discharge uplift, and risk magnitudes are user-editable teaching assumptions. The linked sources supply context.",
        "The dashboard exports the submitted assumptions, full annual schedule, and ranked sensitivities.",
    ])
    d.save()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "reports" / "phase2")
    build(parser.parse_args().output)
