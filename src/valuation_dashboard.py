"""Guided Streamlit view for the solar project examples and sensitivities."""

from dataclasses import asdict, dataclass, field, replace
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from itertools import accumulate
from typing import cast

import altair as alt
import pandas as pd
import streamlit as st

from src.finance.cases import (
    EXAMPLE_EQUITY, EXAMPLE_PPA, EXAMPLE_PROJECT, MARKET_PRICES, OFFTAKE,
    CaseResult, Sp15SolarPrice, capture_price_path, evaluate_case,
)
from src.finance.financing import EquityAssumptions, TermLoan
from src.finance.grid_prices import GridPriceScenario
from src.finance.investment import InvestmentCase, InvestmentScreen, StorageAssumptions, StressAssumptions, screen_investment
from src.finance.solar import FixedPricePpa, SolarProject, simple_payback_thresholds
from src.dashboard_runtime import ui_module
from src.long_run_forecast import ML_SOURCE, XGBOOST_SOURCE, monthly_price_projection


COMPARE = "Compare contracts"
STRESS = "Stress-test a contract"
SCREEN = "Investment case"
COST_LEVELS = ("Lower cost", "Entered cost", "Higher cost")
MILLION = Decimal(1_000_000)


@dataclass(frozen=True)
class Scenario:
    market: str
    cost_level: str
    offtake: str
    project: SolarProject
    ppa: FixedPricePpa | None
    equity: EquityAssumptions
    result: CaseResult
    price_source: Sp15SolarPrice | None = None


@dataclass
class ValuationSession:
    step: int = 1
    goal: str = COMPARE
    market: str = "Base"
    offtake: str = "Partial PPA"
    inputs: dict[str, int | float] = field(default_factory=dict)
    cases: tuple[Scenario, ...] = ()
    run_number: int = 0
    observed_price: Sp15SolarPrice | None = None
    grid_scenario: GridPriceScenario | None = None
    next_year_anchor: tuple[int, str, Decimal] | None = None
    case_name: str = "Southern California solar"
    include_storage: bool = False
    screening: InvestmentScreen | None = None


def valuation_draft() -> ValuationSession:
    if "valuation_session" not in st.session_state:
        st.session_state.valuation_session = ValuationSession()
    draft: ValuationSession = st.session_state.valuation_session
    if not hasattr(draft, "case_name"):
        draft.case_name, draft.include_storage, draft.screening = "Southern California solar", False, None
    scenario = draft.grid_scenario
    if scenario is not None and not hasattr(scenario, "source"):
        draft.grid_scenario = GridPriceScenario(scenario.name, scenario.points)
    return draft


def open_projection_in_valuation(
    market: str, first_year: int, operating_years: int, anchors: tuple[Decimal, Decimal],
) -> None:
    draft = valuation_draft()
    draft.goal, draft.market, draft.step = COMPARE, market, 2
    draft.observed_price = None
    draft.next_year_anchor = None
    draft.inputs.update(
        first_year=first_year, life=operating_years, first_price=float(anchors[0]), tenth_price=float(anchors[1]),
    )
    st.session_state.dashboard_view = "Project valuation"


def open_grid_in_valuation(scenario: GridPriceScenario, first_year: int, operating_years: int) -> None:
    draft = valuation_draft()
    draft.goal, draft.market, draft.step = COMPARE, scenario.source, 2
    draft.grid_scenario = scenario
    draft.observed_price = None
    draft.next_year_anchor = None
    draft.inputs.update(first_year=first_year, life=operating_years)
    st.session_state.dashboard_view = "Project valuation"


def open_next_year_in_valuation(year: int, model: str, price: float) -> None:
    draft = valuation_draft()
    draft.goal, draft.market, draft.step = COMPARE, "Custom", 2
    draft.observed_price = None
    draft.next_year_anchor = (year, model, Decimal(str(price)))
    draft.inputs.update(first_year=year, first_price=price)
    st.session_state.dashboard_view = "Project valuation"


def render_price_projection(
    grid: dict[str, GridPriceScenario] | None = None,
    *,
    comparison: dict[str, GridPriceScenario] | None = None,
    other_model: dict[str, GridPriceScenario] | None = None,
    monthly_profiles: pd.DataFrame | None = None,
) -> None:
    st.subheader("Solar capture-price projection")
    st.caption("Scenario-based prices for uncontracted solar sales, in real 2025 dollars.")
    if grid is not None:
        market = st.selectbox("Grid scenario", tuple(grid), key="projection_grid", persist_state="session")
    else:
        market = st.segmented_control(
            "Price scenario", (*MARKET_PRICES, "Custom"), default="Base", required=True,
            key="projection_market", persist_state="session",
        ) or "Base"
    left, right = st.columns(2)
    with left:
        first_year = st.number_input(
            "First operating year", 2027, 2070, EXAMPLE_PROJECT.first_operating_year,
            key="projection_first_year", required=True, persist_state="session",
        )
    with right:
        operating_years = st.number_input(
            "Operating life (years)", 20, 30, EXAMPLE_PROJECT.operating_years,
            key="projection_operating_years", required=True, persist_state="session",
        )
    anchors = MARKET_PRICES.get(market, MARKET_PRICES["Base"])
    if market == "Custom":
        with left:
            first = st.number_input(
                "Year 1 capture price ($/MWh)", -1000., 2000., float(anchors[0]), step=1.,
                format="%.2f", key="projection_year_one", required=True, persist_state="session",
            )
        with right:
            tenth = st.number_input(
                "Year 10 capture price ($/MWh)", -1000., 2000., float(anchors[1]), step=1.,
                format="%.2f", key="projection_year_ten", required=True, persist_state="session",
            )
        anchors = (Decimal(str(first)), Decimal(str(tenth)))
    scenario = grid[market] if grid is not None else None
    if scenario is not None:
        try:
            prices = scenario.annual_prices(first_year, operating_years)
        except ValueError as exc:
            st.warning(str(exc))
            return
        if comparison is None:
            st.caption("Cambium 2024 CAISO regional energy-cost proxy, weighted by modeled utility solar generation. "
                       "Interpolate between model years and hold 2050 prices afterward.")
        else:
            st.caption("Both models use projected utility-scale solar share. The paths hold their 2050 prices afterward.")
    else:
        prices = capture_price_path(*anchors, operating_years)
        st.caption(f"Year 1 · {prices[0]:,.2f} $/MWh → year 10 · {prices[9]:,.2f} $/MWh. "
                   "The year-10 price is held for the rest of the project.")
    period = "Calendar year"
    price = "Capture price ($/MWh)"
    path = pd.DataFrame({
        period: range(first_year, first_year + operating_years),
        price: [float(value) for value in prices],
    })
    method_labels = {price: scenario.source} if scenario is not None else {}
    if comparison is not None and scenario is not None:
        benchmark = comparison[market].annual_prices(first_year, operating_years)
        path["Cambium benchmark ($/MWh)"] = [float(value) for value in benchmark]
        method_labels["Cambium benchmark ($/MWh)"] = "Cambium"
    if other_model is not None:
        other = other_model[market]
        column = f"{other.source} ($/MWh)"
        path[column] = [float(value) for value in other.annual_prices(first_year, operating_years)]
        method_labels[column] = other.source
    st.button(
        "Use price path in valuation", type="primary", key="projection_open_valuation",
        on_click=open_grid_in_valuation if scenario is not None else open_projection_in_valuation,
        args=(scenario, first_year, operating_years) if scenario is not None else
             (market, first_year, operating_years, anchors),
        help=(f"Open valuation with {scenario.source}'s annual prices and the selected operating life."
              if scenario is not None and comparison is not None else
              "Open the project assumptions with this price path and operating life."),
    )

    resolution = "Annual"
    if monthly_profiles is not None:
        resolution = st.segmented_control(
            "Price interval", ("Annual", "Monthly"), default="Annual", required=True,
            key="long_run_price_interval", persist_state="session",
        ) or "Annual"
    if resolution == "Monthly" and monthly_profiles is not None:
        path = monthly_price_projection(monthly_profiles, market, path.set_index(period)).reset_index()
        period = "Month"
        st.caption("Monthly estimates follow Cambium seasonality. Solar-weighted prices match each annual estimate.")
        options = ["All project years", *(str(year) for year in range(first_year, first_year + operating_years))]
        year = st.selectbox("Chart year", options, index=1, key="long_run_chart_year")
        visible = path if year == options[0] else path.loc[path["Month"].dt.year.eq(int(year))]
        x = alt.X("Month:T", scale=alt.Scale(type="utc"), axis=alt.Axis(
            format="%b %Y" if year != options[0] else "%Y", tickCount=7,
        ))
        date_tip = alt.Tooltip("Month:T", timeUnit="utcyearmonth", format="%b %Y")
    else:
        visible = path
        x = alt.X(f"{period}:Q", scale=alt.Scale(zero=False, nice=False), axis=alt.Axis(format="d", tickCount=7))
        date_tip = alt.Tooltip(f"{period}:Q", format="d")
    plot = visible
    tips: list[alt.Tooltip | str] = [date_tip, alt.Tooltip(f"{price}:Q", format=".2f")]
    if comparison is not None:
        plot = visible[[period, *method_labels]].rename(columns=method_labels).melt(
            id_vars=period, var_name="Method", value_name=price,
        )
        tips.insert(1, "Method:N")
    chart = cast(alt.Chart, alt.Chart(plot).mark_line()).encode(
        x=x, y=alt.Y(f"{price}:Q"), tooltip=tips,
    )
    if comparison is not None:
        chart = chart.encode(
            color=alt.Color("Method:N", legend=alt.Legend(orient="bottom"),
                            scale=alt.Scale(domain=[ML_SOURCE, XGBOOST_SOURCE, "Cambium"],
                                            range=["#0072B2", "#9C427C", "#D97706"])),
        )
    st.altair_chart(chart, width="stretch", height=275 if comparison is not None else 230,
                    alt=f"{resolution} projected solar capture prices")
    with st.expander(f"{resolution} prices"):
        if resolution == "Monthly":
            path["Month"] = path["Month"].dt.strftime("%Y-%m")
        column_config = {column: st.column_config.NumberColumn(format="%.2f") for column in path.columns
                         if column.endswith("($/MWh)")}
        if resolution == "Monthly":
            column_config["Solar generation weight"] = st.column_config.NumberColumn(format="percent")
        st.dataframe(path, hide_index=True, alt=f"{resolution} projected solar capture-price table",
                     column_config=column_config)
        if resolution == "Monthly":
            export = path.rename(columns={column: f"{method} ($/MWh)" for column, method in method_labels.items()})
            st.download_button("Monthly prices CSV", export.to_csv(index=False), "long_run_solar_monthly.csv",
                               "text/csv", on_click="ignore")


def number(
    draft: ValuationSession, name: str, label: str, default: float, minimum: float, maximum: float,
    *, step: float = 1.0, help_text: str | None = None,
) -> float:
    return st.number_input(
        label, min_value=minimum, max_value=maximum, value=float(draft.inputs.get(name, default)),
        step=step, key=f"valuation_{name}", help=help_text, format="%.2f",
    )


def whole(draft: ValuationSession, name: str, label: str, default: int, minimum: int, maximum: int) -> int:
    return st.number_input(
        label, min_value=minimum, max_value=maximum, value=int(draft.inputs.get(name, default)),
        step=1, key=f"valuation_{name}",
    )


def choose_comparison(draft: ValuationSession) -> None:
    with st.container(border=True):
        st.subheader("Choose a comparison")
        goal = st.segmented_control(
            "What would you like to compare?", (COMPARE, STRESS), default=draft.goal,
            required=True, key="valuation_goal",
        ) or COMPARE
        market = draft.market
        offtake = draft.offtake
        if goal == COMPARE:
            st.caption("Compare merchant sales, a partial power purchase agreement (PPA), and a full PPA.")
            imported = (draft.grid_scenario.source,) if draft.grid_scenario is not None else ()
            markets = (*MARKET_PRICES, "Custom", *imported)
            market = st.segmented_control(
                "Merchant capture-price scenario", markets,
                default=market if market in markets else "Base", required=True, key="valuation_market",
                help="The price per exported MWh after weighting by solar production. "
                     "Each preset is a long-term scenario for uncontracted energy.",
            ) or "Base"
        else:
            st.caption("Hold the contract fixed and see what changes across power prices and installed costs.")
            offtake = st.segmented_control(
                "Contract to stress-test", OFFTAKE, default=offtake, required=True, key="valuation_offtake",
            ) or "Partial PPA"
        if st.button("Continue", type="primary", key="valuation_choose"):
            draft.goal, draft.market, draft.offtake = goal, market, offtake
            draft.step = 2
            st.rerun()


def define_investment(draft: ValuationSession) -> None:
    st.header("Define investment case")
    st.caption("Southern California solar · CAISO / SP15 context · Real 2025 dollars")
    imported = (draft.grid_scenario.source,) if draft.grid_scenario is not None else ()
    markets = (*MARKET_PRICES, "Custom", *imported)
    with st.form("investment_scope", enter_to_submit=False):
        name = st.text_input("Case name", draft.case_name, max_chars=100, key="investment_name")
        left, right = st.columns(2)
        with left:
            market = st.selectbox("Merchant price path", markets, index=markets.index(draft.market)
                                  if draft.market in markets else markets.index("Base"),
                                  key="investment_market")
        with right:
            offtake = st.selectbox("Sales contract", OFFTAKE, index=OFFTAKE.index(draft.offtake),
                                   key="investment_offtake")
        include_storage = st.checkbox("Compare solar with solar plus battery", draft.include_storage,
                                      key="investment_storage")
        st.caption("The merchant path prices uncontracted exports. Custom accepts signed prices. "
                   "A regional forecast proxies the market and requires site-level settlement data for diligence.")
        with st.container(horizontal=True):
            resume = st.form_submit_button("Review assumptions", type="primary", key="investment_continue")
            back = st.form_submit_button("Back", key="investment_back")
    if resume or back:
        draft.case_name = name.strip()
        draft.market, draft.offtake = market, offtake
        draft.include_storage = include_storage
        if back:
            draft.goal = COMPARE
            st.rerun()
        if not draft.case_name:
            st.error("Enter a case name.")
        else:
            draft.step = 2
            st.rerun()


def investment_controls(draft: ValuationSession, submitted: dict[str, int | float]) -> None:
    with st.expander("Risk scenarios and decision criteria"):
        left, right = st.columns(2)
        with left:
            submitted["stress_cost"] = number(draft, "stress_cost", "PV installed cost change (±%)", 20., 0., 100.)
            submitted["stress_price"] = number(draft, "stress_price", "Merchant price change (±$/MWh)", 5., 0., 500.)
            submitted["stress_upgrade"] = number(draft, "stress_upgrade", "Grid upgrade overrun ($M)", 10., 0., 1000.)
        with right:
            submitted["stress_delay"] = whole(draft, "stress_delay", "Operating delay (years)", 2, 0, 10)
            submitted["stress_generation"] = number(draft, "stress_generation", "Lower solar generation (%)", 10., 0., 100.)
            submitted["min_dscr"] = number(draft, "min_dscr", "Minimum debt coverage (×)", 1.2, 0., 5., step=.05)
        st.caption("The delay stress defers operating cash after the original capital commitment. "
                   "The combined downside applies all five adverse moves.")
    if not draft.include_storage:
        return
    with st.expander("Battery assumptions", expanded=True):
        left, middle, right = st.columns(3)
        with left:
            submitted["battery_power"] = number(draft, "battery_power", "Power (MW)", 20., .1, 1000.)
            submitted["battery_duration"] = number(draft, "battery_duration", "Duration (hours)", 4., .1, 12.)
            submitted["battery_efficiency"] = number(draft, "battery_efficiency", "Round-trip efficiency (%)", 85., 1., 100.)
        with middle:
            submitted["battery_capex"] = number(draft, "battery_capex", "Installed cost ($/kWh)", 250., 0., 5000.)
            submitted["battery_opex"] = number(draft, "battery_opex", "Fixed operating cost ($/kW/year)", 10., 0., 1000.)
            submitted["battery_life"] = whole(draft, "battery_life", "Operating life (years)", 15, 1, 30)
        with right:
            submitted["battery_cycles"] = whole(draft, "battery_cycles", "Equivalent charge cycles/year", 250, 0, 365)
            submitted["battery_charge"] = number(draft, "battery_charge", "Merchant energy available to charge (%)",
                                                25., 0., 100.)
            submitted["battery_premium"] = number(draft, "battery_premium", "Discharge price uplift ($/MWh)",
                                                  45., -1000., 1000.)
        st.caption("The annual model values solar charging and shifted energy sales. It deducts foregone merchant sales "
                   "and excludes capacity payments, shared interconnection limits and battery replacement.")


def assumption_form(draft: ValuationSession) -> None:
    screening = draft.goal == SCREEN
    st.subheader("Review investment assumptions" if screening else "Review assumptions")
    project, ppa, equity = EXAMPLE_PROJECT, EXAMPLE_PPA, EXAMPLE_EQUITY
    start = int(draft.inputs.get("first_year", project.first_operating_year))
    life = int(draft.inputs.get("life", project.operating_years))
    years = f"{start}–{start + life - 1}"
    if draft.goal == STRESS:
        st.caption(f"{years} · {draft.offtake} · Three merchant price paths")
    elif draft.market in MARKET_PRICES:
        first, tenth = MARKET_PRICES[draft.market]
        st.caption(f"{years} · {draft.market} capture prices · {first:g} $/MWh in year 1 · "
                   f"{tenth:g} $/MWh from year 10")
    elif draft.grid_scenario is not None and draft.market == draft.grid_scenario.source:
        st.caption(f"{years} · {draft.grid_scenario.label} · Regional solar capture proxy")
    else:
        st.caption(f"{years} · Custom capture prices")

    if screening:
        with st.expander("Source notes for the example assumptions"):
            st.markdown(
                "The solar example uses a 2025 CAISO installed-cost benchmark from Berkeley Lab and "
                "performance and operating-cost context from the 2025 Annual Technology Baseline. "
                "The asset, offtake, debt, tax, stress ranges, and battery prices are teaching assumptions."
                "\n\n"
                "[Solar cost and PPA benchmarks](https://eta-publications.lbl.gov/sites/default/files/2026-10/utility_scale_solar_2026_edition_slides.pdf) · "
                "[Solar cost and performance](https://atb.nlr.gov/electricity/2025/utility-scale_pv) · "
                "[Battery assumptions context](https://atb.nlr.gov/electricity/2025/utility-scale_battery_storage)"
            )
    elif draft.goal == COMPARE and st.button("Screen this investment", key="investment_from_comparison"):
        draft.goal, draft.step = SCREEN, 1
        st.rerun()

    assert equity.loan is not None
    loan = equity.loan
    submitted: dict[str, int | float] = {}
    with st.form("valuation_assumptions", enter_to_submit=False):
        left, right = st.columns(2)
        with left:
            submitted["capacity"] = number(draft, "capacity", "Project size (MW AC)",
                                           float(project.capacity_mw_ac), 1., 1000.)
        with right:
            submitted["capex"] = number(draft, "capex", "Installed cost ($/kW AC)",
                                        float(project.capex_usd_per_kw_ac), 100., 10000., step=50.)
        if screening:
            left, center, right = st.columns(3)
            with left:
                submitted["first_year"] = whole(draft, "first_year", "First operating year",
                                                project.first_operating_year, 2027, 2070)
            with center:
                submitted["life"] = whole(draft, "life", "Operating life (years)", project.operating_years, 20, 30)
            with right:
                submitted["interconnection"] = number(
                    draft, "interconnection", "Additional interconnection cost ($M)", 0., 0., 1000.,
                    help_text="Enter only upgrades outside the installed solar cost above.",
                )
        if draft.goal == COMPARE or draft.offtake != "Merchant":
            left, right = st.columns(2)
            with left:
                submitted["ppa_price"] = number(draft, "ppa_price", "Fixed PPA price ($/MWh)",
                                                float(ppa.real_price_usd_per_mwh), 0., 500.)
            with right:
                submitted["ppa_term"] = whole(draft, "ppa_term", "PPA term (years)", ppa.term_years, 1, 30)
        if draft.goal == STRESS:
            submitted["cost_swing"] = st.slider(
                "Installed cost change in each direction (%)", 5, 50, int(draft.inputs.get("cost_swing", 20)),
                step=5, key="valuation_cost_swing",
            )
        elif draft.market == "Custom":
            anchor = draft.observed_price
            observed = float(anchor.usd_per_mwh) if anchor is not None else 0.
            left, right = st.columns(2)
            with left:
                submitted["first_price"] = number(draft, "first_price", "Year 1 capture price ($/MWh)",
                                                   float(MARKET_PRICES["Base"][0]),
                                                   min(-1000., observed), max(2000., observed))
            with right:
                submitted["tenth_price"] = number(draft, "tenth_price", "Year 10 capture price ($/MWh)",
                                                   float(MARKET_PRICES["Base"][1]), -1000., 2000.)
            if anchor is not None:
                st.caption(f"Imported benchmark {anchor.usd_per_mwh:,.2f} $/MWh · SP15 solar · {anchor.period}. "
                           "The observed value is copied as a scenario input at face value.")
            if draft.next_year_anchor is not None:
                year, model, _ = draft.next_year_anchor
                st.caption(f"Year 1 prefilled from {year} {model}. "
                           "The forecast number is used at face value in the real-dollar scenario.")
            st.caption("The price changes gradually through year 10, then holds for the rest of the project.")

        with st.expander("Energy, operating costs and financing"):
            left, right = st.columns(2)
            with left:
                if not screening:
                    submitted["first_year"] = whole(draft, "first_year", "First operating year",
                                                    project.first_operating_year, 2027, 2070)
                submitted["capacity_factor"] = number(
                    draft, "capacity_factor", "Capacity factor before curtailment (%)",
                    float(project.pre_curtailment_capacity_factor * 100), 0., 100.,
                    help_text="Annual MWh as a share of running at full AC power for 8,760 hours.",
                )
                submitted["degradation"] = number(draft, "degradation", "Annual degradation (%)",
                                                  float(project.annual_degradation * 100), 0., 10., step=.1)
                submitted["opex"] = number(draft, "opex", "Fixed operating cost ($/kW AC/year)",
                                           float(project.fixed_opex_usd_per_kw_ac_year), 0., 500.)
            with right:
                if not screening:
                    submitted["life"] = whole(draft, "life", "Operating life (years)", project.operating_years, 20, 30)
                submitted["curtailment"] = number(draft, "curtailment", "Curtailment (%)",
                                                  float(project.curtailment_fraction * 100), 0., 100.)
                if draft.goal == COMPARE or draft.offtake == "Partial PPA":
                    submitted["ppa_share"] = number(draft, "ppa_share", "Share sold under partial PPA (%)",
                                                    float(ppa.export_share * 100), 1., 99.)
                submitted["project_discount"] = number(draft, "project_discount", "Project discount rate (%)",
                                                       float(project.real_discount_rate * 100), 0., 50.)
            left, right = st.columns(2)
            with left:
                submitted["debt_share"] = number(draft, "debt_share", "Capital financed with debt (%)",
                                                  float(loan.debt_share * 100), 0., 99.,
                                                  help_text="Set to 0 for an all-equity case.")
                submitted["debt_term"] = whole(draft, "debt_term", "Loan term (years)", loan.term_years, 1, 30)
                submitted["tax_rate"] = number(draft, "tax_rate", "Simplified cash tax rate (%)",
                                               float(equity.cash_tax_rate * 100), 0., 100.)
            with right:
                submitted["debt_rate"] = number(draft, "debt_rate", "Real interest rate (%)",
                                                 float(loan.real_interest_rate * 100), 0., 50.)
                submitted["equity_discount"] = number(draft, "equity_discount", "Equity discount rate (%)",
                                                       float(equity.real_discount_rate * 100), 0., 50.)
                submitted["depreciation"] = whole(draft, "depreciation", "Tax depreciation (years)",
                                                   equity.depreciation_years, 1, 40)
        if screening:
            investment_controls(draft, submitted)
        with st.container(horizontal=True):
            run = st.form_submit_button("Run investment case" if screening else "Run valuation",
                                        type="primary", key="valuation_run")
            back = st.form_submit_button("Back to case setup" if screening else "Back to comparison",
                                         key="valuation_back")

    if back or run:
        draft.inputs.update(submitted)
    if back:
        draft.step = 1
        st.rerun()
    if run:
        try:
            if screening:
                draft.screening = run_screen(draft, submitted)
            else:
                draft.cases = run_comparison(draft, submitted)
        except ValueError as exc:
            st.error(str(exc))
        else:
            draft.step = 3
            draft.run_number += 1
            st.rerun()


def project_and_equity(inputs: dict[str, int | float]) -> tuple[SolarProject, EquityAssumptions, dict[str, Decimal]]:
    values = {name: Decimal(str(value)) for name, value in inputs.items()}
    project = SolarProject(
        int(inputs["first_year"]), int(inputs["life"]), values["capacity"],
        values["capacity_factor"] / 100, values["curtailment"] / 100, values["degradation"] / 100,
        values["capex"], values["opex"], values["project_discount"] / 100,
    )
    loan = None
    if values["debt_share"] > 0:
        loan = TermLoan(values["debt_share"] / 100, values["debt_rate"] / 100, int(inputs["debt_term"]))
    equity = EquityAssumptions(
        values["equity_discount"] / 100, values["tax_rate"] / 100, int(inputs["depreciation"]), loan,
    )
    return project, equity, values


def selected_price_path(
    draft: ValuationSession, project: SolarProject, values: dict[str, Decimal],
) -> tuple[str, tuple[Decimal, ...]]:
    grid = draft.grid_scenario
    if grid is not None and draft.market == grid.source:
        return grid.label, grid.annual_prices(project.first_operating_year, project.operating_years)
    anchors = ((values["first_price"], values["tenth_price"]) if draft.market == "Custom"
               else MARKET_PRICES[draft.market])
    name = draft.market
    anchor = draft.next_year_anchor
    if name == "Custom" and anchor is not None and (anchor[0], anchor[2]) == (project.first_operating_year, anchors[0]):
        name = f"{anchor[0]} {anchor[1]} + custom path"
    return name, capture_price_path(*anchors, project.operating_years)


def run_screen(draft: ValuationSession, inputs: dict[str, int | float]) -> InvestmentScreen:
    project, equity, values = project_and_equity(inputs)
    source, prices = selected_price_path(draft, project, values)
    if source in MARKET_PRICES:
        source = f"{source} illustrative merchant path"
    elif source == "Custom":
        anchor = draft.observed_price
        source = (f"SP15 observed solar capture, {anchor.period}, + custom path"
                  if anchor is not None and anchor.usd_per_mwh == prices[0] else "Custom merchant path")
    ppa = None
    if draft.offtake != "Merchant":
        share = values["ppa_share"] / 100 if draft.offtake == "Partial PPA" else Decimal(1)
        ppa = FixedPricePpa(int(inputs["ppa_term"]), share, values["ppa_price"])
    battery = None
    if draft.include_storage:
        battery = StorageAssumptions(
            values["battery_power"], values["battery_duration"], values["battery_efficiency"] / 100,
            int(inputs["battery_cycles"]), values["battery_charge"] / 100, values["battery_premium"],
            values["battery_capex"], values["battery_opex"], int(inputs["battery_life"]),
        )
    stresses = StressAssumptions(
        values["stress_cost"] / 100, values["stress_price"], values["stress_upgrade"] * MILLION,
        int(inputs["stress_delay"]), values["stress_generation"] / 100, values["min_dscr"],
    )
    grid = draft.grid_scenario
    delayed_prices = None
    if grid is not None and draft.market == grid.source and stresses.delay_years:
        delay = stresses.delay_years
        delayed_prices = grid.annual_prices(project.first_operating_year, project.operating_years + delay)[delay:]
    return screen_investment(
        InvestmentCase(draft.case_name, project, equity, prices, source, ppa,
                       values["interconnection"] * MILLION, battery),
        stresses, delayed_prices=delayed_prices,
    )


def run_comparison(draft: ValuationSession, inputs: dict[str, int | float]) -> tuple[Scenario, ...]:
    project, equity, values = project_and_equity(inputs)
    compare = draft.goal == COMPARE
    if compare:
        name, prices = selected_price_path(draft, project, values)
        markets = {name: prices}
        costs = {"Entered cost": project.capex_usd_per_kw_ac}
    else:
        markets = {
            name: capture_price_path(*anchors, project.operating_years) for name, anchors in MARKET_PRICES.items()
        }
        change = values["cost_swing"] / 100
        costs = dict(zip(COST_LEVELS, (values["capex"] * multiplier for multiplier in (1-change, 1, 1+change)),
                         strict=True))
    contracts = OFFTAKE if compare else (draft.offtake,)
    cases = []
    for market, prices in markets.items():
        for cost_level, cost in costs.items():
            sized = replace(project, capex_usd_per_kw_ac=cost)
            for offtake in contracts:
                ppa = None
                if offtake != "Merchant":
                    share = values["ppa_share"] / 100 if offtake == "Partial PPA" else Decimal(1)
                    ppa = FixedPricePpa(int(inputs["ppa_term"]), share, values["ppa_price"])
                result = evaluate_case(sized, prices, ppa, equity)
                observed = draft.observed_price
                price_source = (
                    observed
                    if market == "Custom" and observed is not None and prices[0] == observed.usd_per_mwh
                    else None
                )
                cases.append(Scenario(market, cost_level, offtake, sized, ppa, equity, result, price_source))
    return tuple(cases)


def money(value: Decimal) -> str:
    return f"{'−' if value < 0 else ''}${abs(value) / MILLION:,.2f}M"


def summary_rows(cases: tuple[Scenario, ...]) -> pd.DataFrame:
    rows = []
    for scenario in cases:
        result = scenario.result
        first = result.project.annual[0]
        decade_sales = sum(row.ppa_revenue_usd + row.merchant_revenue_usd for row in result.project.annual[:10])
        project, equity = result.project_returns, result.equity.returns
        coverage = result.equity.minimum_dscr
        rows.append({
            "Contract": scenario.offtake, "Price path": scenario.market, "Installed cost case": scenario.cost_level,
            "Cost ($/kW AC)": float(scenario.project.capex_usd_per_kw_ac),
            "Year 1 sales ($M)": float((first.ppa_revenue_usd + first.merchant_revenue_usd) / MILLION),
            "Years 1–10 sales ($M)": float(decade_sales / MILLION),
            "Project NPV ($M)": float(result.project.npv_usd / MILLION),
            "Equity NPV ($M)": float(equity.npv_usd / MILLION),
            "Project IRR (%)": float(100 * project.irr) if project.irr is not None else None,
            "Equity IRR (%)": float(100 * equity.irr) if equity.irr is not None else None,
            "Project payback (years)": float(project.payback_years) if project.payback_years is not None else None,
            "Equity payback (years)": float(equity.payback_years) if equity.payback_years is not None else None,
            "Min. debt coverage (×)": float(coverage) if coverage is not None else None,
        })
    return pd.DataFrame(rows)


def download_tables(cases: tuple[Scenario, ...], summary: pd.DataFrame) -> None:
    assumptions = []
    annual = []
    for scenario in cases:
        result = scenario.result
        identifiers = {"price_path": scenario.market, "installed_cost_case": scenario.cost_level,
                       "contract": scenario.offtake}
        ppa = scenario.ppa
        loan = scenario.equity.loan
        anchor = scenario.price_source
        assumptions.append({
            **identifiers, **asdict(scenario.project), "currency_basis": "Real 2025 USD",
            "first_year_merchant_price_usd_per_mwh": result.project.annual[0].merchant_capture_price_usd_per_mwh,
            "year_ten_merchant_price_usd_per_mwh": result.project.annual[9].merchant_capture_price_usd_per_mwh,
            "year_one_observed_hub": "SP15" if anchor else None,
            "year_one_observed_start_pt": anchor.start if anchor else None,
            "year_one_observed_end_pt": anchor.end if anchor else None,
            "ppa_term_years": ppa.term_years if ppa else 0,
            "ppa_export_share": ppa.export_share if ppa else 0,
            "ppa_real_price_usd_per_mwh": ppa.real_price_usd_per_mwh if ppa else None,
            "equity_real_discount_rate": scenario.equity.real_discount_rate,
            "cash_tax_rate": scenario.equity.cash_tax_rate, "depreciation_years": scenario.equity.depreciation_years,
            "debt_share": loan.debt_share if loan else 0, "real_interest_rate": loan.real_interest_rate if loan else None,
            "debt_term_years": loan.term_years if loan else 0,
            "upfront_capex_usd": result.project.upfront_capex_usd,
            "debt_at_cod_usd": result.equity.debt_at_cod_usd, "equity_at_cod_usd": result.equity.equity_at_cod_usd,
        })
        annual.extend(
            {**identifiers, **asdict(ops), **asdict(finance)}
            for ops, finance in zip(result.project.annual, result.equity.annual, strict=True)
        )
    with st.container(horizontal=True):
        for label, data, filename in (
            ("Assumptions CSV", pd.DataFrame(assumptions), "valuation_assumptions.csv"),
            ("Summary CSV", summary, "valuation_summary.csv"),
            ("Annual cash flow CSV", pd.DataFrame(annual), "valuation_cash_flows.csv"),
        ):
            st.download_button(label, data.to_csv(index=False), filename, "text/csv", on_click="ignore")


def chart_detail(scenario: Scenario, run_number: int) -> None:
    result = scenario.result
    chart_view = st.segmented_control(
        "Show", ("Annual cash flow", "Payback", "Debt coverage"), default="Annual cash flow", required=True,
        key=f"valuation_chart_{run_number}",
    )
    if chart_view == "Payback":
        draw_payback(scenario)
        return
    if chart_view == "Debt coverage":
        frame = pd.DataFrame([
            {"Year": row.calendar_year, "Coverage": float(row.dscr)}
            for row in result.equity.annual if row.dscr is not None
        ])
        if frame.empty:
            st.caption("Debt coverage applies only when scheduled loan payments are due.")
            return
        worst = frame.loc[frame["Coverage"].idxmin()]
        if worst.Coverage < 0:
            st.caption(f"Cash available falls below zero in {worst.Year:.0f}, when debt is still due.")
        elif worst.Coverage < 1:
            st.caption(f"In {worst.Year:.0f}, available cash covers {worst.Coverage:.0%} of the scheduled payment.")
        threshold, field, axis = 1., "Coverage", "Debt coverage (×)"
    else:
        frame = pd.DataFrame([
            {"Year": ops.calendar_year,
             "Operating cash": float(ops.operating_cash_flow_usd / MILLION),
             "Equity cash": float(finance.equity_cash_flow_usd / MILLION)}
            for ops, finance in zip(result.project.annual, result.equity.annual, strict=True)
        ]).melt(id_vars="Year", var_name="Cash flow", value_name="Cash")
        threshold, field, axis = 0., "Cash", "Cash flow ($M)"
    year = alt.X("Year:Q", scale=alt.Scale(zero=False), axis=alt.Axis(format="d", tickMinStep=1))
    line = cast(alt.Chart, alt.Chart(frame).mark_line(point=True)).encode(
        x=year, y=alt.Y(f"{field}:Q", title=axis),
        tooltip=[alt.Tooltip("Year:Q", format="d"), alt.Tooltip(f"{field}:Q", title=axis, format=".2f")],
    )
    if chart_view != "Debt coverage":
        line = line.encode(
            color=alt.Color(
                "Cash flow:N", legend=alt.Legend(orient="bottom"),
                scale=alt.Scale(domain=["Operating cash", "Equity cash"], range=["#0072B2", "#D97706"]),
            ),
            tooltip=[alt.Tooltip("Year:Q", format="d"), "Cash flow:N", alt.Tooltip("Cash:Q", format=".2f")],
        )
    reference = alt.Chart(pd.DataFrame({"Threshold": [threshold]}))
    rule = cast(alt.Chart, reference.mark_rule(strokeDash=[5, 4])).encode(y="Threshold:Q")
    st.altair_chart((line + rule).properties(height=260), width="stretch", alt=f"{axis} by operating year")
    if chart_view == "Debt coverage":
        st.caption("At 1.00×, available cash exactly covers the payment. The line ends at loan maturity.")
    else:
        st.caption("Equity cash includes cash taxes and loan payments. Negative years require additional funding.")


def draw_payback(scenario: Scenario) -> None:
    project = scenario.result.project
    first = project.annual[0]
    st.markdown("**How year 1 sales become cash**")
    st.caption(f"{first.exports_mwh:,.1f} MWh exported after {first.curtailed_mwh:,.1f} MWh of curtailment.")
    sales = [
        ("Merchant", first.merchant_mwh, first.merchant_capture_price_usd_per_mwh, first.merchant_revenue_usd)
    ]
    if scenario.ppa is not None:
        sales.append(("PPA", first.contracted_mwh, scenario.ppa.real_price_usd_per_mwh, first.ppa_revenue_usd))
    data = [{
        "Sales route": label, "Energy (MWh)": float(energy), "Price ($/MWh)": float(price),
        "Sales ($)": float(revenue),
    } for label, energy, price, revenue in sales]
    table = pd.DataFrame(data)
    st.dataframe(
        table, width="stretch", hide_index=True, alt="Exported energy multiplied by its sales price",
        column_config={
            "Energy (MWh)": st.column_config.NumberColumn(format="localized", step=0.1),
            "Price ($/MWh)": st.column_config.NumberColumn(format="localized", step=0.01),
            "Sales ($)": st.column_config.NumberColumn(format="localized", step=0.01),
        },
    )
    revenue = first.merchant_revenue_usd + first.ppa_revenue_usd
    st.caption(f"{money(revenue)} in sales minus {money(first.fixed_opex_usd)} in operating costs "
               f"leaves {money(first.operating_cash_flow_usd)} in year 1 operating cash.")

    balances = list(accumulate(project.project_cash_flows))
    data_frame = pd.DataFrame({
        "Operating year": range(len(balances)),
        "Cumulative cash ($M)": [float(balance / MILLION) for balance in balances],
    })
    axis = "Cumulative cash ($M)"
    line = cast(alt.Chart, alt.Chart(data_frame).mark_line(point=True)).encode(
        x=alt.X("Operating year:Q", scale=alt.Scale(nice=False), axis=alt.Axis(format="d", tickMinStep=1)),
        y=alt.Y(f"{axis}:Q", title=axis),
        tooltip=["Operating year:Q", alt.Tooltip(f"{axis}:Q", format=".2f")],
    )
    baseline = alt.Chart(pd.DataFrame({"Zero": [0]}))
    rule = cast(alt.Chart, baseline.mark_rule(strokeDash=[5, 4])).encode(y=alt.Y("Zero:Q", title=axis))
    st.altair_chart((line + rule).properties(height=245), width="stretch",
                    alt="Cumulative project cash after subtracting the initial installed cost")
    payback = scenario.result.project_returns.payback_years
    outcome = (
        f"Project pays back in {payback:.1f} years." if payback is not None
        else f"Project does not pay back within {scenario.project.operating_years} years."
    )
    st.caption(f"{outcome} Year 0 subtracts {money(project.upfront_capex_usd)} in installed costs. "
               "The line adds operating cash each year, before debt, tax, and discounting.")
    with st.expander("Annual capture prices and revenue"):
        rows = pd.DataFrame([
            {
                "Calendar year": year.calendar_year,
                "Capture price ($/MWh)": float(year.merchant_capture_price_usd_per_mwh),
                "Merchant energy (MWh)": float(year.merchant_mwh),
                "Merchant sales ($M)": float(year.merchant_revenue_usd / MILLION),
                "Contract sales ($M)": float(year.ppa_revenue_usd / MILLION),
                "Cumulative project cash ($M)": float(balance / MILLION),
            }
            for year, balance in zip(project.annual, balances[1:], strict=True)
        ])
        st.dataframe(
            rows, hide_index=True, alt="Annual capture prices, merchant energy, revenue, and project payback",
            column_config={
                column: st.column_config.NumberColumn(format="%.2f") for column in rows.columns[1:]
            },
        )
    with st.expander("What would make this case pay back?"):
        has_ppa = scenario.ppa is not None
        cost, price = simple_payback_thresholds(project, for_ppa=has_ppa)
        if payback is None:
            st.caption(f"At its closest, the project still has {money(-max(balances[1:]))} to recover.")
        cents = Decimal(".01")
        cost_per_kw = (cost / (scenario.project.capacity_mw_ac * 1000)).quantize(cents, rounding=ROUND_FLOOR)
        with st.container(horizontal=True):
            st.metric("Maximum installed cost", f"${cost_per_kw:,.2f}/kW AC" if cost else "No positive cost")
            st.metric("Minimum fixed PPA price" if has_ppa else "Minimum flat merchant price",
                      f"${price.quantize(cents, rounding=ROUND_CEILING):,.2f}/MWh"
                      if price is not None else "No eligible energy")
        price_basis = ("The PPA price uses the selected contract share and term." if has_ppa else
                       "The merchant threshold assumes the same real price every year.")
        st.caption("Each threshold changes one input at a time for simple payback within the operating life. "
                   + price_basis)


def show_results(draft: ValuationSession) -> None:
    cases = draft.cases
    project = cases[0].project
    st.header("Valuation results")
    with st.container(horizontal=True):
        if st.button("Edit assumptions", key="valuation_edit"):
            draft.step = 2
            st.rerun()
        if st.button("Change comparison", key="valuation_change"):
            draft.step = 1
            st.rerun()
    context = cases[0].market if draft.goal == COMPARE else draft.offtake
    st.caption(f"{project.capacity_mw_ac.normalize():f} MW AC · {project.first_operating_year}–"
               f"{project.first_operating_year + project.operating_years - 1} · {context} · Real 2025 dollars")
    anchor = cases[0].price_source
    if anchor is not None:
        st.caption(f"Year 1 source · SP15 solar capture · {anchor.period}")
    summary = summary_rows(cases)
    if draft.goal == COMPARE:
        columns = ["Contract", "Year 1 sales ($M)", "Project NPV ($M)", "Equity NPV ($M)", "Min. debt coverage (×)"]
        st.dataframe(summary[columns], hide_index=True, width="stretch", alt="Contract valuation comparison",
                     column_config={column: st.column_config.NumberColumn(format="%.2f") for column in columns[1:]})
        improvement = cases[1].result.project.npv_usd - cases[0].result.project.npv_usd
        st.caption(f"Partial PPA project NPV is {money(abs(improvement))} "
                   f"{'higher' if improvement > 0 else 'lower'} than merchant."
                   if improvement else "Partial PPA and merchant have the same project NPV.")
        names = [scenario.offtake for scenario in cases]
    else:
        st.markdown("**Project NPV ($M)**")
        matrix = summary.pivot(index="Installed cost case", columns="Price path", values="Project NPV ($M)")
        matrix = matrix.reindex(index=list(COST_LEVELS), columns=list(MARKET_PRICES))
        cost_labels = summary.set_index("Installed cost case")["Cost ($/kW AC)"]
        matrix.index = pd.Index([f"{name} · {cost_labels.loc[name].iloc[0]:,.0f} $/kW" for name in matrix.index])
        st.dataframe(matrix, width="stretch", alt="Project NPV by installed cost and merchant price path",
                     column_config={name: st.column_config.NumberColumn(format="%.2f") for name in MARKET_PRICES})
        npv = {(scenario.market, scenario.cost_level): scenario.result.project.npv_usd for scenario in cases}
        baseline = npv["Base", "Entered cost"]
        cost_loss = baseline - npv["Base", "Higher cost"]
        price_loss = baseline - npv["Downside", "Entered cost"]
        st.caption(f"From the base case, higher cost reduces project NPV by {money(cost_loss)}. "
                   f"The downside price path reduces it by {money(price_loss)} at the entered cost.")
        names = [f"{scenario.market} prices · {scenario.cost_level.lower()}" for scenario in cases]

    st.subheader("Inspect a case")
    if draft.goal == COMPARE:
        selected = st.segmented_control("Contract", names, default=names[1], required=True,
                                        key=f"valuation_detail_{draft.run_number}") or names[1]
    else:
        selected = st.selectbox("Price and cost combination", names, index=4,
                                key=f"valuation_detail_{draft.run_number}")
    scenario = cases[names.index(selected)]
    chart_detail(scenario, draft.run_number)
    with st.expander("Return metrics and downloads"):
        decade_sales = summary.loc[names.index(selected), "Years 1–10 sales ($M)"]
        st.caption(f"Years 1–10 energy sales total ${decade_sales:,.2f}M before costs.")
        result = scenario.result
        rows = []
        for label, returns in (("Project", result.project_returns), ("Equity", result.equity.returns)):
            rows.append({
                "Perspective": label, "NPV": money(returns.npv_usd),
                "IRR": f"{returns.irr:.1%}" if returns.irr is not None else "Unavailable",
                "Payback": f"{returns.payback_years:.1f} years" if returns.payback_years is not None else "No payback",
            })
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", alt="Selected case returns")
        st.caption("Project returns use pre-tax cash before debt. Equity returns include modeled tax and loan payments.")
        download_tables(cases, summary)

def render() -> None:
    draft = valuation_draft()
    anchor = st.session_state.pop("valuation_price_handoff", None)
    if anchor is not None:
        draft.goal, draft.market, draft.step = COMPARE, "Custom", 2
        draft.observed_price = anchor
        draft.next_year_anchor = None
        draft.inputs["first_price"] = float(anchor.usd_per_mwh)
        st.session_state.pop("valuation_first_price", None)
    if draft.step == 1:
        if draft.goal == SCREEN:
            define_investment(draft)
        else:
            st.header("Project valuation")
            st.caption("Screen a California solar investment, from the price and contract assumptions to a decision.")
            if st.button("Start investment case", type="primary", key="investment_start"):
                draft.goal = SCREEN
                st.rerun()
            with st.expander("Quick contract and price comparisons"):
                choose_comparison(draft)
    elif draft.step == 2:
        assumption_form(draft)
    elif draft.goal == SCREEN and draft.screening is not None:
        with st.container(horizontal=True):
            if st.button("Edit assumptions", key="investment_edit"):
                draft.step = 2
                st.rerun()
            if st.button("Change case setup", key="investment_change"):
                draft.step = 1
                st.rerun()
        ui_module("src.investment_dashboard").render_screen_results(draft.screening)
    else:
        show_results(draft)
