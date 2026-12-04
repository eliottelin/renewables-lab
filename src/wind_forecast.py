"""Wind capture forecasts from delayed wind exports and SP15 prices."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from src.caiso_pipeline import TZ, expected_index, local_midnight, run_pipeline, sha256
from src.dashboard_data import market_history
from src.forecasting import issuance_and_cutoff
from src.forecasting_extended import ARCHIVED, features, checked_hourly
from src.hourly_forecast_blocks import MAX_HOURS, HourlyBlocks, capture_output
from src.market_value import summarize_periods
from src.training_lab import (
    BASELINE_COLUMN, BASELINE_NAME, MIN_TRAINING_DAYS, MODEL_NAMES, fit_model, model_columns, training_rows,
)

WIND_XGB = 'daily_xgb_control'
WIND_RIDGE = 'daily_ridge_control'
WIND_CNN = 'wind_temporal_convolution'
WIND_BLEND = 'wind_cnn_daily_blend'
WIND_BASELINE = 'latest_weekly_blend'
WIND_ADVANCED_MODELS = (WIND_CNN, WIND_BLEND)
MODELS = (WIND_XGB, WIND_RIDGE, 'forest', *WIND_ADVANCED_MODELS)
WIND_MODEL_NAMES = {
    WIND_XGB: MODEL_NAMES[WIND_XGB], WIND_RIDGE: MODEL_NAMES[WIND_RIDGE], 'forest': MODEL_NAMES['forest'],
    WIND_CNN: 'Wind Temporal CNN', WIND_BLEND: 'Wind CNN / XGBoost blend', WIND_BASELINE: BASELINE_NAME,
}
WIND_REPLAY_FOLDER = Path('reports/f5_wind')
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


def pack_wind_days(hourly: pd.DataFrame, daily: pd.DataFrame) -> HourlyBlocks:
    """Use a UTC grid with Pacific date labels; distinguish padding from missing outcomes."""
    dates = pd.DatetimeIndex(daily.index)
    start = (dates[0].date() - timedelta(days=7)).isoformat()
    end = (dates[-1].date() + timedelta(days=1)).isoformat()
    source_grid = expected_index(start, end, 'h')
    grid = source_grid[source_grid >= local_midnight(dates[0].strftime('%Y-%m-%d'))]
    local = grid.tz_convert(TZ)
    local_dates = local.normalize().tz_localize(None)
    day_indices = dates.get_indexer(local_dates)
    if (day_indices < 0).any():
        raise ValueError('Wind inputs require a complete calendar-day index.')
    offsets = pd.Series(day_indices).groupby(day_indices, sort=False).cumcount().to_numpy()
    observed = hourly.reindex(source_grid)[['lmp_usd_per_mwh', 'wind_mwh_export']]
    # Repeated wall-clock hours are separate targets but their mean is the lag feature.
    source_local = source_grid.tz_convert(TZ)
    by_hour = observed.groupby([pd.to_datetime(source_local.strftime('%Y-%m-%d')),
                                source_local.strftime('%H').astype(int)])
    earlier = by_hour.mean().where(by_hour.count().eq(by_hour.size(), axis='index'))
    lags = [earlier.reindex(pd.MultiIndex.from_arrays([local_dates - pd.DateOffset(days=lag), local.hour])).to_numpy()
            for lag in (3, 7)]
    angle = 2 * np.pi * local.hour / 24
    utc_offset = (local.tz_localize(None) - grid.tz_localize(None)).total_seconds() / 3600
    day_features = daily.loc[:, list(ARCHIVED)].reindex(local_dates).to_numpy(float)
    hour_features = np.column_stack([day_features, np.sin(angle), np.cos(angle), utc_offset, *lags])
    shape = (len(dates), MAX_HOURS)
    inputs = np.full((*shape, hour_features.shape[1]), np.nan)
    outcomes = np.full((*shape, 2), np.nan)
    valid = np.zeros(shape, dtype=bool)
    inputs[day_indices, offsets] = hour_features
    outcomes[day_indices, offsets] = observed.loc[grid].to_numpy(float)
    valid[day_indices, offsets] = True
    # Wind can export at every hour, so the physical night mask is always false.
    return HourlyBlocks(dates, inputs, outcomes, valid, np.zeros_like(valid))


class WindNeuralRuntimeError(ValueError):
    """The optional PyTorch dependency is unavailable for a selected wind model."""


def _fit_cnn(blocks, train, test):
    try:
        from src.neural_forecast import fit_neural
    except ModuleNotFoundError as exc:
        if exc.name != 'torch':
            raise
        raise WindNeuralRuntimeError('Install PyTorch to run the wind CNN and its blend.') from exc
    return fit_neural(blocks, train, test, 'cnn')


def fit_wind_models(train, evaluation, models, *, blocks=None):
    """Fit each requested estimator once on a common, cutoff-eligible cohort."""
    if not models or any(model not in MODELS for model in models):
        raise ValueError('Choose at least one wind model.')
    if evaluation.empty or len(train) < MIN_TRAINING_DAYS:
        raise ValueError('Choose at least 120 observed training days and one evaluation date.')
    _, cutoff = issuance_and_cutoff(evaluation.index.min())
    if train.index.max() > cutoff:
        raise ValueError('Wind training rows must be available through the D−3 delivery-date cutoff.')
    estimates = pd.DataFrame(index=evaluation.index)
    daily_models = [model for model in models if model not in WIND_ADVANCED_MODELS]
    if WIND_BLEND in models and WIND_XGB not in daily_models:
        daily_models.append(WIND_XGB)
    with threadpool_limits(limits=1):
        for model in daily_models:
            fit = fit_model(train, model)
            estimates[model] = fit.predict(evaluation[model_columns(model)].to_numpy(float))
        if any(model in WIND_ADVANCED_MODELS for model in models):
            if blocks is None:
                raise ValueError('Wind CNN requires hourly wind and SP15 market history.')
            train_indices = blocks.dates.get_indexer(train.index)
            test_indices = blocks.dates.get_indexer(evaluation.index)
            if (train_indices < 0).any() or (test_indices < 0).any():
                raise ValueError('Wind hours do not cover the selected delivery dates.')
            observed = blocks.outcomes[train_indices]
            valid = blocks.valid_hours[train_indices]
            if not (~valid | np.isfinite(observed).all(axis=2)).all() or (np.nansum(observed[..., 1], axis=1) <= 0).any():
                raise ValueError('Wind CNN training requires observed SP15 prices and positive daily wind exports.')
            block_predictions = _fit_cnn(blocks, train_indices, test_indices)
            cnn, _, _ = capture_output(
                block_predictions, blocks.valid_hours[test_indices], blocks.known_night[test_indices],
                evaluation[BASELINE_COLUMN].to_numpy(float),
            )
            estimates[WIND_CNN] = cnn
            if WIND_BLEND in models:
                estimates[WIND_BLEND] = (estimates[WIND_XGB] + estimates[WIND_CNN]) / 2
    estimates = estimates.loc[:, list(models)]
    if not np.isfinite(estimates.to_numpy()).all():
        raise ValueError('A wind model produced a non-finite forecast.')
    return estimates


def wind_fit_range(root, train, evaluation, models):
    """One chronological holdout split for the interactive comparison."""
    blocks = None
    if any(model in WIND_ADVANCED_MODELS for model in models):
        hourly = load_hours(root)
        dates = pd.date_range(train.index.min(), evaluation.index.max(), freq='D')
        daily = pd.concat([train, evaluation]).reindex(dates)
        blocks = pack_wind_days(hourly, daily)
    estimated = fit_wind_models(train, evaluation, models, blocks=blocks)
    predictions = pd.concat([
        evaluation.actual.rename('Observed'), evaluation[BASELINE_COLUMN].rename(BASELINE_NAME),
        estimated.rename(columns=WIND_MODEL_NAMES),
    ], axis=1)
    errors = predictions.drop(columns='Observed').sub(predictions['Observed'], axis=0)
    scores = pd.DataFrame({
        'MAE ($/MWh)': errors.abs().mean(),
        'RMSE ($/MWh)': errors.pow(2).mean().pow(.5),
    }).sort_values('MAE ($/MWh)')
    return predictions, scores


def ranked_wind_models(root):
    """Order selectable wind models by replay MAE, with Ridge first without a report."""
    fallback = (WIND_RIDGE, *(model for model in MODELS if model != WIND_RIDGE))
    try:
        summary = json.loads((Path(root) / WIND_REPLAY_FOLDER / 'summary.json').read_text())
        scores = sorted(summary['daily_scores'], key=lambda row: row['mae'])
        ranked = [row['model'] for row in scores if row['model'] in MODELS]
    except (OSError, ValueError, KeyError, TypeError):
        return fallback
    return tuple(dict.fromkeys([*ranked, *fallback]))


def preferred_wind_model(root):
    """Offer the wind replay leader, with Ridge as the earlier study's fallback."""
    return ranked_wind_models(root)[0]


def load_wind_replay(root):
    folder = Path(root) / WIND_REPLAY_FOLDER
    summary = json.loads((folder / 'summary.json').read_text())
    source = folder / 'predictions.csv'
    if sha256(source.read_bytes()) != summary['outputs'][source.name]:
        raise ValueError('Wind prediction checksum differs from the replay record.')
    return summary, pd.read_csv(source, parse_dates=['delivery_date'])


def saved_wind_forecasts(root, delivery_date, model):
    """Return a saved wind model forecast and its paired simple benchmark."""
    from src.training_lab import delivery_day

    summary, predictions = load_wind_replay(root)
    day = delivery_day(delivery_date)
    if model not in MODELS:
        raise ValueError('Choose a saved wind model.')
    rows = predictions.loc[predictions.delivery_date.eq(day)].set_index('model')
    if model not in rows.index:
        raise ValueError(f'No saved wind forecast for {day.date()} and {WIND_MODEL_NAMES[model]}.')
    record = rows.loc[model]
    simple = rows.loc[WIND_BASELINE]
    return {
        'model': model,
        'model_name': WIND_MODEL_NAMES[model],
        'delivery_date': day.strftime('%Y-%m-%d'),
        'prediction': float(record.prediction),
        'actual': float(record.actual) if pd.notna(record.actual) else None,
        'baseline_prediction': float(simple.prediction),
        'issued_at': record.issued_at,
        'feature_cutoff': record.feature_cutoff,
        'training_cutoff': record.training_cutoff,
        'last_training_label': record.last_training_label,
        'training_days': int(record.training_days),
        'evaluation': summary['evaluation'],
    }


def predict_wind_tomorrow(root, models, days, now=None):
    from src.live_forecast import forecast_clock

    if not models or any(model not in MODELS for model in models):
        raise ValueError('Choose at least one wind model.')
    stamp = now if now is not None else datetime.now(timezone.utc)
    day, _, _ = forecast_clock(stamp)
    _, cutoff = issuance_and_cutoff(day)
    root = Path(root)
    hourly = load_hours(root)
    stop = (cutoff.date() + timedelta(days=1)).isoformat()
    hourly = hourly.loc[hourly.index < local_midnight(stop)]
    if hourly.empty:
        raise ValueError('No cached market history precedes the wind forecast cutoff.')
    observed = capture_outcomes(hourly)
    if pd.isna(observed.actual.get(cutoff, np.nan)):
        last_usable = observed.actual.last_valid_index()
        if not isinstance(last_usable, pd.Timestamp) or (cutoff - last_usable).days > 90:
            raise ValueError('More than 90 days of wind history are missing. Update the market cache first.')
        start = (last_usable.date() + timedelta(days=1)).isoformat()
        workspace = root / 'data/processed/live_workspace'
        quality = run_pipeline(workspace, start, stop)
        if quality['source_errors']:
            raise ValueError('The recent CAISO feed could not supply all requested files.')
        recent, _ = checked_hourly(workspace, start, stop)
        hourly = pd.concat([hourly.loc[hourly.index < local_midnight(start)], recent])
        observed = capture_outcomes(hourly)
    if pd.isna(observed.actual.get(cutoff, np.nan)):
        raise ValueError(f'Wind capture on {cutoff.date()} is incomplete.')
    frame = features(observed.reindex(pd.date_range(observed.index.min(), day)))
    baseline = float(frame.loc[day, BASELINE_COLUMN])
    if not np.isfinite(baseline):
        raise ValueError('Simple forecast inputs are unavailable.')
    rows: list[tuple[str, float, int | None, str | None]] = []
    try:
        train = training_rows(frame, cutoff, days, WIND_XGB)
    except ValueError:
        rows = [(WIND_MODEL_NAMES[model], np.nan, 0, 'Fewer than 120 usable training days') for model in models]
    else:
        blocks = pack_wind_days(hourly, frame) if any(model in WIND_ADVANCED_MODELS for model in models) else None
        unavailable = None
        try:
            forecasts = fit_wind_models(train, frame.loc[[day]], models, blocks=blocks).iloc[0]
        except WindNeuralRuntimeError as exc:
            unavailable = str(exc)
            daily = [model for model in models if model not in WIND_ADVANCED_MODELS]
            forecasts = fit_wind_models(train, frame.loc[[day]], daily).iloc[0] if daily else pd.Series(dtype=float)
        for model in models:
            if model in forecasts:
                rows.append((WIND_MODEL_NAMES[model], float(forecasts.loc[model]), len(train), 'Ready'))
            else:
                rows.append((WIND_MODEL_NAMES[model], np.nan, len(train), unavailable))
    rows.append((BASELINE_NAME, baseline, None, 'Benchmark'))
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
