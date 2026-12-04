"""Build and fit the hourly solar model used in the F5 blend."""

import numpy as np
import pandas as pd

from src.caiso_pipeline import TZ, expected_index, local_midnight
from src.forecasting_extended import CALENDAR
from src.forecasting_weather import HOUR_FEATURES, WEATHER_START, WX, hourly_lags
from src.hourly_forecast_blocks import capture_output, pack_days

SOLAR_ADVANCED = ('cnn_daily_blend', 'temporal_convolution')
BASELINE = 'baseline_latest_weekly_blend'


def prepare_hourly_tail(raw, daily, start, day, weather_by_day):
    """Build the study features for days beyond the locked hourly archive."""
    end = day + pd.DateOffset(days=1)
    cutoff = day - pd.DateOffset(days=3)
    available_until = local_midnight(f'{cutoff + pd.DateOffset(days=1):%Y-%m-%d}').tz_convert('UTC')
    known = raw.loc[raw.index < available_until]
    index = expected_index(f'{start:%Y-%m-%d}', f'{end:%Y-%m-%d}', 'h')
    local = pd.Series(index).dt.tz_convert(TZ)
    dates = pd.DatetimeIndex(local.dt.tz_localize(None).dt.normalize())
    hour = daily.reindex(dates).reindex(columns=list(CALENDAR + ('capture_lag3', 'capture_lag7')))
    hour.index = index
    hour['hour_sin'] = np.sin(2 * np.pi * local.dt.hour.to_numpy() / 24)
    hour['hour_cos'] = np.cos(2 * np.pi * local.dt.hour.to_numpy() / 24)
    hour['utc_offset'] = [stamp.utcoffset().total_seconds() / 3600 for stamp in local]
    weather_columns = [*WX, 'weather_available']
    weather = pd.concat(list(weather_by_day.values())).reindex(columns=weather_columns) if weather_by_day else None
    hour[weather_columns] = weather.reindex(index) if weather is not None else np.nan
    hour['weather_available'] = hour.weather_available.fillna(0.0)
    for col in WX:
        if col.startswith('ghi_'):
            grouped = hour[col].groupby(dates)
            prior = grouped.shift(1).where(grouped.cumcount().ne(0), hour[col])
            hour[col] = (hour[col] + prior) / 2

    # Reuse the archive's same-clock-hour lags, including its fall-back rule.
    lead_in = start - pd.DateOffset(days=7)
    grid = expected_index(f'{lead_in:%Y-%m-%d}', f'{end:%Y-%m-%d}', 'h')
    source = known.reindex(grid)
    for lag in (3, 7):
        lags = hourly_lags(source, lag)
        hour[f'price_lag{lag}'] = lags.lmp_usd_per_mwh.to_numpy()[-len(index):]
        hour[f'solar_lag{lag}'] = lags.solar_mwh_export.to_numpy()[-len(index):]
    hour['actual_price'] = source.lmp_usd_per_mwh.reindex(index)
    hour['actual_solar'] = source.solar_mwh_export.reindex(index)
    hour['delivery_date'] = dates.strftime('%Y-%m-%d')
    return hour


def fit_solar_cnn(hourly, train, evaluation):
    """Fit only on earlier complete days and return the daily and hourly predictions."""
    from src.neural_forecast import fit_neural, torch

    common_dates = train.index[train.index >= pd.Timestamp(WEATHER_START)].union(evaluation.index)
    blocks = pack_days(hourly.loc[hourly.delivery_date.isin(common_dates.strftime('%Y-%m-%d'))])
    test = blocks.dates.get_indexer(evaluation.index)
    if (test < 0).any():
        raise ValueError('Hourly solar inputs are missing on a forecast date.')
    valid = blocks.valid_hours
    issue_covered = (blocks.inputs[..., HOUR_FEATURES.index('weather_available')] == 1) | ~valid
    if not issue_covered[test].all():
        raise ValueError('The hourly model needs complete weather available by 08:00 Pacific.')
    complete = (~valid | np.isfinite(blocks.outcomes).all(axis=-1)).all(axis=1)
    exports = np.nansum(blocks.outcomes[..., 1], axis=1) > 0
    before = blocks.dates < evaluation.index.min() - pd.Timedelta(days=2)
    fit_rows = np.flatnonzero(blocks.dates.isin(train.index) & before & complete & exports)
    if len(fit_rows) < 120:
        raise ValueError('The CNN needs at least 120 complete hourly training days.')
    torch.set_num_threads(1)
    estimate = fit_neural(blocks, fit_rows, test)
    capture, curves, fallback = capture_output(estimate, valid[test], blocks.known_night[test],
                                               evaluation[BASELINE].to_numpy(float))
    return capture, curves, fallback, len(fit_rows)
