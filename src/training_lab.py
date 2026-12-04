"""Exploratory refits and chronological learning curves; never edit saved studies."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from src.caiso_pipeline import sha256
from src.solar_model_use import SOLAR_ADVANCED

MODEL_NAMES={'cnn_daily_blend':'CNN + daily XGBoost','temporal_convolution':'Temporal CNN',
             'daily_xgb_weather':'XGBoost + weather','daily_xgb_control':'XGBoost: past values',
             'daily_ridge_weather':'Ridge + weather','daily_ridge_control':'Ridge: past values','forest':'Random forest: past values'}
WINDOWS={'6 months':183,'1 year':365,'2 years':730,'All available':None}


def load_frame(root):
    from src.weather_artifacts import load_study
    from src.live_forecast import prepare_daily
    root=Path(root)
    _,_,_,weather_manifest=load_study(root)
    saved = pd.read_parquet(root / 'data/processed/m3_weather_v1/all_daily.parquet')
    snapshots = []
    for path in live_snapshot_manifests(root):
        item = json.loads(path.read_text())
        source = root / item['snapshot_folder'] / 'inputs.parquet'
        if sha256(source.read_bytes()) != item['inputs_sha256']:
            raise ValueError('Live training snapshot changed')
        snapshots.append(pd.read_parquet(source))
    for extra in snapshots:
        # Extend actual history only: never adopt synthetic future target rows.
        usable=extra.loc[extra.actual.notna()]
        usable=usable.loc[usable.index>saved.index.max()]
        if len(usable):saved=pd.concat([saved,usable]).sort_index()
    # Extend existing calendar grid, then recompute all causal lag features.
    last=saved.index.max()
    frame=prepare_daily(saved,None,last+pd.DateOffset(days=3),{})
    # Existing daily weather fields are exogenous forecasts checked by the study.
    return frame,weather_manifest['experiment_id']


def live_snapshot_manifests(root):
    folder = Path(root) / 'data/processed/live_forecasts'
    for day in sorted(folder.iterdir()) if folder.exists() else []:
        legacy = day / 'forecast.json'
        if legacy.exists():
            yield legacy
        latest = max(day.glob('guided/*/forecast.json'), default=None)
        if latest is not None:
            yield latest


def delivery_day(value) -> pd.Timestamp:
    day = pd.Timestamp(value)
    if not isinstance(day, pd.Timestamp) or day.tz is not None or day != day.normalize():
        raise ValueError('Choose a Pacific calendar date.')
    return day


def model_columns(model):
    from src.forecasting_extended import ARCHIVED
    from src.forecasting_weather import DAILY_WX
    if model not in MODEL_NAMES:raise ValueError('Unknown model')
    if model in SOLAR_ADVANCED:raise ValueError('Choose a daily model')
    return list(ARCHIVED+DAILY_WX) if model.endswith('_weather') else list(ARCHIVED)


def eligible_dates(frame,model):
    cols=model_columns(model);valid=frame.actual.notna()
    if model.endswith('_weather'):valid &= frame.weather_share.eq(1)
    available=[]
    for day in frame.index:
        cutoff=day-pd.DateOffset(days=3)
        if valid.loc[valid.index<=cutoff].sum()<120:continue
        if model.endswith('_weather') and not frame.loc[day,'weather_share']==1:continue
        if not np.isfinite(frame.loc[day,'baseline_latest_weekly_blend']):continue
        available.append(day)
    return pd.DatetimeIndex(available)


def training_rows(frame,cutoff,window,model):
    start=frame.index.min() if window is None else cutoff-pd.DateOffset(days=window-1)
    mask=(frame.index>=start)&(frame.index<=cutoff)&frame.actual.notna()
    if model.endswith('_weather'):mask &= frame.weather_share.eq(1)
    train=frame.loc[mask]
    if len(train)<120:raise ValueError('At least 120 observed training days are required in this window')
    return train


def fit_model(train,model):
    from src.forecasting_weather import make_model
    from src.forecasting_extended import estimator
    fitted=estimator({'family':'forest','depth':5}) if model=='forest' else make_model('ridge' if 'ridge' in model else 'xgb')
    cols=model_columns(model)
    fitted.fit(train[cols].to_numpy(float),train.actual.to_numpy(float))
    return fitted


def forecast(frame,day,model,window):
    day=delivery_day(day)
    if day not in eligible_dates(frame,model):raise ValueError('This date lacks eligible history or required weather')
    cutoff=day-pd.DateOffset(days=3);train=training_rows(frame,cutoff,window,model)
    with threadpool_limits(limits=1):
        fitted=fit_model(train,model);prediction=float(fitted.predict(frame.loc[[day],model_columns(model)].to_numpy(float))[0])
    history=frame.loc[(frame.index<=cutoff)&frame.actual.notna(),'actual']
    return {'model':model,'delivery_date':day.strftime('%Y-%m-%d'),'window':window,'training_start':train.index.min().strftime('%Y-%m-%d'),'training_end':train.index.max().strftime('%Y-%m-%d'),'n_train':len(train),'prediction':prediction,'baseline_prediction':float(frame.loc[day,'baseline_latest_weekly_blend']),'actual':float(frame.loc[day,'actual']),'history_dates':history.tail(90).index.strftime('%Y-%m-%d').tolist(),'history_values':history.tail(90).tolist()}


def learning_curve(frame,end,model,progress=None):
    """Fixed 28-day chronological validation; training stops 3 days before it."""
    end=delivery_day(end);start=end-pd.DateOffset(days=27);cutoff=start-pd.DateOffset(days=3)
    valid=frame.loc[(frame.index>=start)&(frame.index<=end)&frame.actual.notna()].copy()
    if model.endswith('_weather'):valid=valid.loc[valid.weather_share.eq(1)]
    valid=valid.loc[np.isfinite(valid.baseline_latest_weekly_blend)]
    if len(valid)<14:raise ValueError('Need at least 14 observed evaluation days in the selected 28-day period')
    cols=model_columns(model);rows=[];predictions=[];seen=set()
    with threadpool_limits(limits=1):
        for number,(label,window) in enumerate(WINDOWS.items(),1):
            try:train=training_rows(frame,cutoff,window,model)
            except ValueError:continue
            if len(train) in seen:continue
            seen.add(len(train));fitted=fit_model(train,model)
            trained=fitted.predict(train[cols].to_numpy(float));predicted=fitted.predict(valid[cols].to_numpy(float))
            rows.append({'history':label,'training_days':len(train),'training_start':train.index.min().strftime('%Y-%m-%d'),'training_end':train.index.max().strftime('%Y-%m-%d'),'training_mae':float(np.abs(trained-train.actual.to_numpy(float)).mean()),'validation_mae':float(np.abs(predicted-valid.actual.to_numpy(float)).mean()),'baseline_mae':float(np.abs(valid.baseline_latest_weekly_blend-valid.actual).mean()),'validation_days':len(valid)})
            predictions.extend({'delivery_date':date.strftime('%Y-%m-%d'),'history':label,'prediction':float(pred),'actual':float(actual),'baseline':float(base)} for date,pred,actual,base in zip(valid.index,predicted,valid.actual,valid.baseline_latest_weekly_blend))
            if progress:progress(number/len(WINDOWS),f'{label}: {len(train):,} training days')
    if not rows:raise ValueError('Not enough earlier training history for this evaluation window')
    return pd.DataFrame(rows),pd.DataFrame(predictions),{'evaluation_start':start.strftime('%Y-%m-%d'),'evaluation_end':end.strftime('%Y-%m-%d'),'training_cutoff':cutoff.strftime('%Y-%m-%d')}


MIN_TRAINING_DAYS = 120
BASELINE_COLUMN = 'baseline_latest_weekly_blend'
BASELINE_NAME = 'Simple forecast'


def needs_weather(models):
    for model in models:
        if model not in MODEL_NAMES:
            raise ValueError('Choose a supported model.')
    return any(model in SOLAR_ADVANCED or model.endswith('_weather') for model in models)


def common_training_history(frame, cutoff, models):
    """Use identical labels across the run, including when weather limits coverage."""
    history = frame.loc[(frame.index <= cutoff) & frame.actual.notna()]
    if needs_weather(models):
        return history.loc[history.weather_share.eq(1)]
    return history


def comparison_dates(frame, models):
    """Dates that can start a comparison, based on common history and observations."""
    weather = needs_weather(models)
    ready = frame.actual.notna() & np.isfinite(frame[BASELINE_COLUMN])
    if weather:
        ready &= frame.weather_share.eq(1)
    prior_count = frame.actual.notna()
    if weather:
        prior_count = prior_count & frame.weather_share.eq(1)
    eligible = prior_count.cumsum().shift(3, fill_value=0).ge(MIN_TRAINING_DAYS)
    return frame.index[ready & eligible]


def comparison_split(frame, start, end, models, days):
    if not models:
        raise ValueError('Select at least one model.')
    start, end = delivery_day(start), delivery_day(end)
    if start > end or start < frame.index.min() or end > frame.index.max():
        raise ValueError('Choose a date range within cached history.')
    cutoff = start - pd.DateOffset(days=3)
    history = common_training_history(frame, cutoff, models)
    train = history.loc[history.index >= cutoff - pd.DateOffset(days=days-1)]
    if len(train) < MIN_TRAINING_DAYS:
        raise ValueError('Choose enough calendar days to include at least 120 usable training days.')
    evaluation = frame.loc[start:end]
    usable = evaluation.actual.notna() & np.isfinite(evaluation[BASELINE_COLUMN])
    if needs_weather(models):
        usable &= evaluation.weather_share.eq(1)
    evaluation = evaluation.loc[usable]
    if evaluation.empty:
        raise ValueError('No dates in this range have observed prices and inputs for all selected models.')
    return train, evaluation


def compare_range(frame, start, end, models, days, progress=None, *, root=None, technology='Solar'):
    split_models = models if technology == 'Solar' else ('daily_xgb_control',)
    train, evaluation = comparison_split(frame, start, end, split_models, days)
    if technology == 'Wind':
        from src.wind_forecast import wind_fit_range

        return wind_fit_range(root, train, evaluation, models)
    predictions = pd.DataFrame({
        'Observed': evaluation.actual,
        BASELINE_NAME: evaluation[BASELINE_COLUMN],
    })
    with threadpool_limits(limits=1):
        series = {}

        def predict_daily(model):
            if model not in series:
                columns = model_columns(model)
                series[model] = fit_model(train, model).predict(evaluation[columns].to_numpy(float))
            return series[model]

        if any(model in SOLAR_ADVANCED for model in models):
            from src.solar_model_use import fit_solar_cnn
            from src.weather_artifacts import load_study

            if root is None:
                raise ValueError('The hourly solar models need the validated weather archive.')
            load_study(root)
            hourly = pd.read_parquet(Path(root) / 'data/processed/m3_weather_v1/all_hourly.parquet')
            series['temporal_convolution'], _, _, _ = fit_solar_cnn(hourly, train, evaluation)
            if 'cnn_daily_blend' in models:
                series['cnn_daily_blend'] = (series['temporal_convolution'] + predict_daily('daily_xgb_weather')) / 2
        for index, model in enumerate(models, 1):
            predictions[MODEL_NAMES[model]] = predict_daily(model)
            if progress:
                progress(index / len(models), MODEL_NAMES[model])
    errors = predictions.drop(columns='Observed').sub(predictions['Observed'], axis=0)
    scores = pd.DataFrame({
        'MAE ($/MWh)': errors.abs().mean(),
        'RMSE ($/MWh)': errors.pow(2).mean().pow(.5),
    }).sort_values('MAE ($/MWh)')
    return predictions, scores


def compare_training_sizes(frame, start, end, models, days, maximum, progress=None, *, root=None, technology='Solar'):
    """Repeat the same date split at several calendar windows near the chosen size."""
    cutoff = delivery_day(start) - pd.DateOffset(days=3)
    split_models = models if technology == 'Solar' else ('daily_xgb_control',)
    history = common_training_history(frame, cutoff, split_models)
    minimum = (cutoff - history.index[-MIN_TRAINING_DAYS]).days + 1
    windows = sorted({minimum, (minimum + days)//2, days, min(maximum, days + max(30, days//2))})
    rows = []
    for index, window in enumerate(windows, 1):
        train, _ = comparison_split(frame, start, end, split_models, window)
        if not rows or len(train) != rows[-1]['Observed training days']:
            _, scores = compare_range(frame, start, end, models, window, root=root, technology=technology)
            for name, score in scores['MAE ($/MWh)'].items():
                rows.append({'Model': name, 'Observed training days': len(train),
                             'Calendar days': window, 'MAE ($/MWh)': float(score)})
        if progress:
            progress(index / len(windows), f'{window} calendar days')
    return pd.DataFrame(rows)


def predict_tomorrow(root, models, days, *, now=None, load_inputs=None):
    from datetime import datetime, timezone
    from src.live_forecast import forecast_clock, load_live_inputs

    if not models:
        raise ValueError('Select at least one model.')
    day, cutoff, timestamp = forecast_clock(now or datetime.now(timezone.utc))
    requested_weather = needs_weather(models)
    advanced = any(model in SOLAR_ADVANCED for model in models)
    weather_due = timestamp >= cutoff
    acquire = load_inputs or load_live_inputs
    root = Path(root).resolve()
    args = {'include_weather': requested_weather and weather_due}
    if advanced:
        args['include_hourly'] = True
    frame, _, manifest, weather_ready, weather_errors, sources, *extra = acquire(root, day, **args)
    hourly = extra[0] if extra else None
    weather_ready = weather_ready and weather_due
    weather_records = sources.get('weather', [])
    current_weather = weather_records[0] if weather_records else {}
    weather_source = current_weather.get('source')
    run_time = current_weather.get('run_utc')
    weather_run = f"{pd.Timestamp(run_time):%H} UTC" if run_time else 'issued run'
    history_end = day - pd.DateOffset(days=3)
    if not pd.notna(frame.loc[history_end, 'actual']):
        raise ValueError(f'Actual history through {history_end.date()} is unavailable.')
    baseline = float(frame.loc[day, BASELINE_COLUMN])
    if not np.isfinite(baseline):
        raise ValueError('Simple forecast inputs are unavailable.')
    rows = []
    with threadpool_limits(limits=1):
        daily_fits = {}
        advanced_values = {}
        advanced_error = None
        curves = None

        def predict_daily(model):
            if model not in daily_fits:
                train = training_rows(frame, history_end, days, model)
                columns = model_columns(model)
                value = float(fit_model(train, model).predict(frame.loc[[day], columns].to_numpy(float))[0])
                daily_fits[model] = (value, len(train))
            return daily_fits[model]

        if advanced and weather_ready:
            try:
                from src.solar_model_use import fit_solar_cnn

                if hourly is None:
                    raise ValueError('Hourly forecast inputs are unavailable.')
                train = training_rows(frame, history_end, days, 'daily_xgb_weather')
                capture, curves, fallback, count = fit_solar_cnn(hourly, train, frame.loc[[day]])
                if fallback[0]:
                    raise ValueError('The CNN forecast no solar exports.')
                advanced_values['temporal_convolution'] = (float(capture[0]), count)
                if 'cnn_daily_blend' in models:
                    tree_value, _ = predict_daily('daily_xgb_weather')
                    advanced_values['cnn_daily_blend'] = ((float(capture[0]) + tree_value) / 2, count)
            except (ImportError, ValueError, RuntimeError, OSError) as exc:
                advanced_error = str(exc)
        running_models = list(models)
        fallbacks = set()
        if advanced and (not weather_ready or advanced_error):
            other = 'daily_xgb_weather' if weather_ready else 'daily_xgb_control'
            if other not in running_models:
                running_models.append(other)
                fallbacks.add(other)
        for model in running_models:
            name = MODEL_NAMES[model]
            if needs_weather((model,)) and not weather_ready:
                status = 'Eligible HRRR run unavailable from both feeds' if weather_due else 'Weather check starts at 08:00 Pacific'
                rows.append({'Model': name, 'Forecast ($/MWh)': np.nan, 'Training days': None, 'Status': status})
                continue
            try:
                if model in SOLAR_ADVANCED and model not in advanced_values:
                    raise ValueError(advanced_error or 'Hourly solar forecast is unavailable.')
                value, count = advanced_values[model] if model in SOLAR_ADVANCED else predict_daily(model)
            except ValueError as exc:
                rows.append({'Model': name, 'Forecast ($/MWh)': np.nan, 'Training days': None,
                             'Status': str(exc)})
                continue
            status = f'{weather_source} · {weather_run}' if model.endswith('_weather') and weather_source else 'Ready'
            if model in SOLAR_ADVANCED:
                status = 'Experimental · issued HRRR weather'
            if model in fallbacks:
                status = f'Fallback · {status}'
            rows.append({'Model': name, 'Forecast ($/MWh)': float(value),
                         'Training days': count, 'Status': status})
    rows.append({'Model': BASELINE_NAME, 'Forecast ($/MWh)': baseline, 'Training days': None, 'Status': 'Benchmark'})
    completed = datetime.now(timezone.utc)
    result = pd.DataFrame(rows)
    folder = root / 'data/processed/live_forecasts' / str(day.date()) / 'guided' / completed.strftime('%Y%m%dT%H%M%S%fZ')
    folder.mkdir(parents=True, exist_ok=False)
    inputs = folder / 'inputs.parquet'
    frame.to_parquet(inputs)
    forecasts = result.to_json(orient='records')
    assert forecasts is not None
    metadata = {
        'delivery_date': str(day.date()), 'generated_at': completed.isoformat(),
        'started_at': timestamp.isoformat(), 'weather_cutoff': cutoff.isoformat(),
        'history_through': str(history_end.date()), 'training_window_days': days,
        'models': list(models), 'forecasts': json.loads(forecasts),
        'snapshot_folder': str(folder.relative_to(root)), 'inputs_sha256': sha256(inputs.read_bytes()),
        'historical_experiment': manifest['experiment_id'], 'weather_errors': weather_errors,
        'sources': sources,
    }
    if curves is not None and advanced_values and hourly is not None:
        hourly_path = folder / 'hourly_inputs.parquet'
        hourly.to_parquet(hourly_path)
        from src.hourly_forecast_blocks import delivery_hours

        grid = delivery_hours(str(day.date()))
        cnn_hourly = pd.DataFrame(curves[0, :len(grid)], index=grid, columns=pd.Index(['price_usd_mwh', 'solar_mwh']))
        forecast_path = folder / 'cnn_hourly_forecast.parquet'
        cnn_hourly.to_parquet(forecast_path)
        metadata['hourly_inputs_sha256'] = sha256(hourly_path.read_bytes())
        metadata['cnn_hourly_forecast_sha256'] = sha256(forecast_path.read_bytes())
    temporary = folder / 'forecast.tmp'
    temporary.write_text(json.dumps(metadata, indent=2, allow_nan=False) + '\n')
    temporary.replace(folder / 'forecast.json')
    return day.date(), history_end.date(), completed, result
