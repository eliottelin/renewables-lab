from datetime import date
import json

import numpy as np
import pandas as pd
import pytest

from scripts.build_project_scenarios import parse_hourly
from src.next_year_forecast import MODELS, monthly_capture, next_year_forecast, predict_at


def test_monthly_capture_is_weighted_and_coverage_applies_to_pacific_hours():
    index = pd.date_range("2025-03-01", "2025-04-01", inclusive="left", freq="h", tz="America/Los_Angeles")
    prices = np.full(len(index), 10.0)
    generation = np.ones(len(index))
    generation[0] = 50
    prices[0] = -30
    hourly = pd.DataFrame({"SP15": prices, "solar_mwh_export": generation}, index=index)
    actual = monthly_capture(hourly.iloc[:-1]).iloc[0]
    assert actual["coverage"] == pytest.approx(742 / 743)
    assert actual["capture_price"] == pytest.approx((741 * 10 - 50 * 30) / (741 + 50))
    assert pd.isna(monthly_capture(hourly.iloc[:-10]).iloc[0]["capture_price"])


def test_past_only_training_and_year_aggregation():
    months = pd.period_range("2021-01", "2025-12", freq="M")
    history = pd.DataFrame(
        {"capture_price": np.arange(len(months)) % 12 * 2 - 5, "export_per_hour": np.arange(len(months)) % 12 + 1},
        index=months,
    )
    issue = pd.Period("2025-12", freq="M")
    target = pd.period_range("2026-01", periods=12, freq="M")
    before = predict_at(history, issue, target)
    assert before.columns.tolist() == ["Ridge ML", "XGBoost", "Seasonal baseline"]
    assert np.isfinite(before["XGBoost"]).all()
    history.loc[history.index >= issue, "capture_price"] = 1_000_000
    assert predict_at(history, issue, target).equals(before)
    result = next_year_forecast(history, date(2025, 12, 2))
    assert result.prices[list(MODELS)].equals(before)
    assert not result.backtest.empty
    assert result.backtest[[*MODELS, "observed"]].notna().all().all()
    assert result.prices["Solar export weight"].sum() == pytest.approx(1)
    for model in MODELS:
        assert result.annual_price[model] == pytest.approx((before[model] * result.prices["Solar export weight"]).sum())


def test_cambium_leap_year_viewer_labels_preserve_8760_paired_records():
    full = pd.date_range("2040-01-01", "2041-01-01", freq="h", tz="UTC", inclusive="left")
    raw = json.dumps({
        "data": {"base": {"x": full.astype(str).tolist()},
                 "layers": [{"name": "Utility-scale PV", "y": list(range(8760))}]}
    }).encode()
    hours = parse_hourly(raw, "Utility-scale PV", 2040)
    assert len(hours) == 8760
    assert hours.loc["2040-03-01"].iloc[0] == 1416
    assert hours.index[-1] == full[-1]
