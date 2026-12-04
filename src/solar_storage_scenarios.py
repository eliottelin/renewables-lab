"""Replay solar-only battery policies under paired and independent forecast errors."""

from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd

from src.battery import Battery, settle
from src.caiso_pipeline import TZ, expected_index
from src.forecasting import issuance_and_cutoff

RESIDUAL_DAYS = 28
PLANT_MW = 100.0
CHARGE_HOURS = 6
DISCHARGE_HOURS = 4
SOLAR_ONLY = 'Solar only'
POINT = 'Point forecast'
PAIRED = 'Paired scenarios'
INDEPENDENT = 'Independent scenarios'
HINDSIGHT = 'Hindsight windows'


@dataclass(frozen=True)
class SolarChargeWindow:
    charge_start: int
    discharge_start: int


WINDOWS = tuple(SolarChargeWindow(charge, discharge) for charge in (7, 9, 11) for discharge in (14, 16, 18, 20)
                if charge + CHARGE_HOURS <= discharge)


def execute_windows(solar: np.ndarray, hours: np.ndarray, battery: Battery,
                    window: SolarChargeWindow | None) -> tuple[np.ndarray, np.ndarray]:
    """Apply the same clock windows to each path using current solar and state of charge."""
    charge = np.zeros_like(solar, dtype=float)
    discharge = np.zeros_like(solar, dtype=float)
    if window is None:
        return charge, discharge
    charging = (hours >= window.charge_start) & (hours < window.charge_start + CHARGE_HOURS)
    selling = (hours >= window.discharge_start) & (hours < window.discharge_start + DISCHARGE_HOURS)
    if window.charge_start + CHARGE_HOURS > window.discharge_start:
        raise ValueError('Charge and discharge windows must be sequential and disjoint.')
    storage_limit = min(battery.energy_mwh, battery.energy_mwh * battery.daily_cycles,
                        selling.sum() * battery.power_mw / battery.eta)
    stored = np.zeros(solar.shape[0])
    for i in np.flatnonzero(charging):
        charge[:, i] = np.minimum(np.minimum(solar[:, i], battery.power_mw), np.maximum(0, storage_limit - stored) / battery.eta)
        stored += charge[:, i] * battery.eta
    for i in np.flatnonzero(selling):
        discharge[:, i] = np.minimum(np.maximum(stored, 0) * battery.eta, battery.power_mw)
        stored -= discharge[:, i] / battery.eta
    return charge, discharge


def choose_windows(prices: np.ndarray, solar: np.ndarray, hours: np.ndarray, battery: Battery
                   ) -> tuple[SolarChargeWindow | None, SolarChargeWindow | None]:
    """Choose windows for paired paths and for the Cartesian product of their marginals."""
    paired_window = independent_window = None
    paired_margin = independent_margin = 0.0
    average_price = prices.mean(axis=0)
    for window in WINDOWS:
        charge, discharge = execute_windows(solar, hours, battery, window)
        shifted = discharge - charge
        wear = float(discharge.sum(axis=1).mean() * battery.wear_usd_per_mwh)
        paired = float((shifted * prices).sum(axis=1).mean() - wear)
        # In the independent product, each price trajectory occurs with each solar trajectory equally.
        independent = float(np.dot(shifted.mean(axis=0), average_price) - wear)
        if paired > paired_margin + 1e-9:
            paired_window, paired_margin = window, paired
        if independent > independent_margin + 1e-9:
            independent_window, independent_margin = window, independent
    return paired_window, independent_window


def _complete_days(components: pd.DataFrame) -> dict[date, pd.DataFrame]:
    days = {}
    required = ['actual_price', 'actual_solar_mwh', 'predicted_price', 'predicted_solar_mwh']
    for key, rows in components.groupby('delivery_date', sort=True):
        day = date.fromisoformat(str(key))
        frame = rows.set_index('interval_start_utc').sort_index()
        index = expected_index(str(day), str(day + timedelta(days=1)), 'h')
        # Compare equal-length local clock-day blocks. Keep the archived DST inputs intact.
        if len(index) == 24 and frame.index.equals(index) and np.isfinite(frame[required].to_numpy(float)).all():
            days[day] = frame
    return days


def replay_solar_storage(calibration: pd.DataFrame, evaluation: pd.DataFrame, battery: Battery,
                         *, plant_mw: float = PLANT_MW) -> tuple[pd.DataFrame, dict]:
    """Plan using matured historical forecast errors, then replay using observed hourly values."""
    calibrated = _complete_days(calibration)
    tested = _complete_days(evaluation)
    requested = sorted(date.fromisoformat(str(day)) for day in evaluation.delivery_date.unique())
    if not requested or not calibrated:
        raise ValueError('Storage replay requires historical forecasts and evaluation days.')
    _, first_cutoff = issuance_and_cutoff(requested[0])
    reference_days = [frame.actual_solar_mwh for day, frame in calibrated.items() if day <= first_cutoff.date()]
    if not reference_days:
        raise ValueError('No mature solar output observations for the plant scaling reference.')
    reference = pd.concat(reference_days)
    positive = reference.loc[reference.gt(0)]
    if positive.empty:
        raise ValueError('The plant scaling reference requires positive observed solar exports.')
    if not np.isfinite(plant_mw) or plant_mw <= 0:
        raise ValueError('Solar plant capacity must be finite and positive.')
    scale = plant_mw / float(positive.quantile(.99))
    history = {**calibrated, **tested}
    plans = []
    skipped = {}
    for day in requested:
        if day not in tested:
            skipped[str(day)] = 'incomplete observations or a non-24-hour delivery day'
            continue
        _, cutoff = issuance_and_cutoff(day)
        eligible = sorted(old for old in history if old <= cutoff.date())[-RESIDUAL_DAYS:]
        if len(eligible) < RESIDUAL_DAYS:
            skipped[str(day)] = 'too few mature hourly forecast-error paths'
            continue
        actual = tested[day]
        hours = pd.DatetimeIndex(actual.index).tz_convert(TZ).strftime('%H').astype(int).to_numpy()
        price = actual.predicted_price.to_numpy(float)
        solar = actual.predicted_solar_mwh.to_numpy(float)
        price_errors = np.stack([(history[old].actual_price - history[old].predicted_price).to_numpy(float) for old in eligible])
        solar_errors = np.stack([(history[old].actual_solar_mwh - history[old].predicted_solar_mwh).to_numpy(float) for old in eligible])
        scenario_prices = price + price_errors
        scenario_solar = np.clip((solar + solar_errors) * scale, 0, plant_mw)
        paired, independent = choose_windows(scenario_prices, scenario_solar, hours, battery)
        point_solar = np.clip(solar * scale, 0, plant_mw)
        point, _ = choose_windows(price[None, :], point_solar[None, :], hours, battery)
        settled_price = actual.actual_price.to_numpy(float)
        settled_solar = np.clip(actual.actual_solar_mwh.to_numpy(float) * scale, 0, plant_mw)
        hindsight, _ = choose_windows(settled_price[None, :], settled_solar[None, :], hours, battery)
        for strategy, window in ((SOLAR_ONLY, None), (POINT, point), (PAIRED, paired),
                                 (INDEPENDENT, independent), (HINDSIGHT, hindsight)):
            charge, discharge = execute_windows(settled_solar[None, :], hours, battery, window)
            table = settle(charge[0], discharge[0], settled_price, battery)
            plans.append(table.assign(
                delivery_date=str(day), interval_start_utc=actual.index, strategy=strategy, plant_mw=plant_mw,
                charge_start=float(window.charge_start) if window else np.nan,
                discharge_start=float(window.discharge_start) if window else np.nan,
                calibration_cutoff=cutoff.strftime('%Y-%m-%d'), last_residual_date=str(eligible[-1]), residual_days=len(eligible),
                observed_solar_mwh=settled_solar, point_solar_mwh=point_solar, point_price_usd_mwh=price,
                site_export_mwh=settled_solar - charge[0] + discharge[0],
                site_value_usd=settled_solar * settled_price + table.energy_margin_usd,
            ))
    if not plans:
        raise ValueError('No complete matched hours to replay for any storage strategy.')
    return pd.concat(plans, ignore_index=True), {'skipped': skipped, 'solar_scale': scale, 'solar_scale_cutoff': str(first_cutoff.date())}
