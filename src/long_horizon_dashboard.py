"""Streamlit views for the next-calendar-year experiment and project scenarios."""

from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import cast
from zoneinfo import ZoneInfo

import altair as alt
import pandas as pd
import streamlit as st

from src.dashboard_data import source_paths
from src.dashboard_runtime import ui_module
from src.finance.cases import EXAMPLE_PROJECT, MARKET_PRICES, capture_price_path
from src.finance.grid_prices import SOURCE_URL, GridPriceScenario, load_grid_prices
from src.long_run_forecast import (
    LAST_PRICE, ML_MODELS, ML_SOURCE, XGBOOST_SOURCE, LongRunForecast, load_monthly_profiles, long_run_forecast,
    long_run_scorecard, monthly_price_projection,
)
from src.next_year_forecast import MODELS, RIDGE, XGBOOST, monthly_backtest_mae, monthly_history, next_year_forecast


CAMBIUM = "Cambium grid scenarios"
ILLUSTRATIVE = "Illustrative prices"
LONG_RUN_ML = "Long-run ML"


@st.cache_data(show_spinner=False, max_entries=3)
def cached_months(root: Path, stamp: tuple) -> pd.DataFrame:
    return monthly_history(root)


def render_next_year(root: Path) -> None:
    today = datetime.now(ZoneInfo("America/Los_Angeles")).date()
    year = today.year + 1
    st.subheader(f"{year} solar capture-price forecast")
    st.caption("Compare Ridge, XGBoost and a seasonal baseline across twelve months.")
    if st.button("Run next-year forecast", type="primary", key="next_year_run"):
        st.session_state.pop("next_year_result", None)
        try:
            stamps = tuple(
                (path, path.stat().st_mtime_ns, (path.parent / "hourly.parquet").stat().st_mtime_ns)
                for path in source_paths(root)
            )
            m2 = root / "data/processed/m2_2025/analysis_manifest.json"
            history = cached_months(root, (*stamps, (m2, m2.stat().st_mtime_ns)))
            result = next_year_forecast(history, today)
        except (OSError, ValueError, ImportError, KeyError) as exc:
            st.warning(f"Next-year forecast could not run. {exc}")
        else:
            st.session_state.next_year_result = (today, result)
    saved = st.session_state.get("next_year_result")
    if saved is None or saved[0].year != today.year or saved[0].month != today.month:
        return
    issued, result = saved
    if XGBOOST not in result.annual_price:
        return
    st.caption(f"Run {issued:%b %d, %Y} · {result.history.capture_price.count()} eligible training months "
               f"through {result.history.capture_price.last_valid_index()}")
    errors = monthly_backtest_mae(result.backtest)
    ranked_models = errors.index.tolist()
    folds = result.backtest.issue_month.nunique()
    default_model = ranked_models[0] if folds else RIDGE
    summary = pd.DataFrame({
        "Method": ranked_models,
        "Annual capture ($/MWh)": [result.annual_price[name] for name in ranked_models],
        "Backtest MAE ($/MWh)": errors.to_numpy(),
    })
    st.dataframe(summary, hide_index=True, alt="Next-year solar capture prices and monthly backtest errors",
                 column_config={
                     column: st.column_config.NumberColumn(format="%.2f") for column in summary.columns[1:]
                 })
    if folds:
        st.caption(f"{default_model} had the lowest monthly backtest MAE across "
                   f"{result.backtest.index.nunique()} distinct months and {folds} forecast windows.")
    else:
        st.caption("Ridge is preselected because this issue timing has too few elapsed windows for a backtest.")

    months = result.prices.index.strftime("%b").tolist()
    plot = result.prices[list(MODELS)].set_axis(months).rename_axis("Month").reset_index()
    plot = plot.melt(id_vars="Month", var_name="Method", value_name="Capture price ($/MWh)")
    chart = cast(alt.Chart, alt.Chart(plot).mark_line(point=True)).encode(
        x=alt.X("Month:O", sort=months, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Capture price ($/MWh):Q", axis=alt.Axis(tickCount=6)),
        color=alt.Color("Method:N", legend=alt.Legend(orient="bottom"),
                        scale=alt.Scale(domain=list(MODELS), range=["#0072B2", "#9C427C", "#D97706"])),
        tooltip=["Month:O", "Method:N",
                 alt.Tooltip("Capture price ($/MWh):Q", format=".2f")],
    )
    st.altair_chart(chart, width="stretch", height=275, alt=f"Monthly Ridge, XGBoost and seasonal solar capture forecasts for {year}")

    method = st.segmented_control("Year 1 valuation input", ranked_models, default=default_model, required=True,
                                  key="next_year_valuation_model") or default_model
    valuation = ui_module("src.valuation_dashboard")
    st.button("Use annual price in valuation", type="primary", key="next_year_open_valuation",
              on_click=valuation.open_next_year_in_valuation,
              args=(year, method, round(result.annual_price[method], 2)),
              help="Use the forecast year as the first operating year. Later price assumptions remain editable.")
    with st.expander("Monthly prices and backtest"):
        lead = f"{result.lead_months} month" + ("s" if result.lead_months != 1 else "")
        st.caption("Annual prices weight months by the historical seasonal solar export profile. "
                   "Months require at least 99% matched hourly coverage. "
                   f"Backtest fits use only months before each issue and start {lead} after it, matching this run.")
        if folds:
            st.caption(f"{len(result.backtest)} scored forecasts per model. Each issue date is scored separately.")
        months = result.prices.rename_axis("Month").reset_index()
        months["Month"] = months["Month"].astype(str)
        st.dataframe(months, hide_index=True, alt="Monthly capture prices and annual export weights",
                     column_config={"Solar export weight": st.column_config.NumberColumn(format="percent")})
        with st.container(horizontal=True):
            st.download_button("Monthly forecast CSV", months.to_csv(index=False), "next_year_solar.csv", "text/csv",
                               on_click="ignore")
            if folds:
                st.download_button("Backtest CSV", result.backtest.to_csv(index_label="target_month"),
                                   "next_year_backtest.csv", "text/csv", on_click="ignore")


def render_project_years(root: Path) -> None:
    st.caption("Compare project-life prices under explicit grid and market assumptions.")
    source = st.segmented_control(
        "Price source", (CAMBIUM, LONG_RUN_ML, ILLUSTRATIVE), default=CAMBIUM, required=True,
        key="project_price_source", persist_state="session",
    )
    if source == ILLUSTRATIVE:
        render_price_projection()
        return
    if source == LONG_RUN_ML:
        render_long_run_ml(root)
        return
    try:
        grid = load_grid_prices(root)
    except (OSError, ValueError, KeyError, ArithmeticError) as exc:
        st.warning(f"Cambium price paths could not be loaded. {exc}")
        return
    render_price_projection(grid)
    with st.expander("Grid scenario source"):
        st.caption("Modeled regional marginal energy costs include end-use losses and have a zero floor. "
                   "The projection is a solar-weighted proxy for market value.")
        st.markdown(f"[Cambium 2024 Scenario Viewer]({SOURCE_URL})")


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
    valuation = ui_module("src.valuation_dashboard")
    st.button(
        "Use price path in valuation", type="primary", key="projection_open_valuation",
        on_click=valuation.open_grid_in_valuation if scenario is not None else valuation.open_projection_in_valuation,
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


def render_long_run_ml(root: Path) -> None:
    st.caption("Compare Ridge and XGBoost using historical CAISO solar values and projected solar shares.")
    if st.button("Run long-run ML", type="primary", key="long_run_ml_run"):
        st.session_state.pop("long_run_ml_result", None)
        try:
            st.session_state.long_run_ml_result = long_run_forecast(root)
        except (OSError, ValueError, KeyError, ArithmeticError, ImportError) as exc:
            st.warning(f"Long-run ML could not run. {exc}")
    result: LongRunForecast | None = st.session_state.get("long_run_ml_result")
    if result is None or not hasattr(result, "xgboost_paths"):
        return
    first, last = result.history.index[[0, -1]]
    low, high = result.history.solar_share.min(), result.history.solar_share.max()
    st.caption(f"Trained on {len(result.history)} CAISO years ({first}–{last}). "
               f"Solar shares outside the historical range of {low:.1%}–{high:.1%} require extrapolation.")
    try:
        grid = load_grid_prices(root)
    except (OSError, ValueError, KeyError, ArithmeticError) as exc:
        st.warning(f"Cambium benchmark could not be loaded. {exc}")
        return
    try:
        monthly = load_monthly_profiles(root)
    except (OSError, ValueError, KeyError, ArithmeticError) as exc:
        st.warning(f"Monthly prices are unavailable. {exc}")
        monthly = None
    lead_errors, preferred = long_run_scorecard(result.backtest)
    default_model = preferred or ML_SOURCE
    if preferred is not None:
        st.caption(f"{preferred} had the lowest MAE at every tested lead "
                   f"({', '.join(map(str, lead_errors.index))} years). "
                   "Longer leads depend on the selected grid scenario.")
    model = st.segmented_control("Model for valuation", ML_MODELS, default=default_model, required=True,
                                 key="long_run_valuation_model", persist_state="session") or default_model
    selected, other = (result.paths, result.xgboost_paths) if model == ML_SOURCE else (result.xgboost_paths, result.paths)
    render_price_projection(
        selected, comparison=grid, other_model=other, monthly_profiles=monthly,
    )

    with st.expander("Backtest and model assumptions"):
        summary = lead_errors.rename(columns={
            ML_SOURCE: "Ridge MAE ($/MWh)", XGBOOST_SOURCE: "XGBoost MAE ($/MWh)",
            LAST_PRICE: "Baseline MAE ($/MWh)",
        })
        st.dataframe(summary.reset_index(), hide_index=True, alt="Long-run rolling backtest for Ridge, XGBoost and a baseline",
                     column_config={column: st.column_config.NumberColumn(format="%.2f")
                                    for column in summary.columns[:-1]})
        st.caption("Each historical fit uses earlier years only. Future solar share is estimated from earlier growth "
                   "for the backtest. XGBoost's shallow trees give a flat response beyond their last split.")
        scenario = st.session_state.get("projection_grid", next(iter(result.paths)))
        shares = result.solar_share[scenario].rename("Utility solar share").rename_axis("Year").reset_index()
        shares["Outside training range"] = ~shares["Utility solar share"].between(low, high)
        st.dataframe(shares, hide_index=True, alt="Scenario solar shares and extrapolation flags",
                     column_config={"Utility solar share": st.column_config.NumberColumn(format="percent")})
        st.download_button("Backtest CSV", result.backtest.to_csv(index=False), "long_run_solar_ml_backtest.csv",
                           "text/csv", on_click="ignore")
