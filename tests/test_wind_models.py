from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from src.caiso_pipeline import expected_index
from src.wind_forecast import capture_outcomes
from src.forecasting_extended import features


def wind_hours(start, end):
    index = expected_index(start, end, 'h')
    return pd.DataFrame({
        'lmp_usd_per_mwh': -5.0,
        'wind_mwh_export': 8.0, 'wind_mwh_import': 0.0, 'wind_mwh_signed': 8.0,
        'solar_mwh_export': 0.0, 'solar_mwh_import': 0.0, 'solar_mwh_signed': 0.0,
    }, index=index)


@pytest.mark.parametrize(('day', 'stop', 'hours'), [
    ('2026-03-08', '2026-03-09', 23), ('2026-11-01', '2026-11-02', 25),
])
def test_wind_hourly_blocks_respect_dst_and_delayed_observations(day, stop, hours):
    from src.wind_forecast import pack_wind_days

    delivery = date.fromisoformat(day)
    start = (delivery - timedelta(days=8)).isoformat()
    hourly = wind_hours(start, stop)
    original = pack_wind_days(hourly, features(capture_outcomes(hourly)))
    latest = expected_index((delivery - timedelta(days=2)).isoformat(), stop, 'h')
    hourly.loc[latest, 'lmp_usd_per_mwh'] = -100
    hourly.loc[latest, ['wind_mwh_export', 'wind_mwh_signed']] = 100
    changed = pack_wind_days(hourly, features(capture_outcomes(hourly)))
    day_index = original.dates.get_loc(pd.Timestamp(day))

    assert original.valid_hours[day_index].sum() == hours
    assert not original.known_night.any()
    np.testing.assert_equal(original.inputs[day_index], changed.inputs[day_index])
    np.testing.assert_equal(original.outcomes[day_index, :hours, 0], -5)
    np.testing.assert_equal(original.outcomes[day_index, :hours, 1], 8)
    assert changed.outcomes[day_index, 0, 0] == -100


def test_wind_blend_uses_signed_prices_and_no_night_clamp(monkeypatch):
    from src import wind_forecast as wind

    hourly = wind_hours('2025-09-01', '2026-01-05')
    daily = features(capture_outcomes(hourly))
    train = daily.loc[:'2025-12-31']
    evaluation = daily.loc['2026-01-03':'2026-01-04']
    blocks = wind.pack_wind_days(hourly, daily)

    def fixed_curves(blocks, train, test):
        predicted = np.zeros((len(test), 25, 2))
        predicted[:, 0, 0] = -20
        predicted[:, 0, 1] = 4
        return predicted

    monkeypatch.setattr(wind, '_fit_cnn', fixed_curves)
    xgb, cnn, blend = 'daily_xgb_control', *wind.WIND_ADVANCED_MODELS
    points = wind.fit_wind_models(train, evaluation, [xgb, cnn, blend], blocks=blocks)

    np.testing.assert_allclose(points[cnn], -20)
    np.testing.assert_allclose(points[blend], (points[cnn] + points[xgb]) / 2)


def test_wind_tomorrow_refreshes_a_partially_cached_cutoff_day(tmp_path, monkeypatch):
    from src import wind_forecast as wind

    full = wind_hours('2025-09-01', '2026-01-02')
    partial = full.iloc[:-23]
    calls = []

    def fetch(workspace, start, end):
        calls.append((start, end))
        return {'source_errors': []}

    monkeypatch.setattr(wind, 'load_hours', lambda _: partial)
    monkeypatch.setattr(wind, 'run_pipeline', fetch)
    monkeypatch.setattr(wind, 'checked_hourly', lambda *_: (full.iloc[-24:], {}))
    result = wind.predict_wind_tomorrow(tmp_path, [wind.WIND_RIDGE], 123, now='2026-01-03T16:00Z')
    assert calls == [('2026-01-01', '2026-01-02')]
    assert result[1].isoformat() == '2026-01-01'
    assert result[3].loc[0, 'Forecast ($/MWh)'] == pytest.approx(-5)
