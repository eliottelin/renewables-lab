"""Pack Pacific delivery days for the matched hourly forecasting experiment."""

from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd

from src.caiso_pipeline import expected_index
from src.forecasting_weather import HOUR_FEATURES, WEATHER_START, WX, plug_in_capture

MAX_HOURS = 25
TARGETS = ('actual_price', 'actual_solar')


def delivery_hours(day: str) -> pd.DatetimeIndex:
    return expected_index(day, (date.fromisoformat(day) + timedelta(days=1)).isoformat(), 'h')


@dataclass(frozen=True)
class HourlyBlocks:
    dates: pd.DatetimeIndex
    inputs: np.ndarray
    outcomes: np.ndarray
    valid_hours: np.ndarray
    known_night: np.ndarray


def pack_days(hourly: pd.DataFrame) -> HourlyBlocks:
    groups = hourly.sort_index().groupby('delivery_date', sort=True)
    n_days = groups.ngroups
    inputs = np.full((n_days, MAX_HOURS, len(HOUR_FEATURES)), np.nan)
    outcomes = np.full((n_days, MAX_HOURS, len(TARGETS)), np.nan)
    valid = np.zeros((n_days, MAX_HOURS), dtype=bool)
    night = np.zeros_like(valid)
    dates = []
    irradiance_columns = [name for name in WX if name.startswith('ghi_')]
    for i, (delivery_date, day) in enumerate(groups):
        key = str(delivery_date)
        dates.append(key)
        if not day.index.equals(delivery_hours(key)):
            raise ValueError(f'{key} does not match its Pacific delivery-hour grid')
        hours = slice(len(day))
        inputs[i, hours] = day[list(HOUR_FEATURES)].to_numpy(dtype=float)
        outcomes[i, hours] = day[list(TARGETS)].to_numpy(dtype=float)
        valid[i, hours] = True
        irradiance = day[irradiance_columns].to_numpy(dtype=float)
        night[i, hours] = np.isfinite(irradiance).all(axis=1) & (irradiance <= 0).all(axis=1)
    return HourlyBlocks(pd.DatetimeIndex(dates), inputs, outcomes, valid, night)


def training_indices(blocks: HourlyBlocks, cutoff: date) -> np.ndarray:
    start = max(date.fromisoformat(WEATHER_START), cutoff - timedelta(days=729))
    eligible = (blocks.dates >= pd.Timestamp(start)) & (blocks.dates <= pd.Timestamp(cutoff))
    complete = (~blocks.valid_hours | np.isfinite(blocks.outcomes).all(axis=2)).all(axis=1)
    exports = np.nansum(blocks.outcomes[..., 1], axis=1) > 0
    return np.flatnonzero(eligible & complete & exports)


def capture_output(
    components: np.ndarray, valid: np.ndarray, night: np.ndarray, baseline: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    hourly = np.where(valid[..., None], components, 0.0)
    hourly[..., 1] = np.where(night, 0.0, np.maximum(hourly[..., 1], 0.0))
    result = [plug_in_capture(day[:, 0], day[:, 1], fallback) for day, fallback in zip(hourly, baseline)]
    capture, used_fallback = zip(*result)
    return np.asarray(capture), hourly, np.asarray(used_fallback)
