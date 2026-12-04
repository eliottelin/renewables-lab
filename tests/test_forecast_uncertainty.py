import numpy as np
import pandas as pd
import pytest

from src.battery import Battery
from src.caiso_pipeline import TZ, expected_index
from src.forecast_uncertainty import capture_ranges
from src.solar_storage_scenarios import HINDSIGHT, SolarChargeWindow, choose_windows, execute_windows, replay_solar_storage


def test_capture_ranges_use_mature_errors_and_keep_signed_bounds():
    days = pd.date_range('2026-08-22', '2026-10-04')
    predictions = pd.DataFrame([
        {'delivery_date': day.strftime('%Y-%m-%d'), 'model': model, 'prediction': -2,
         'actual': 100 if day.strftime('%Y-%m-%d') in ('2026-09-29', '2026-09-30') else int(day.month == 10),
         'partition': 'test' if day.month == 10 else 'development'}
        for model in ('weather', 'simple') for day in days
    ])

    results = capture_ranges(predictions, ('weather', 'simple'))
    first = results.loc[results.delivery_date.eq('2026-10-01') & results.nominal.eq(.8)]

    assert len(first) == 4
    assert first.calibration_days.eq(38).all()
    assert first.last_calibration_date.eq('2026-09-28').all()
    assert first.lower.eq(-4).all() and first.upper.eq(0).all()
    assert first.covered.eq(False).all()
    assert first.interval_score.to_numpy() == pytest.approx([14] * 4)
    later = results.loc[results.delivery_date.eq('2026-10-04')]
    assert set(later.last_calibration_date) == {'2026-09-28', '2026-10-01'}


def test_solar_only_execution_obeys_available_output_and_losses():
    hours = np.arange(24)
    solar = np.zeros((1, 24))
    solar[0, 10] = 3
    battery = Battery(2, 4, .81, 1, 5)

    charge, discharge = execute_windows(solar, hours, battery, SolarChargeWindow(7, 18))

    assert charge.sum() == pytest.approx(2)
    assert charge[0, 10] == pytest.approx(2)
    assert discharge.sum() == pytest.approx(1.62)
    assert discharge[0, 18] == pytest.approx(1.62)
    stored = (charge * battery.eta - discharge / battery.eta).cumsum(axis=1)
    assert stored.min() >= -1e-12 and stored.max() <= battery.energy_mwh
    assert stored[0, -1] == pytest.approx(0)


def test_same_price_and_solar_marginals_can_favor_different_windows():
    hours = np.arange(24)
    prices = np.zeros((2, 24))
    prices[0, 18:] = -10
    prices[1, 18:] = 100
    solar = np.zeros_like(prices)
    solar[0, 10] = 2
    battery = Battery(2, 4, 1, 1, 5)

    paired, independent = choose_windows(prices, solar, hours, battery)

    assert paired is None  # the usable solar and valuable discharge occur in different paths
    assert independent == SolarChargeWindow(7, 18)


def test_smaller_plant_replay_uses_only_pre_delivery_information_to_choose_windows():
    index = expected_index('2026-09-01', '2026-10-02', 'h')
    local = index.tz_convert(TZ)
    hours = local.strftime('%H').astype(int).to_numpy()
    price = np.where(hours >= 18, 100., 10.)
    solar = np.where((hours >= 10) & (hours <= 13), 40., 0.)
    components = pd.DataFrame({
        'interval_start_utc': index, 'delivery_date': local.strftime('%Y-%m-%d'),
        'actual_price': price, 'predicted_price': price,
        'actual_solar_mwh': solar, 'predicted_solar_mwh': solar,
    })
    bank = components.loc[components.delivery_date.lt('2026-10-01')]
    target = components.loc[components.delivery_date.eq('2026-10-01')]
    battery = Battery(2, 4, .85, 1, 5)

    plan, _ = replay_solar_storage(bank, target, battery, plant_mw=1)
    changed, _ = replay_solar_storage(bank, target.assign(actual_price=-target.actual_price, actual_solar_mwh=0),
                                      battery, plant_mw=1)

    keep = ['strategy', 'charge_start', 'discharge_start']
    pd.testing.assert_frame_equal(plan.loc[plan.strategy.ne(HINDSIGHT), keep],
                                  changed.loc[changed.strategy.ne(HINDSIGHT), keep])
    assert plan.energy_margin_usd.max() > 0
    assert changed.loc[changed.strategy.ne(HINDSIGHT), 'energy_margin_usd'].eq(0).all()
    assert plan.observed_solar_mwh.max() == 1
    assert plan.charge_mwh.le(plan.observed_solar_mwh).all()
    assert plan.last_residual_date.eq('2026-09-28').all()
