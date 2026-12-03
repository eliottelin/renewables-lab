"""Streamlit views for the next-calendar-year experiment and project scenarios."""

from datetime import datetime
from pathlib import Path
from typing import cast
from zoneinfo import ZoneInfo

import altair as alt
import pandas as pd
import streamlit as st

from src.dashboard_data import source_paths
from src.dashboard_runtime import ui_module
from src.finance.grid_prices import SOURCE_URL, load_grid_prices
from src.long_run_forecast import (
    LAST_PRICE, ML_MODELS, ML_SOURCE, XGBOOST_SOURCE, LongRunForecast, load_monthly_profiles, long_run_forecast,
)
from src.next_year_forecast import MODELS, RIDGE, monthly_history, next_year_forecast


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
    st.caption("Twelve monthly SP15 estimates from Ridge ML and a seasonal baseline.")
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
    st.caption(f"Run {issued:%b %d, %Y} · {result.history.capture_price.count()} eligible training months "
               f"through {result.history.capture_price.last_valid_index()}")
    errors = result.backtest[list(MODELS)].sub(result.backtest.observed, axis=0).abs().mean()
    summary = pd.DataFrame({
        "Method": MODELS,
        "Annual capture ($/MWh)": [result.annual_price[name] for name in MODELS],
        "Backtest MAE ($/MWh)": errors.reindex(MODELS).to_numpy() if len(result.backtest) else [None, None],
    })
    st.dataframe(summary, hide_index=True, alt="Next-year solar capture prices and monthly backtest errors",
                 column_config={
                     column: st.column_config.NumberColumn(format="%.2f") for column in summary.columns[1:]
                 })
    folds = result.backtest.issue_month.nunique()
    if folds:
        st.caption(f"Backtest · {len(result.backtest)} monthly predictions across {folds} overlapping forecast windows.")
    else:
        st.caption("The archive does not contain enough elapsed windows for a backtest at this issue timing.")

    months = result.prices.index.strftime("%b").tolist()
    plot = result.prices[list(MODELS)].set_axis(months).rename_axis("Month").reset_index()
    plot = plot.melt(id_vars="Month", var_name="Method", value_name="Capture price ($/MWh)")
    chart = cast(alt.Chart, alt.Chart(plot).mark_line(point=True)).encode(
        x=alt.X("Month:O", sort=months, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Capture price ($/MWh):Q", axis=alt.Axis(tickCount=6)),
        color=alt.Color("Method:N", legend=alt.Legend(orient="bottom"),
                        scale=alt.Scale(domain=list(MODELS), range=["#0072B2", "#D97706"])),
        tooltip=["Month:O", "Method:N",
                 alt.Tooltip("Capture price ($/MWh):Q", format=".2f")],
    )
    st.altair_chart(chart, width="stretch", height=275, alt=f"Two monthly solar capture forecasts for {year}")

    method = st.segmented_control("Year 1 valuation input", MODELS, default=RIDGE, required=True,
                                  key="next_year_valuation_model") or RIDGE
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
    source = st.segmented_control(
        "Price source", (CAMBIUM, LONG_RUN_ML, ILLUSTRATIVE), default=CAMBIUM, required=True,
        key="project_price_source", persist_state="session",
    )
    valuation = ui_module("src.valuation_dashboard")
    if source == ILLUSTRATIVE:
        valuation.render_price_projection()
        return
    if source == LONG_RUN_ML:
        render_long_run_ml(root)
        return
    try:
        grid = load_grid_prices(root)
    except (OSError, ValueError, KeyError, ArithmeticError) as exc:
        st.warning(f"Cambium price paths could not be loaded. {exc}")
        return
    valuation.render_price_projection(grid)
    with st.expander("Grid scenario source"):
        st.caption("Modeled regional marginal energy costs include end-use losses and have a zero floor. "
                   "The projection is a solar-weighted proxy for market value.")
        st.markdown(f"[Cambium 2024 Scenario Viewer]({SOURCE_URL})")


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
    model = st.segmented_control("Model for valuation", ML_MODELS, default=ML_SOURCE, required=True,
                                 key="long_run_valuation_model", persist_state="session") or ML_SOURCE
    selected, other = (result.paths, result.xgboost_paths) if model == ML_SOURCE else (result.xgboost_paths, result.paths)
    ui_module("src.valuation_dashboard").render_price_projection(
        selected, comparison=grid, other_model=other, monthly_profiles=monthly,
    )

    with st.expander("Backtest and model assumptions"):
        backtest = result.backtest
        errors = backtest[[*ML_MODELS, LAST_PRICE]].sub(backtest["Observed proxy"], axis=0).abs()
        by_lead = errors.groupby(backtest["Lead (years)"])
        summary = by_lead.mean().rename(columns={
            ML_SOURCE: "Ridge MAE ($/MWh)", XGBOOST_SOURCE: "XGBoost MAE ($/MWh)",
            LAST_PRICE: "Baseline MAE ($/MWh)",
        })
        summary["Scored years"] = by_lead.size()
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
        st.download_button("Backtest CSV", backtest.to_csv(index=False), "long_run_solar_ml_backtest.csv",
                           "text/csv", on_click="ignore")
