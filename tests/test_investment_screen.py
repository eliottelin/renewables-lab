from dataclasses import replace
from decimal import Decimal as D
import json

import pytest

from src.finance.cases import EXAMPLE_EQUITY, EXAMPLE_PPA, EXAMPLE_PROJECT, MARKET_PRICES, capture_price_path
from src.finance.investment import InvestmentCase, StorageAssumptions, StressAssumptions, screen_investment, value_investment
from src.finance.investment_report import cash_flow_rows, investment_snapshot


BASE = InvestmentCase(
    "Southern California solar", EXAMPLE_PROJECT, EXAMPLE_EQUITY,
    capture_price_path(*MARKET_PRICES["Base"], EXAMPLE_PROJECT.operating_years),
    "Base illustrative merchant path", EXAMPLE_PPA,
)


def test_battery_revenue_reconciles_and_excludes_contracted_mwh():
    solar = value_investment(BASE).finance
    battery = StorageAssumptions()
    hybrid = value_investment(replace(BASE, storage=battery))
    row = hybrid.storage_years[0]
    assert row.charged_mwh == D("17206.83")
    assert row.discharged_mwh == D("14625.8055")
    assert row.displaced_merchant_sales_usd == row.charged_mwh * 20
    assert row.discharge_sales_usd == row.discharged_mwh * 65
    assert row.fixed_opex_usd == 200_000
    assert hybrid.finance.project.upfront_capex_usd - solar.project.upfront_capex_usd == 20_000_000
    assert len(hybrid.storage_years) == 15
    assert hybrid.finance.project.annual[15].operating_cash_flow_usd == solar.project.annual[15].operating_cash_flow_usd
    assert hybrid.finance.project.annual[0].operating_cash_flow_usd - solar.project.annual[0].operating_cash_flow_usd == (
        row.discharge_sales_usd - row.displaced_merchant_sales_usd - row.fixed_opex_usd
    )
    first = cash_flow_rows(screen_investment(replace(BASE, storage=battery)))[0]
    assert first["net_grid_delivery_mwh"] == first["exports_mwh"] - row.charged_mwh + row.discharged_mwh
    full_contract = replace(BASE, ppa=replace(EXAMPLE_PPA, export_share=D(1)), storage=battery)
    assert all(row.charged_mwh == 0 for row in value_investment(full_contract).storage_years)


def test_stress_effects_reconcile_to_the_entered_case_and_delay():
    report = screen_investment(BASE)
    base = report.base.finance.project_returns.npv_usd
    assert base == pytest.approx(D("-147427745.23"), abs=D(".01"))
    changes = {row.name: row.project_npv_usd - base for row in report.sensitivities}
    assert changes["Installed PV cost up"] == -38_400_000
    assert changes["Interconnection overrun"] == -10_000_000
    assert report.price_cost_interaction_usd == 0
    capex = report.base.finance.project.upfront_capex_usd
    assert changes["Operating delay"] == pytest.approx((base + capex) / D("1.08")**2 - capex - base)
    assert report.decision == "Defer"
    shifted = screen_investment(BASE, delayed_prices=(D(100),) * 25)
    assert shifted.delayed_merchant_prices[0] == 100
    assert shifted.combined_downside.npv_usd > report.combined_downside.npv_usd


def test_decision_hurdles_and_exact_exports():
    low_cost = replace(BASE, project=replace(EXAMPLE_PROJECT, capex_usd_per_kw_ac=D(100)),
                       equity=replace(EXAMPLE_EQUITY, loan=None), ppa=None,
                       merchant_prices=(D(65),) * 25, interconnection_cost_usd=D(1_000_000))
    report = screen_investment(low_cost)
    assert report.decision == "Invest"
    assert report.base.finance.equity.minimum_dscr is None
    assert report.base.finance.project.upfront_capex_usd == 11_000_000
    assert screen_investment(low_cost, StressAssumptions(merchant_price_usd_per_mwh=D(100))).decision == "Revise"
    snapshot = json.loads(investment_snapshot(report))
    assert D(snapshot["case"]["interconnection_cost_usd"]) == 1_000_000
    assert D(snapshot["project_returns"]["npv_usd"]) == report.base.finance.project_returns.npv_usd
    rows = cash_flow_rows(report)
    assert len(rows) == 25 and rows[0]["calendar_year"] == 2030
    assert rows[-1]["cumulative_project_cash_usd"] == (
        sum(row["operating_cash_flow_usd"] for row in rows) - 11_000_000
    )
