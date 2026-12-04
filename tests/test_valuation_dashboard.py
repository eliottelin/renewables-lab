"""Exercise the valuation journey without requiring a market cache."""

from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest


ROOT = Path(__file__).resolve().parents[1]


def screen(view: str = "Project valuation") -> AppTest:
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=45)
    app.session_state["dashboard_view"] = view
    app.run()
    assert not app.exception
    return app


def test_investment_case_progression_with_storage_risks_and_downloads():
    app = screen()
    app.button(key="investment_start").click().run()
    app.text_input(key="investment_name").set_value("Pilot investment review")
    app.checkbox(key="investment_storage").set_value(True)
    app.button(key="investment_continue").click().run()
    assert not app.exception
    assert app.number_input(key="valuation_first_year").value == 2030
    app.number_input(key="valuation_interconnection").set_value(7.5)
    app.button(key="valuation_run").click().run()
    assert not app.exception
    assert any("Pilot investment review" in item.value for item in app.subheader)
    assert any("Modeled screen · Defer" in item.value for item in app.markdown)
    assert app.dataframe[0].value["Period"].tolist() == ["Year 1", "Years 1–10", "Project life"]
    app.session_state["investment_result_view"] = "Risks"
    app.run()
    assert not app.exception
    assert app.dataframe[1].value.shape == (3, 3)
    app.session_state["investment_result_view"] = "Storage"
    app.run()
    assert not app.exception
    assert app.dataframe[0].value["Charged (MWh)"].iloc[0] == pytest.approx(17206.83)
    app.session_state["investment_result_view"] = "Decision and exports"
    app.run()
    assert len(app.get("download_button")) == 4
    app.button(key="investment_edit").click().run()
    assert app.number_input(key="valuation_interconnection").value == 7.5


def test_compares_contracts_and_edits_inputs_without_showing_stale_results():
    app = screen()
    assert not app.number_input and not app.dataframe and not app.sidebar.selectbox
    app.button(key="valuation_choose").click().run()
    assert app.number_input(key="valuation_capex").value == 1920
    assert not app.dataframe
    app.button(key="valuation_run").click().run()
    assert not app.exception
    summary = app.dataframe[0].value
    assert summary["Contract"].tolist() == ["Merchant", "Partial PPA", "Full PPA"]
    assert summary["Year 1 sales ($M)"].tolist() == pytest.approx([4.588488, 7.8004296, 9.176976])
    assert summary["Project NPV ($M)"].iloc[1] == pytest.approx(-147.427745, abs=1e-6)
    assert len(app.get("download_button")) == 3

    app.button(key="valuation_edit").click().run()
    assert not app.dataframe
    app.number_input(key="valuation_capex").set_value(1500.0)
    app.button(key="valuation_run").click().run()
    assert not app.exception
    assert app.dataframe[0].value["Project NPV ($M)"].iloc[1] == pytest.approx(
        summary["Project NPV ($M)"].iloc[1] + 42,
    )
    app.button(key="valuation_edit").click().run()
    assert app.number_input(key="valuation_capex").value == 1500
    app.button(key="valuation_back").click().run()
    app.button(key="valuation_choose").click().run()
    assert app.number_input(key="valuation_capex").value == 1500


def test_stress_grid_uses_all_three_price_and_cost_levels():
    app = screen()
    app.session_state["valuation_goal"] = "Stress-test a contract"
    app.run()
    app.session_state["valuation_offtake"] = "Merchant"
    app.button(key="valuation_choose").click().run()
    assert "valuation_ppa_price" not in [widget.key for widget in app.number_input]
    app.slider(key="valuation_cost_swing").set_value(25)
    app.button(key="valuation_run").click().run()
    assert not app.exception
    matrix = app.dataframe[0].value
    assert matrix.columns.tolist() == ["Downside", "Base", "Upside"]
    assert matrix.index.tolist() == ["Lower cost · 1,440 $/kW", "Entered cost · 1,920 $/kW", "Higher cost · 2,400 $/kW"]
    assert matrix.iloc[0]["Base"] - matrix.iloc[2]["Base"] == pytest.approx(96)
    assert app.selectbox(key="valuation_detail_1").value == "Base prices · entered cost"


def test_signed_price_loan_validation_and_unlevered_metrics():
    app = screen()
    app.session_state["valuation_market"] = "Custom"
    app.button(key="valuation_choose").click().run()
    app.number_input(key="valuation_first_price").set_value(-5.0)
    app.number_input(key="valuation_debt_term").set_value(30)
    app.button(key="valuation_run").click().run()
    assert any("loan term exceeds" in error.value for error in app.error)
    assert not app.dataframe

    app.number_input(key="valuation_debt_share").set_value(0.0)
    app.button(key="valuation_run").click().run()
    assert not app.exception
    summary = app.dataframe[0].value
    assert summary["Year 1 sales ($M)"].iloc[0] == pytest.approx(-1.147122)
    assert summary["Min. debt coverage (×)"].isna().all()
    app.session_state["valuation_chart_1"] = "Debt coverage"
    app.run()
    assert any("only when scheduled loan payments are due" in item.value for item in app.caption)


def test_payback_crosses_zero_when_cash_recovers_installed_cost():
    app = screen()
    app.button(key="valuation_choose").click().run()
    app.number_input(key="valuation_capex").set_value(100.0)
    app.button(key="valuation_run").click().run()
    app.session_state["valuation_chart_1"] = "Payback"
    app.run()
    assert not app.exception
    assert any("Project pays back in 1.9 years" in item.value for item in app.caption)
    sales = app.dataframe[1].value
    assert sales["Energy (MWh)"].sum() == pytest.approx(229_424.4)
    assert sales["Sales ($)"].sum() == pytest.approx(7_800_429.6)


@pytest.mark.parametrize("market", ["Base", "Custom"])
def test_predict_project_years_passes_the_same_price_path_to_payback(market):
    app = screen("Try a model")
    app.session_state["forecast_path"] = "Predict"
    app.run()
    assert app.session_state["forecast_horizon"] == "Tomorrow"
    app.session_state["forecast_horizon"] = "Forecast project years"
    app.run()
    app.session_state["project_price_source"] = "Illustrative prices"
    app.run()
    assert not any(widget.key == "guided_tomorrow_next_models" for widget in app.button)
    app.session_state["projection_market"] = market
    app.run()
    app.number_input(key="projection_first_year").set_value(2035)
    app.number_input(key="projection_operating_years").set_value(20)
    if market == "Custom":
        app.number_input(key="projection_year_one").set_value(-5.0)
        app.number_input(key="projection_year_ten").set_value(42.0)
    app.run()
    assert not app.exception
    projection = app.dataframe[0].value
    assert projection["Calendar year"].tolist() == list(range(2035, 2055))
    assert projection["Capture price ($/MWh)"].iloc[0] == (20.0 if market == "Base" else -5.0)
    assert projection["Capture price ($/MWh)"].iloc[9] == (18.0 if market == "Base" else 42.0)
    assert projection["Capture price ($/MWh)"].iloc[-1] == projection["Capture price ($/MWh)"].iloc[9]

    app.button(key="projection_open_valuation").click().run()
    assert app.session_state["dashboard_view"] == "Project valuation"
    assert app.number_input(key="valuation_first_year").value == 2035
    assert app.number_input(key="valuation_life").value == 20
    app.button(key="valuation_run").click().run()
    app.session_state["valuation_chart_1"] = "Payback"
    app.session_state["valuation_detail_1"] = "Merchant"
    app.run()
    assert not app.exception
    actual = app.dataframe[2].value
    assert actual[projection.columns].equals(projection)
    assert actual["Merchant sales ($M)"].tolist() == pytest.approx(
        (actual["Capture price ($/MWh)"] * actual["Merchant energy (MWh)"] / 1_000_000).tolist()
    )


def test_cambium_grid_scenario_drives_payback():
    app = screen("Try a model")
    app.session_state["forecast_path"] = "Predict"
    app.session_state["forecast_horizon"] = "Forecast project years"
    app.run()
    assert not app.exception
    app.selectbox(key="projection_grid").select("High demand growth").run()
    projected = app.dataframe[0].value
    assert projected["Capture price ($/MWh)"].iloc[0] == pytest.approx(23.43, abs=.01)
    assert projected["Capture price ($/MWh)"].iloc[-1] == projected["Capture price ($/MWh)"].iloc[-5]
    app.button(key="projection_open_valuation").click().run()
    assert any("Cambium · High demand growth" in item.value for item in app.caption)
    app.button(key="valuation_run").click().run()
    app.session_state["valuation_chart_1"] = "Payback"
    app.run()
    assert not app.exception
    assert app.dataframe[2].value[projected.columns].equals(projected)
    app.button(key="valuation_edit").click().run()
    app.button(key="investment_from_comparison").click().run()
    assert app.selectbox(key="investment_market").value == "Cambium"
    app.button(key="investment_continue").click().run()
    app.button(key="valuation_run").click().run()
    assert not app.exception
    screen_result = app.session_state["valuation_session"].screening
    assert screen_result.case.price_source == "Cambium · High demand growth"
    assert screen_result.delayed_merchant_prices[0] == screen_result.case.merchant_prices[2]
    assert list(map(float, screen_result.case.merchant_prices)) == pytest.approx(projected["Capture price ($/MWh)"])


def test_long_run_ml_option_runs_model_and_passes_the_fitted_path_to_payback():
    app = screen("Try a model")
    app.session_state["forecast_path"] = "Predict"
    app.session_state["forecast_horizon"] = "Forecast project years"
    app.session_state["project_price_source"] = "Long-run ML"
    app.run()
    assert not app.exception and not app.dataframe
    app.button(key="long_run_ml_run").click().run()
    assert not app.exception and not app.warning
    projected = app.dataframe[0].value
    assert any("Ridge ML had the lowest MAE" in item.value for item in app.caption)
    assert projected["Capture price ($/MWh)"].iloc[0] == pytest.approx(22.95, abs=.01)
    assert projected["Cambium benchmark ($/MWh)"].iloc[0] == pytest.approx(23.91, abs=.01)
    assert "XGBoost ($/MWh)" in projected
    assert app.dataframe[1].value["Scored years"].tolist() == [7, 5, 3]
    assert app.dataframe[2].value["Outside training range"].any()
    app.session_state["long_run_valuation_model"] = "XGBoost"
    app.session_state["long_run_price_interval"] = "Monthly"
    app.run()
    assert not app.exception and not app.warning
    monthly = app.dataframe[0].value
    assert len(monthly) == 25 * 12
    months = monthly.loc[monthly["Month"].str.startswith("2030")]
    assert (months["Capture price ($/MWh)"] * months["Solar generation weight"]).sum() == pytest.approx(
        projected["XGBoost ($/MWh)"].iloc[0]
    )
    app.selectbox(key="long_run_chart_year").select("All project years").run()
    assert any(button.label == "Monthly prices CSV" for button in app.get("download_button"))
    app.button(key="projection_open_valuation").click().run()
    assert any("XGBoost · Mid-case" in item.value for item in app.caption)
    app.button(key="valuation_run").click().run()
    app.session_state["valuation_chart_1"] = "Payback"
    app.run()
    assert not app.exception
    expected = projected[["Calendar year", "XGBoost ($/MWh)"]].rename(
        columns={"XGBoost ($/MWh)": "Capture price ($/MWh)"}
    )
    assert app.dataframe[2].value[expected.columns].equals(expected)
    assert next(metric.value for metric in app.metric if metric.label == "Minimum fixed PPA price").endswith("/MWh")
