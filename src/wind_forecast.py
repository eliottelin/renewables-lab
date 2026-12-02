"""Wind capture forecasts using wind exports and the existing causal features."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from src.caiso_pipeline import TZ, local_midnight, run_pipeline
from src.dashboard_data import market_history
from src.forecasting import issuance_and_cutoff
from src.forecasting_extended import features, checked_hourly
from src.market_value import summarize_periods
from src.training_lab import BASELINE_COLUMN, MODEL_NAMES, fit_model, model_columns, training_rows

MODELS = ('daily_xgb_control', 'daily_ridge_control', 'forest')
FINAL_START = '2026-10-01'
FINAL_END = '2026-11-30'


def load_hours(root):
    empty = pd.DataFrame(index=pd.DatetimeIndex([], tz='UTC'))
    hourly = market_history(root, empty)
    if hourly.empty:
        raise ValueError('Build the cached hourly market history first.')
    return hourly


def capture_outcomes(hourly, technology='wind'):
    values = summarize_periods(hourly)
    values = values.loc[values.technology.eq(technology)].set_index('period')
    local_dates = hourly.index.tz_convert(TZ).strftime('%Y-%m-%d')
    flat = hourly.lmp_usd_per_mwh.groupby(local_dates).mean().reindex(values.index)
    daily = values[['export_capture_price', 'export_mwh']].rename(columns={
        'export_capture_price': 'actual', 'export_mwh': 'actual_export_mwh',
    })
    daily['flat_price'] = flat.where(values.status.eq('ok'))
    daily.index = pd.to_datetime(daily.index)
    return daily


def load_frame(root):
    return features(capture_outcomes(load_hours(root)))


def predict_wind_tomorrow(root, models, days, now=None):
    from src.live_forecast import forecast_clock

    if not models or any(model not in MODELS for model in models):
        raise ValueError('Choose at least one past-values wind model.')
    stamp = now if now is not None else datetime.now(timezone.utc)
    day, _, _ = forecast_clock(stamp)
    _, cutoff = issuance_and_cutoff(day)
    root = Path(root)
    hourly = load_hours(root)
    last = hourly.index.max().tz_convert(TZ).date()
    if last < cutoff.date():
        start = (last + timedelta(days=1)).isoformat()
        stop = (cutoff + pd.DateOffset(days=1)).strftime('%Y-%m-%d')
        if (cutoff.date() - last).days > 90:
            raise ValueError('More than 90 days of wind history are missing. Update the market cache first.')
        workspace = root / 'data/processed/live_workspace'
        quality = run_pipeline(workspace, start, stop)
        if quality['source_errors']:
            raise ValueError('The recent CAISO feed could not supply all requested files.')
        recent, _ = checked_hourly(workspace, start, stop)
        hourly = pd.concat([hourly, recent])
    end = (cutoff + pd.DateOffset(days=1)).strftime('%Y-%m-%d')
    hourly = hourly.loc[hourly.index < local_midnight(end).tz_convert('UTC')]
    observed = capture_outcomes(hourly)
    if not pd.notna(observed.loc[cutoff, 'actual']):
        raise ValueError(f'Wind capture on {cutoff.date()} is incomplete.')
    frame = features(observed.reindex(pd.date_range(observed.index.min(), day)))
    baseline = float(frame.loc[day, BASELINE_COLUMN])
    if not np.isfinite(baseline):
        raise ValueError('Simple forecast inputs are unavailable.')
    rows = []
    with threadpool_limits(limits=1):
        for model in models:
            try:
                train = training_rows(frame, cutoff, days, model)
            except ValueError:
                rows.append((MODEL_NAMES[model], np.nan, 0, 'Fewer than 120 usable training days'))
                continue
            fit = fit_model(train, model)
            value = float(fit.predict(frame.loc[[day], model_columns(model)].to_numpy(float))[0])
            rows.append((MODEL_NAMES[model], value, len(train), 'Ready'))
    rows.append(('Simple forecast', baseline, None, 'Benchmark'))
    return day.date(), cutoff.date(), datetime.now(timezone.utc), pd.DataFrame(
        rows, columns=pd.Index(['Model', 'Forecast ($/MWh)', 'Training days', 'Status']),
    )


def walk_forward(hourly, technology, evaluation_dates):
    """Same models and weekly cutoff for a matched solar/wind comparison."""
    daily = features(capture_outcomes(hourly, technology))
    model_names = MODELS[:2]
    rows = []
    fitted = {}
    with threadpool_limits(limits=1):
        for i, day in enumerate(evaluation_dates):
            if i % 7 == 0:
                _, cutoff = issuance_and_cutoff(day)
                for model in model_names:
                    train = training_rows(daily, cutoff, 730, model)
                    fitted[model] = fit_model(train, model)
            row = daily.loc[day]
            values = {'Simple forecast': float(row[BASELINE_COLUMN])}
            for model in model_names:
                values[MODEL_NAMES[model]] = float(
                    fitted[model].predict(daily.loc[[day], model_columns(model)].to_numpy(float))[0])
            rows.append({'delivery_date': day, 'technology': technology,
                         'actual': float(row.actual), **values})
    return pd.DataFrame(rows)
