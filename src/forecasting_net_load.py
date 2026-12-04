"""Matched comparison of next-day capture forecasts with and without CAISO net load."""

from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from src.caiso_pipeline import expected_index, sha256
from src.forecasting import issuance_and_cutoff, score_table
from src.forecasting_extended import ARCHIVED
from src.forecasting_weather import make_model
from src.net_load_inputs import cutoff_status

NET_LOAD_FEATURES = ('net_load_mean_mw', 'net_load_min_mw', 'solar_weighted_net_load_mw')
BASELINE = 'latest_weekly_blend'
MIN_TRAINING_DAYS = 120
MIN_EVALUATION_DAYS = 30
MAX_HISTORY_DAYS = 730


def load_net_load_features(root: Path) -> tuple[pd.DataFrame, dict]:
    """Select the latest complete, timely capture for each Pacific delivery date."""
    audits = sorted((root / 'data/processed/net_load_audit').glob('*/2DA/*/audit.json'))
    latest = {}
    for path in audits:
        audit = json.loads(path.read_text())
        delivery = date.fromisoformat(path.parents[2].name)
        sources = audit['sources']
        if (audit['status'] != 'eligible' or audit['delivery_date'] != delivery.isoformat()
                or audit['demand_market'] != '2DA'
                or {source['report'] for source in sources} != {'SLD_FCST', 'SLD_REN_FCST'}
                or cutoff_status(delivery, sources) != 'eligible'):
            continue
        received = max(datetime.fromisoformat(source['retrieved_at_utc']).astimezone(timezone.utc) for source in sources)
        if delivery not in latest or received >= latest[delivery][0]:
            latest[delivery] = received, path, audit

    rows = []
    for delivery, (received, path, audit) in sorted(latest.items()):
        hourly_path = path.with_name('hourly.parquet')
        if (audit['hourly_file'] != hourly_path.relative_to(root).as_posix()
                or sha256(hourly_path.read_bytes()) != audit['hourly_sha256']):
            raise ValueError(f'Net-load audit checksum or file reference mismatch: {path}')
        hourly = pd.read_parquet(hourly_path)
        index = expected_index(delivery.isoformat(), (delivery + timedelta(days=1)).isoformat(), 'h')
        if not hourly.index.equals(index):
            raise ValueError(f'Net-load capture does not cover the full UTC delivery grid: {path}')
        net_load = hourly.net_load_forecast_mw.to_numpy(dtype=float)
        solar = hourly.solar_forecast_mw.to_numpy(dtype=float)
        if not np.isfinite(net_load).all() or not np.isfinite(solar).all() or (solar < 0).any():
            raise ValueError(f'Invalid forecast MW in {path}')
        if solar.sum() == 0:
            continue
        rows.append({
            'delivery_date': pd.Timestamp(delivery), 'net_load_mean_mw': float(net_load.mean()),
            'net_load_min_mw': float(net_load.min()),
            'solar_weighted_net_load_mw': float(np.average(net_load, weights=solar)),
            'audit_file': path.relative_to(root).as_posix(), 'received_at_utc': received.isoformat(),
        })
    columns = ['delivery_date', *NET_LOAD_FEATURES, 'audit_file', 'received_at_utc']
    frame = pd.DataFrame(rows, columns=pd.Index(columns)).set_index('delivery_date')
    return frame, {
        'cached_audits': len(audits), 'verified_forecast_days': len(latest),
        'forecast_days_with_features': len(frame),
        'verified_delivery_dates': [day.isoformat() for day in sorted(latest)],
    }


def run_matched_backtest(daily: pd.DataFrame, net_load: pd.DataFrame) -> dict:
    """Fit the two fixed models on the same lag-eligible labels at each forecast origin."""
    matched = daily.join(net_load, how='inner').sort_index()
    complete_forecasts = np.isfinite(matched[list(NET_LOAD_FEATURES)].to_numpy(dtype=float)).all(axis=1)
    matched = matched.loc[np.isfinite(matched.actual) & complete_forecasts]
    windows = []
    for day in matched.index:
        issue, cutoff = issuance_and_cutoff(day)
        start = cutoff - pd.DateOffset(days=MAX_HISTORY_DAYS - 1)
        training = matched.loc[start:cutoff]
        if len(training) >= MIN_TRAINING_DAYS and np.isfinite(matched.at[day, f'baseline_{BASELINE}']):
            windows.append((day, issue, cutoff, training))

    report = {
        'status': 'insufficient_data',
        'coverage': {'matched_outcome_days': len(matched), 'eligible_evaluation_days': len(windows),
                     'min_training_days': MIN_TRAINING_DAYS, 'min_evaluation_days': MIN_EVALUATION_DAYS},
        'scores': [], 'low_net_load_scores': [], 'predictions': [],
    }
    if len(windows) < MIN_EVALUATION_DAYS:
        return report

    rows = []
    with threadpool_limits(limits=1):
        for day, issue, cutoff, training in windows:
            target = matched.loc[[day]]
            threshold = float(training.solar_weighted_net_load_mw.quantile(.25))
            expected_net_load = float(target.solar_weighted_net_load_mw.iloc[0])
            forecasts = {BASELINE: float(target[f'baseline_{BASELINE}'].iloc[0])}
            for name, predictors in (('xgboost_control', ARCHIVED), ('xgboost_net_load', ARCHIVED + NET_LOAD_FEATURES)):
                columns = list(predictors)
                model = make_model('xgb').fit(training[columns].to_numpy(float), training.actual.to_numpy(float))
                forecasts[name] = float(model.predict(target[columns].to_numpy(float))[0])
            if not np.isfinite(list(forecasts.values())).all():
                raise ValueError(f'Nonfinite capture forecast on {day.date()}')
            for model, forecast in forecasts.items():
                rows.append({
                    'delivery_date': day.date().isoformat(), 'issued_at': issue.isoformat(), 'model': model,
                    'training_cutoff': cutoff.date().isoformat(), 'last_training_label': training.index[-1].date().isoformat(),
                    'n_train': len(training), 'prediction': forecast, 'actual': float(target.actual.iloc[0]),
                    'solar_weighted_net_load_mw': expected_net_load, 'low_net_load': expected_net_load <= threshold,
                    'low_net_load_threshold_mw': threshold, 'audit_file': target.audit_file.iloc[0],
                })
    predictions = pd.DataFrame(rows)
    return {**report, 'status': 'scored', 'predictions': rows,
            'scores': score_table(predictions).to_dict('records'),
            'low_net_load_scores': score_table(predictions.loc[predictions.low_net_load]).to_dict('records')}
