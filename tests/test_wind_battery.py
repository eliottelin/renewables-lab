from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.battery import Battery, CEILING, FORECAST, RULE, optimal_schedule, settle, simulate, summarize
from src.caiso_pipeline import expected_index
from src.wind_forecast import capture_outcomes, predict_wind_tomorrow


def test_wind_and_solar_use_their_own_export_weights():
    index = expected_index('2025-01-01', '2025-01-02', 'h')
    hourly = pd.DataFrame({'lmp_usd_per_mwh': [-10., 50.] + [1.]*22}, index=index)
    for technology, exports in [('solar', [3., 1.]), ('wind', [1., 3.])]:
        hourly[f'{technology}_mwh_export'] = exports+[0.]*22
        hourly[f'{technology}_mwh_signed'] = hourly[f'{technology}_mwh_export']
        hourly[f'{technology}_mwh_import'] = 0.
    assert capture_outcomes(hourly, 'wind').actual.iloc[0] == 35.
    assert capture_outcomes(hourly, 'solar').actual.iloc[0] == 5.
    hourly.loc[index[-1], 'wind_mwh_export'] = np.nan
    assert np.isnan(capture_outcomes(hourly, 'wind').actual.iloc[0])
    assert capture_outcomes(hourly, 'solar').actual.iloc[0] == 5.


def test_wind_tomorrow_uses_only_cutoff_history(monkeypatch):
    from src import wind_forecast

    index = expected_index('2025-01-01', '2025-08-02', 'h')
    hourly = pd.DataFrame({'lmp_usd_per_mwh': np.linspace(10, 50, len(index))}, index=index)
    for technology in ('solar', 'wind'):
        hourly[f'{technology}_mwh_export'] = 1.
        hourly[f'{technology}_mwh_signed'] = 1.
        hourly[f'{technology}_mwh_import'] = 0.
    monkeypatch.setattr(wind_forecast, 'load_hours', lambda *_: hourly)
    selected = ('daily_ridge_control',)
    first = predict_wind_tomorrow(Path.cwd(), selected, 150, now='2025-07-30T16:00Z')
    hourly.loc[expected_index('2025-07-29', '2025-08-02', 'h'), 'lmp_usd_per_mwh'] = 1000.
    second = predict_wind_tomorrow(Path.cwd(), selected, 150, now='2025-07-30T16:00Z')
    assert str(first[1]) == '2025-07-28'
    pd.testing.assert_frame_equal(first[3], second[3])


def test_optimizer_respects_capacity_power_cycles_and_direction_at_negative_prices():
    battery = Battery(2, 3, .81, .5, 4)
    prices = np.array([-80, -60, -30, 50, 80], dtype=float)
    charge, discharge = optimal_schedule(prices, battery)
    result = settle(charge, discharge, prices, battery)
    assert result.energy_margin_usd.sum() > 0
    assert result.gross_arbitrage_usd.iloc[0] > 0
    assert (charge * discharge < 1e-8).all()
    assert np.max(charge) <= 2 + 1e-8 and np.max(discharge) <= 2 + 1e-8
    assert result.stored_mwh.min() >= -1e-8 and result.stored_mwh.max() <= 3 + 1e-8
    assert result.stored_mwh.iloc[-1] == pytest.approx(0, abs=1e-8)
    assert discharge.sum() / battery.eta <= 1.5 + 1e-8
    assert discharge.sum() == pytest.approx(charge.sum()*.81)


def test_dst_coverage_and_predicted_dispatch_ignores_realized_prices():
    index = expected_index('2025-10-25', '2025-11-04', 'h')
    local = index.tz_convert('America/Los_Angeles')
    prices = pd.Series(np.where(local.hour < 12, 10., 60.), index=index)
    battery = Battery(2, 4, .85, 1., 5.)
    day = '2025-11-02'
    result, skipped = simulate(prices, day, 1, battery)
    assert not skipped
    assert result.groupby('strategy').size().tolist() == [25]*3
    totals = summarize(result)
    assert totals.loc[CEILING, 'energy_margin_usd'] >= max(totals.loc[RULE, 'energy_margin_usd'],
                                                          totals.loc[FORECAST, 'energy_margin_usd']) - 1e-6
    between = expected_index(day, '2025-11-03', 'h')
    different = prices.copy()
    different.loc[between] = prices.loc[between].iloc[::-1].to_numpy()
    rerun, _ = simulate(different, day, 1, battery)
    fields = ['charge_mwh', 'discharge_mwh']
    pd.testing.assert_frame_equal(result.loc[result.strategy.eq(FORECAST), fields],
                                  rerun.loc[rerun.strategy.eq(FORECAST), fields])


def test_flat_positive_prices_allow_optimizer_to_stay_idle():
    charge, discharge = optimal_schedule([30]*24, Battery(2, 4, .85, 1, 5))
    assert not charge.any() and not discharge.any()
