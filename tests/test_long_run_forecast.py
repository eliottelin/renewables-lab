from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.long_run_forecast import (
    LAST_PRICE, ML_MODELS, ML_SOURCE, XGBOOST_SOURCE, historical_backtest, load_monthly_profiles,
    long_run_forecast, monthly_price_projection, price_predictions,
)


ROOT = Path(__file__).resolve().parents[1]


def test_cambium_driver_paths_use_fitted_values_and_hold_at_source_end():
    forecast = long_run_forecast(ROOT)
    assert len(forecast.history) == 14
    assert forecast.backtest.groupby("Lead (years)").size().tolist() == [7, 5, 3]
    for method, paths in zip(ML_MODELS, (forecast.paths, forecast.xgboost_paths), strict=True):
        for name, scenario in paths.items():
            prices = [float(value) for value in scenario.annual_prices(2030, 25)]
            fitted = price_predictions(forecast.history, forecast.solar_share.loc[2030:2050, name].to_numpy(), method)
            assert prices[:21] == pytest.approx(fitted)
            assert prices[21:] == [prices[20]] * 4
            assert scenario.source == method


def test_rolling_fits_use_only_prior_solar_share_and_prices():
    index = pd.Index(range(2012, 2026))
    annual = pd.DataFrame({"solar_share": np.linspace(.01, .25, len(index)),
                           "capture_price": np.linspace(50, 15, len(index))}, index=index)
    original = historical_backtest(annual)
    changed = historical_backtest(annual.assign(
        solar_share=annual.solar_share.where(index < 2022, .99),
        capture_price=annual.capture_price.where(index < 2022, -75),
    ))
    columns = ["Origin year", "Target year", "Lead (years)", "Predicted solar share", *ML_MODELS, LAST_PRICE]
    assert original.loc[original["Origin year"].lt(2022), columns].equals(
        changed.loc[changed["Origin year"].lt(2022), columns]
    )


def test_months_preserve_annual_prices_and_repeat_the_terminal_seasonality():
    profiles = load_monthly_profiles(ROOT)
    annual = pd.DataFrame({ML_SOURCE: [23., 21., 21.], XGBOOST_SOURCE: [-5., -4., -4.]}, index=[2032, 2050, 2051])
    monthly = monthly_price_projection(profiles, "Mid-case", annual)
    weights = monthly["Solar generation weight"]
    assert len(monthly) == 36
    assert weights.groupby(monthly.index.year).sum().tolist() == pytest.approx([1., 1., 1.])
    for method in ML_MODELS:
        assert (monthly[method] * weights).groupby(monthly.index.year).sum().tolist() == pytest.approx(annual[method])
        assert monthly.loc["2050", method].tolist() == monthly.loc["2051", method].tolist()
        assert monthly.loc["2032", method].nunique() == 12
    assert monthly[XGBOOST_SOURCE].lt(0).any()
