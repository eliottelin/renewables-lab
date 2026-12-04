"""Prospective next-day forecast; separate from immutable historical experiments."""
from datetime import datetime, timezone
import json
from pathlib import Path
from threading import RLock
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from src.caiso_pipeline import TZ, sha256

_LOCK = RLock()
VERSION = 'live-weather-xgb-v1'


def forecast_clock(now):
    now = pd.Timestamp(now)
    if now.tzinfo is None:
        raise ValueError('Forecast clock must have a timezone')
    local = now.tz_convert(TZ)
    day = local.normalize().tz_localize(None) + pd.DateOffset(days=1)
    cutoff = (local.normalize().tz_localize(None) + pd.Timedelta(hours=8)).tz_localize(TZ)
    return day, cutoff, now.tz_convert('UTC')


def prepare_daily(saved, updates, day, weather_by_day):
    """Mask outcomes before recomputing lag features on a complete date grid."""
    from src.forecasting_extended import features
    from src.forecasting_weather import DAILY_WX, WX
    cols = ['actual', 'actual_export_mwh', 'flat_price', 'actual_load_mw', 'actual_has_negative_prices']
    outcomes = saved.reindex(columns=cols).copy()
    if updates is not None and len(updates):
        outcomes = pd.concat([outcomes.loc[~outcomes.index.isin(updates.index)], updates.reindex(columns=cols)]).sort_index()
    outcomes = outcomes.reindex(pd.date_range(outcomes.index.min(), day))
    cutoff = day - pd.DateOffset(days=3)
    outcomes.loc[outcomes.index > cutoff, cols] = np.nan
    daily = features(outcomes)
    for col in DAILY_WX:
        daily[col] = saved[col].reindex(daily.index) if col in saved else np.nan
    for target_day, weather in weather_by_day.items():
        target_day = pd.Timestamp(target_day)
        for col in WX:
            for stat in ['mean', 'max']:
                daily.loc[target_day, f'fw_{col}_{stat}'] = getattr(weather[col], stat)() if weather[col].notna().all() else np.nan
        daily.loc[target_day, 'weather_share'] = weather.weather_available.mean()
    return daily


def fit_forecast(daily, day, baseline_name, use_weather=True):
    from src.forecasting_extended import ARCHIVED
    from src.forecasting_weather import DAILY_WX, make_model
    cutoff = day - pd.DateOffset(days=3)
    train = daily.loc[(daily.index >= max(pd.Timestamp('2025-01-01'), cutoff-pd.DateOffset(days=729))) & (daily.index <= cutoff) & daily.actual.notna()]
    if len(train) < 120:
        raise ValueError('Fewer than 120 eligible training days')
    if not pd.notna(daily.loc[cutoff, 'actual']):
        raise ValueError(f'Latest required actual target ({cutoff.date()}) is missing')
    if use_weather and daily.loc[day, 'weather_share'] != 1:
        raise ValueError('Tomorrow weather is incomplete or was published after 08:00 Pacific')
    baseline = float(daily.loc[day, f'baseline_{baseline_name}'])
    if not np.isfinite(baseline):
        raise ValueError('Simple forecast inputs are unavailable')
    cols = list(ARCHIVED + DAILY_WX) if use_weather else list(ARCHIVED)
    with threadpool_limits(limits=1):
        model = make_model('xgb').fit(train[cols].to_numpy(float), train.actual.to_numpy(float))
        prediction = float(model.predict(daily.loc[[day], cols].to_numpy(float))[0])
    if not np.isfinite(prediction):
        raise ValueError('Nonfinite forecast')
    return {'prediction': prediction, 'baseline_prediction': baseline, 'training_days': len(train),
            'actuals_through': cutoff.strftime('%Y-%m-%d'), 'last_training_label': train.index.max().strftime('%Y-%m-%d')}


def load_live_inputs(root, day, *, include_weather=True, include_hourly=False):
    """Acquire inputs through D−3 and validate the original weather run when requested."""
    from src.weather_artifacts import load_study
    from src.live_weather import weather_for_day
    from src.caiso_pipeline import run_pipeline
    from src.forecasting import daily_outcomes
    _, lock, _, manifest = load_study(root)
    from src.forecasting_weather import verify_lock
    verify_lock(root, lock)
    folder = root/'data/processed/m3_weather_v1'
    saved = pd.read_parquet(folder/'all_daily.parquet')
    workspace = root/'data/processed/live_workspace'
    workspace.mkdir(parents=True, exist_ok=True)
    weather_by_day = {}
    input_records = {'weather': [], 'grid': []}
    use_weather = False
    weather_errors = []
    if include_weather:
        weather, record, grid_files = weather_for_day(workspace, day)
        if weather is not None:
            weather_by_day[day] = weather
            use_weather = bool(weather.weather_available.eq(1).all())
        weather_errors = record['errors']
        input_records.update(weather=[record], grid=grid_files)
    cutoff = day-pd.DateOffset(days=3)
    start = saved.index.max()+pd.DateOffset(days=1)
    updates = None
    raw_updates = None
    if start <= cutoff:
        if (cutoff-start).days > 90:
            raise ValueError('Historical inputs need more than 90 days of backfill; update the live cache offline first')
        end = cutoff+pd.DateOffset(days=1)
        quality = run_pipeline(workspace, start.strftime('%Y-%m-%d'), end.strftime('%Y-%m-%d'))
        if quality['source_errors']:
            raise ValueError('Recent CAISO data download failed; retry after the source recovers')
        source_folder = workspace/'data/processed'/f'{start:%Y-%m-%d}_{end:%Y-%m-%d}'
        raw_updates = pd.read_parquet(source_folder/'hourly.parquet')
        updates = daily_outcomes(raw_updates)
        input_records['caiso'] = json.loads((source_folder/'manifest.json').read_text())
        for date in pd.date_range(start, cutoff) if use_weather else []:
            frame, record, historical_grid = weather_for_day(workspace, date)
            if frame is not None:
                weather_by_day[date] = frame
            input_records['weather'].append(record)
            if historical_grid and not input_records['grid']:
                input_records['grid'] = historical_grid
    daily = prepare_daily(saved, updates, day, weather_by_day)
    if include_hourly:
        from src.solar_model_use import prepare_hourly_tail

        archived = pd.read_parquet(folder/'all_hourly.parquet')
        archived = archived.loc[archived.delivery_date.lt(f'{day:%Y-%m-%d}')].copy()
        end_eligible = archived.delivery_date.le(f'{cutoff:%Y-%m-%d}')
        archived.loc[~end_eligible, ['actual_price', 'actual_solar']] = np.nan
        hourly = None
        if use_weather:
            raw = archived.loc[end_eligible, ['actual_price', 'actual_solar']].rename(
                columns={'actual_price': 'lmp_usd_per_mwh', 'actual_solar': 'solar_mwh_export'})
            if raw_updates is not None:
                raw = pd.concat([raw, raw_updates])
            new_rows = prepare_hourly_tail(raw, daily, min(start, day), day, weather_by_day)
            hourly = pd.concat([archived.loc[archived.index < new_rows.index.min()], new_rows])
        return daily, lock, manifest, use_weather, weather_errors, input_records, hourly
    return daily, lock, manifest, use_weather, weather_errors, input_records


def build_forecast(root, day, issue_cutoff, now):
    daily, lock, manifest, use_weather, weather_errors, input_records = load_live_inputs(root, day)
    result = fit_forecast(daily, day, lock['selected_baseline'], use_weather=use_weather)
    input_folder = root/'data/processed/live_forecasts'/f'{day:%Y-%m-%d}'/'runs'/now.strftime('%Y%m%dT%H%M%S%fZ')
    input_folder.mkdir(parents=True, exist_ok=True)
    daily.to_parquet(input_folder/'inputs.parquet')
    (input_folder/'sources.json').write_text(json.dumps(input_records, indent=2)+'\n')
    return {**result, 'status': 'ready', 'version': VERSION, 'delivery_date': day.strftime('%Y-%m-%d'),
            'generated_at_utc': now.isoformat(), 'completed_at_utc': datetime.now(timezone.utc).isoformat(),
            'weather_cutoff': issue_cutoff.isoformat(), 'model': 'daily_xgb_weather' if use_weather else 'daily_xgb_control',
            'weather_available': use_weather, 'weather_errors': weather_errors,
            'snapshot_folder': str(input_folder.relative_to(root)),
            'experiment_id': manifest['experiment_id'], 'refit': 'daily live fit using frozen hyperparameters',
            'inputs_sha256': sha256((input_folder/'inputs.parquet').read_bytes()),
            'sources_sha256': sha256((input_folder/'sources.json').read_bytes()),
            'service_sha256': sha256(Path(__file__).read_bytes()),
            'history_sha256': manifest['outputs']['all_daily.parquet']}


def get_live_forecast(root, now=None):
    """One saved forecast per Pacific delivery date; failures retry after 15 min."""
    root = Path(root)
    day, cutoff, now = forecast_clock(now if now is not None else datetime.now(timezone.utc))
    context = {'version': VERSION, 'delivery_date': day.strftime('%Y-%m-%d')}
    if now < cutoff.tz_convert('UTC'):
        return {**context, 'status': 'pending', 'message': 'Tomorrow forecast becomes available after 08:00 Pacific.'}
    folder = root/'data/processed/live_forecasts'/context['delivery_date']
    path = folder/'forecast.json'
    with _LOCK:
        if path.exists():
            cached = json.loads(path.read_text())
            if cached.get('version') == VERSION:
                for name, field in [('inputs.parquet', 'inputs_sha256'), ('sources.json', 'sources_sha256')]:
                    snapshot = root/cached.get('snapshot_folder', str(folder.relative_to(root)))
                    if sha256((snapshot/name).read_bytes()) != cached[field]:
                        raise ValueError('Saved live input checksum failed')
                age = (now-pd.Timestamp(cached.get('completed_at_utc', now))).total_seconds()
                if cached.get('weather_available', True) or 0 <= age < 900:
                    return cached
        failure = folder/'last_attempt.json'
        if failure.exists():
            cached = json.loads(failure.read_text())
            age = (now-pd.Timestamp(cached['attempted_at_utc'])).total_seconds()
            if 0 <= age < 900:
                return cached
        try:
            result = build_forecast(root, day, cutoff, now)
        except Exception as exc:
            result = {**context, 'status': 'unavailable', 'message': str(exc), 'attempted_at_utc': now.isoformat()}
        folder.mkdir(parents=True, exist_ok=True)
        target = path if result['status'] == 'ready' else failure
        temporary = target.with_suffix('.tmp')
        temporary.write_text(json.dumps(result, indent=2, allow_nan=False)+'\n');temporary.replace(target)
        if result['status']=='ready' and result.get('snapshot_folder'):
            (root/result['snapshot_folder']/'forecast.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
        return result
