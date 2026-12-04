"""Verify historical F5 dispatch and hourly settlement."""

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest

from src.battery import Battery, FORECAST, simulate
from src.caiso_pipeline import expected_index


ROOT = Path(__file__).resolve().parents[1]


def test_saved_hourly_forecasts_are_ranked_and_run_without_the_market_cache(tmp_path):
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "f5").symlink_to(ROOT / "reports" / "f5", target_is_directory=True)
    app = AppTest.from_string(
        f"from src.battery_dashboard import render\nrender({str(tmp_path)!r})", default_timeout=30,
    ).run()
    assert not app.exception
    picker = app.selectbox(key="bess_forecast_model")
    assert picker.options[:4] == [
        "Hourly Transformer (F5 replay)", "Temporal CNN (F5 replay)",
        "Bidirectional GRU (F5 replay)", "Hourly weather XGBoost (F5 replay)",
    ]
    assert picker.value == "hourly_transformer"
    app.date_input(key="bess_f5_start").set_value(date(2026, 11, 1))
    app.number_input(key="bess_days").set_value(1)
    next(button for button in app.button if button.label == "Run battery scenario").click().run()
    assert not app.exception and not app.warning
    assert app.selectbox(key="bess_strategy").value == "Hourly Transformer (F5 replay)"
    plan = app.session_state["battery_result"][0]
    assert plan.groupby("strategy").size().tolist() == [25, 25, 25]


def test_hourly_replay_plans_with_forecasts_and_settles_at_matched_actual_prices():
    index = expected_index("2026-11-01", "2026-11-03", "h")
    actual = pd.Series(np.linspace(30, 10, len(index)), index=index)
    forecast = pd.Series(np.linspace(10, 90, len(index)), index=index).drop(index[-1]).sample(frac=1, random_state=7)
    battery = Battery(2, 4, .85, 1.0, 5.0)
    plan, skipped = simulate(actual, date(2026, 11, 1), 2, battery, forecast_prices=forecast)
    assert skipped == ["2026-11-02"]
    predicted = plan.loc[plan.strategy.eq(FORECAST)].set_index("interval_start_utc")
    assert list(predicted.index) == list(index[:25])
    assert predicted["predicted_price_usd_mwh"].tolist() == pytest.approx(list(forecast.reindex(index[:25])))
    assert predicted["price_usd_mwh"].tolist() == pytest.approx(list(actual.iloc[:25]))
    assert predicted["energy_margin_usd"].sum() < 0
    rerun, _ = simulate(actual * 2, date(2026, 11, 1), 2, battery, forecast_prices=forecast)
    dispatch = ["charge_mwh", "discharge_mwh"]
    pd.testing.assert_frame_equal(
        predicted[dispatch], rerun.loc[rerun.strategy.eq(FORECAST)].set_index("interval_start_utc")[dispatch],
    )
