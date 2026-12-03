"""Streamlit results for the guided investment case."""

from dataclasses import asdict
from decimal import Decimal
from typing import cast

import altair as alt
import pandas as pd
import streamlit as st

from src.finance.investment import InvestmentScreen
from src.finance.investment_report import (
    BATTERY_DILIGENCE, DILIGENCE, cash_flow_rows, csv_rows, investment_memo, investment_snapshot, money,
)
from src.finance.solar import simple_payback_thresholds


MILLION = Decimal(1_000_000)


def cash_flow_view(report: InvestmentScreen) -> None:
    finance = report.base.finance
    operating = finance.project.annual
    sales = report.base.annual_sales_usd
    rows = pd.DataFrame(cash_flow_rows(report))
    horizon = {"Year 1": 1, "Years 1–10": min(10, len(operating)), "Project life": len(operating)}
    comparison = pd.DataFrame([
        {"Period": label, "Grid delivery (MWh)": float(rows.net_grid_delivery_mwh.iloc[:end].sum()),
         "Energy sales ($M)": float(sum(sales[:end]) / MILLION),
         "Operating cash ($M)": float(sum(row.operating_cash_flow_usd for row in operating[:end]) / MILLION)}
        for label, end in horizon.items()
    ])
    st.dataframe(comparison, hide_index=True, alt="Cash and energy at one year, ten years and over the operating life",
                 column_config={
                     "Grid delivery (MWh)": st.column_config.NumberColumn(format="localized"),
                     "Energy sales ($M)": st.column_config.NumberColumn(format="%.2f"),
                     "Operating cash ($M)": st.column_config.NumberColumn(format="%.2f"),
                 })
    first = operating[0].calendar_year
    profile = pd.concat([pd.DataFrame([{
        "Calendar year": first - 1, "Project cash": -float(finance.project.upfront_capex_usd / MILLION),
        "Equity cash": -float(finance.equity.equity_at_cod_usd / MILLION),
    }]), pd.DataFrame({
        "Calendar year": rows.calendar_year,
        "Project cash": rows.cumulative_project_cash_usd.astype(float) / 1e6,
        "Equity cash": (rows.equity_cash_flow_usd.astype(float).cumsum() - float(finance.equity.equity_at_cod_usd)) / 1e6,
    })]).melt(id_vars="Calendar year", var_name="Cash flow", value_name="Cumulative cash ($M)")
    chart = cast(alt.Chart, alt.Chart(profile).mark_line()).encode(
        x=alt.X("Calendar year:Q", scale=alt.Scale(zero=False, nice=False),
                axis=alt.Axis(format="d", tickCount=7, grid=False)),
        y="Cumulative cash ($M):Q", color=alt.Color("Cash flow:N", legend=alt.Legend(orient="bottom")),
        tooltip=[alt.Tooltip("Calendar year:Q", format="d"), "Cash flow:N",
                 alt.Tooltip("Cumulative cash ($M):Q", format=".2f")],
    )
    zero = cast(alt.Chart, alt.Chart(pd.DataFrame({"Zero": [0]})).mark_rule(strokeDash=[5, 4])).encode(
        y=alt.Y("Zero:Q", title="Cumulative cash ($M)"),
    )
    st.altair_chart((chart + zero).properties(height=250), alt="Undiscounted cumulative project and equity cash")
    st.caption("The leftmost point is the upfront investment. Payback is the first crossing of zero.")
    with st.expander("Annual energy and revenue"):
        schedule = pd.DataFrame({
            "Year": rows.calendar_year,
            "Grid delivery (MWh)": rows.net_grid_delivery_mwh.astype(float),
            "Merchant capture price ($/MWh)": rows.merchant_capture_price_usd_per_mwh.astype(float),
            "PPA sales ($M)": rows.ppa_revenue_usd.astype(float) / 1e6,
            "Total energy sales ($M)": rows.total_energy_sales_usd.astype(float) / 1e6,
            "Operating cash ($M)": rows.operating_cash_flow_usd.astype(float) / 1e6,
        })
        st.dataframe(schedule, hide_index=True, alt="Annual energy exported, capture prices, sales, and operating cash",
                     column_config={key: st.column_config.NumberColumn(format="%.2f") for key in schedule.columns[1:]})
    with st.expander("IRR, payback and debt service"):
        st.dataframe(pd.DataFrame([
            {
                "Cash flow": name, "NPV": money(returns.npv_usd),
                "IRR": f"{returns.irr:.1%}" if returns.irr is not None else "Unavailable",
                "Simple payback": f"{returns.payback_years:.1f} years" if returns.payback_years is not None else "None",
            }
            for name, returns in (("Project", finance.project_returns), ("Equity", finance.equity.returns))
        ]), hide_index=True, alt="Project and equity return metrics")
        debt = rows.loc[rows.debt_service_usd.gt(0), ["calendar_year", "debt_service_usd", "dscr"]].rename(columns={
            "calendar_year": "Year", "debt_service_usd": "Debt service ($)", "dscr": "Coverage (×)",
        })
        if not debt.empty:
            st.dataframe(debt.astype({"Debt service ($)": float, "Coverage (×)": float}), hide_index=True,
                         alt="Annual scheduled debt payments and debt service coverage",
                         column_config={"Coverage (×)": st.column_config.NumberColumn(format="%.2f")})
    if report.case.storage is None:
        with st.expander("What would make this case pay back?"):
            ppa = report.case.ppa
            cost, price = simple_payback_thresholds(finance.project, for_ppa=ppa is not None)
            st.write(f"Maximum total upfront investment for simple project payback is **{money(cost)}**.")
            if price is not None:
                label = "fixed contract price" if ppa else "flat merchant price"
                st.write(f"Minimum {label} at the entered cost is approximately **${price:,.2f}/MWh**.")
            st.caption("The thresholds change one assumption at a time.")


def risk_view(report: InvestmentScreen) -> None:
    base = report.base.finance.project_returns
    rows = pd.DataFrame([
        {"Change": row.name, "Assumption": row.assumption,
         "NPV impact ($M)": float((row.project_npv_usd - base.npv_usd) / MILLION),
         "Project IRR (%)": float(100 * row.project_irr) if row.project_irr is not None else None}
        for row in report.sensitivities
    ])
    chart = cast(alt.Chart, alt.Chart(rows).mark_bar()).encode(
        x=alt.X("NPV impact ($M):Q", axis=alt.Axis(tickCount=8)),
        y=alt.Y("Change:N", title=None, sort=rows["Change"].tolist(), axis=alt.Axis(labelLimit=165)),
        color=alt.condition(alt.datum["NPV impact ($M)"] >= 0, alt.value("#0072B2"), alt.value("#C35426")),
        tooltip=["Change:N", "Assumption:N", alt.Tooltip("NPV impact ($M):Q", format=".2f"),
                 alt.Tooltip("Project IRR (%):Q", format=".2f")],
    )
    st.altair_chart(chart.properties(height=230), alt="Ranked one-way impact of each assumption on project NPV")
    with st.expander("One-way values and IRR"):
        st.dataframe(rows, hide_index=True, alt="Changes in project NPV and stressed project IRR",
                     column_config={key: st.column_config.NumberColumn(format="%.2f") for key in rows.columns[2:]})
        st.caption("The delay case commits upfront costs on schedule and defers operating cash. "
                   f"{report.delayed_price_source}.")
    st.markdown("**Project NPV by installed PV cost and merchant price ($M)**")
    price = report.stresses.merchant_price_usd_per_mwh
    cost = report.stresses.capex_fraction
    matrix_values = [float(cell.project_npv_usd / MILLION) for cell in report.price_cost_cases]
    columns = [f"Lower price (−${price:g}/MWh)", "Entered price", f"Higher price (+${price:g}/MWh)"]
    matrix = pd.DataFrame(
        [matrix_values[i:i + 3] for i in range(0, 9, 3)], columns=pd.Index(columns),
        index=pd.Index([f"Lower cost (−{cost:.0%})", "Entered cost", f"Higher cost (+{cost:.0%})"]),
    )
    st.dataframe(matrix, alt="Project NPV across a three-by-three price and installed cost matrix",
                 column_config={column: st.column_config.NumberColumn(format="%.2f") for column in columns})
    st.caption(f"Higher cost and lower price have a {money(report.price_cost_interaction_usd)} interaction "
               "after subtracting their separate effects.")


def storage_view(report: InvestmentScreen) -> None:
    battery = report.case.storage
    if battery is None:
        return
    rows = report.base.storage_years
    finance = report.base.finance.project_returns
    solar = report.solar_only.finance.project_returns
    first = rows[0]
    st.write(f"**{battery.power_mw:g} MW / {battery.charge_capacity_mwh:g} MWh** "
             f"· {battery.operating_years} years · {battery.efficiency:.0%} round-trip efficiency")
    with st.container(horizontal=True):
        st.metric("Battery installed cost", money(battery.capex_usd))
        st.metric("Year 1 additional operating cash", money(first.incremental_cash_usd))
        st.metric("Change in project NPV", money(finance.npv_usd - solar.npv_usd))
    st.caption(f"In year 1, {first.charged_mwh:,.0f} MWh of merchant solar charges the battery and "
               f"{first.discharged_mwh:,.0f} MWh is sold after losses. The calculation subtracts displaced solar sales.")
    st.dataframe(pd.DataFrame([
        {"Year": row.calendar_year, "Charged (MWh)": float(row.charged_mwh),
         "Discharged (MWh)": float(row.discharged_mwh), "Displaced sales ($)": float(row.displaced_merchant_sales_usd),
         "Discharge sales ($)": float(row.discharge_sales_usd), "Fixed costs ($)": float(row.fixed_opex_usd)}
        for row in rows
    ]), hide_index=True, alt="Annual battery energy, displaced merchant sales, discharge sales and costs")
    st.caption("This screen uses annual charging and an assumed sale-price uplift. "
               "Verify hourly deliverability and interconnection limits before valuing storage at a site.")


def render_screen_results(report: InvestmentScreen) -> None:
    case = report.case
    finance = report.base.finance
    years = case.project.first_operating_year
    ppa = case.ppa
    offtake = f"{ppa.export_share:.0%} PPA · {ppa.term_years} years" if ppa else "Merchant"
    st.subheader(case.name)
    st.caption(f"{case.project.capacity_mw_ac.normalize():f} MW AC · {years}–{years + case.project.operating_years - 1} "
               f"· {offtake} · {case.price_source} · Real 2025 dollars")
    coverage = finance.equity.minimum_dscr
    with st.container(horizontal=True):
        st.metric("Project NPV", money(finance.project_returns.npv_usd))
        st.metric("Equity NPV", money(finance.equity.returns.npv_usd))
        st.metric("Minimum debt coverage", f"{coverage:.2f}×" if coverage is not None else "All equity")
        st.metric("Combined downside NPV", money(report.combined_downside.npv_usd))
    st.markdown(f"**Modeled screen · {report.decision}**")
    st.caption(" ".join(report.reasons))
    views = ["Cash flow", "Risks", "Decision and exports"]
    if case.storage is not None:
        views.insert(2, "Storage")
    view = st.segmented_control("Review", views, default=views[0], required=True, key="investment_result_view")
    if view == "Risks":
        risk_view(report)
    elif view == "Storage":
        storage_view(report)
    elif view == "Decision and exports":
        st.caption(f"Base project and equity NPV must clear zero. Debt coverage is tested at "
                   f"{report.stresses.minimum_dscr:.2f}× when debt is used. "
                   "The combined downside tests higher PV and interconnection costs, lower merchant prices and yield, and a delay.")
        st.markdown("**Diligence before commitment**")
        diligence = DILIGENCE + ((BATTERY_DILIGENCE,) if case.storage is not None else ())
        st.markdown("\n".join(f"- {item}" for item in diligence))
        with st.container(horizontal=True):
            st.download_button("Decision memo", investment_memo(report), "investment_memo.md", "text/markdown",
                               on_click="ignore", key="investment_memo_download")
            st.download_button("Case and results JSON", investment_snapshot(report), "investment_case.json",
                               "application/json", on_click="ignore", key="investment_case_download")
            st.download_button("Annual cash flow CSV", csv_rows(cash_flow_rows(report)), "investment_cash_flows.csv",
                               "text/csv", on_click="ignore", key="investment_cash_download")
            st.download_button("Sensitivities CSV", csv_rows([asdict(row) for row in report.sensitivities]),
                               "investment_sensitivities.csv", "text/csv", on_click="ignore",
                               key="investment_risks_download")
    else:
        cash_flow_view(report)
