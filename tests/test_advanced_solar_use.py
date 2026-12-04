import numpy as np
import pandas as pd
import pytest
from types import SimpleNamespace

from src.forecasting_weather import DAILY_WX, WX
from src.solar_model_use import prepare_hourly_tail


def test_live_hourly_target_keeps_exact_grid_and_excludes_future_outcomes():
    day = pd.Timestamp('2026-11-01')
    from src.hourly_forecast_blocks import delivery_hours

    periods = [delivery_hours(date) for date in ('2026-10-29', '2026-11-01')]
    raw = pd.DataFrame({'lmp_usd_per_mwh': 7.0, 'solar_mwh_export': 10.0}, index=periods[0].append(periods[1]))
    issued = pd.DataFrame({column: np.arange(25, dtype=float) for column in WX}, index=periods[1])
    issued['weather_available'] = 1.0
    daily = pd.DataFrame({'capture_lag3': [15.0], 'capture_lag7': [20.0]}, index=pd.DatetimeIndex([day]))
    result = prepare_hourly_tail(raw, daily, day, day, {day: issued})

    assert result.index.equals(periods[1]) and len(result) == 25
    assert result[['actual_price', 'actual_solar']].isna().all().all()
    assert result.price_lag3.tolist() == [7.0] * 25
    assert result[WX[0]].iloc[:3].tolist() == [0.0, 0.5, 1.5]


@pytest.mark.parametrize('weather_ready', [True, False])
def test_tomorrow_blend_runs_its_components_or_named_fallback(tmp_path, monkeypatch, weather_ready):
    from src import solar_model_use, training_lab
    from src.forecasting_extended import ARCHIVED

    days = pd.date_range('2025-01-01', '2026-01-16')
    frame = pd.DataFrame(1.0, index=days, columns=pd.Index(ARCHIVED + DAILY_WX))
    frame['actual'] = 10.0

    def load_inputs(root, day, *, include_weather, include_hourly):
        assert include_weather and include_hourly
        return frame, {}, {'experiment_id': 'test'}, weather_ready, [], {}, None

    if weather_ready:
        def load_with_hours(*args, **kwargs):
            return (*load_inputs(*args, **kwargs)[:-1], pd.DataFrame())
    else:
        load_with_hours = load_inputs
    monkeypatch.setattr(training_lab, 'fit_model', lambda *_: SimpleNamespace(predict=lambda *_: [12.0]))
    monkeypatch.setattr(solar_model_use, 'fit_solar_cnn', lambda *_: (
        np.array([20.0]), np.zeros((1, 25, 2)), np.array([False]), 150,
    ))
    _, _, _, table = training_lab.predict_tomorrow(
        tmp_path, ('cnn_daily_blend',), 365, now=pd.Timestamp('2026-01-15T17:00Z'),
        load_inputs=load_with_hours,
    )
    table = table.set_index('Model')
    if weather_ready:
        assert table.loc['CNN + daily XGBoost', 'Forecast ($/MWh)'] == 16.0
    else:
        assert pd.isna(table.loc['CNN + daily XGBoost', 'Forecast ($/MWh)'])
        assert table.loc['XGBoost: past values', 'Forecast ($/MWh)'] == 12.0
        assert table.loc['XGBoost: past values', 'Status'].startswith('Fallback')
