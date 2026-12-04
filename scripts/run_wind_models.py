"""Reproduce the F5 next-day wind capture-price model comparison."""

import argparse
from datetime import date, timedelta
from importlib.metadata import version
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.caiso_pipeline import local_midnight, sha256
from src.forecasting import issuance_and_cutoff, paired_bootstrap, score_table
from src.forecasting_extended import features
from src.training_lab import BASELINE_COLUMN, training_rows
from src.wind_forecast import (
    MODELS, WIND_BASELINE, WIND_BLEND, WIND_CNN, WIND_REPLAY_FOLDER, WIND_RIDGE, WIND_XGB,
    capture_outcomes, fit_wind_models, load_hours, pack_wind_days,
)

START = '2026-01-01'
END = '2026-11-30'
HISTORY_DAYS = 730
REFIT_DAYS = 7


def replay(hourly):
    daily = features(capture_outcomes(hourly)).loc[:END]
    blocks = pack_wind_days(hourly, daily)
    dates = pd.date_range(START, END)
    if not dates.isin(daily.index).all():
        raise ValueError('Cached daily wind coverage must span the full January–November replay.')
    folds = []
    for start in range(0, len(dates), REFIT_DAYS):
        week = dates[start:start + REFIT_DAYS]
        _, cutoff = issuance_and_cutoff(week[0])
        train = training_rows(daily, cutoff, HISTORY_DAYS, WIND_XGB)
        evaluation = daily.loc[week]
        predictions = fit_wind_models(train, evaluation, MODELS, blocks=blocks)
        if not np.isfinite(evaluation[BASELINE_COLUMN]).all():
            raise ValueError('The simple wind forecast must exist for every replay date.')
        predictions[WIND_BASELINE] = evaluation[BASELINE_COLUMN]
        predictions['delivery_date'] = week
        predictions['actual'] = evaluation.actual
        predictions['issued_at'] = [issuance_and_cutoff(day)[0].isoformat() for day in week]
        predictions['feature_cutoff'] = [issuance_and_cutoff(day)[1] for day in week]
        predictions['training_cutoff'] = cutoff
        predictions['last_training_label'] = train.index.max()
        predictions['training_days'] = len(train)
        folds.append(predictions)
        number = len(folds)
        if number == 1 or number % 8 == 0 or start + REFIT_DAYS >= len(dates):
            print(f'Refit {number} · cutoff {cutoff.date()} · {len(train)} training days', flush=True)
    return pd.concat(folds, ignore_index=True).melt(
        id_vars=['delivery_date', 'issued_at', 'feature_cutoff', 'training_cutoff', 'last_training_label',
                 'training_days', 'actual'],
        value_vars=[WIND_BASELINE, *MODELS], var_name='model', value_name='prediction',
    ).sort_values(['delivery_date', 'model'], ignore_index=True)


def summarize(predictions):
    scores = score_table(predictions).sort_values('mae')
    cutoff_comparison = predictions.loc[predictions.delivery_date >= '2026-10-01']
    monthly = score_table(predictions.assign(month=predictions.delivery_date.dt.strftime('%Y-%m')), ('month', 'model'))
    missing = predictions.loc[predictions.actual.isna(), 'delivery_date'].unique()
    return {
        'first_delivery_date': START,
        'last_delivery_date': END,
        'missing_actual_dates': sorted(pd.DatetimeIndex(missing).strftime('%Y-%m-%d').tolist()),
        'preferred_model': scores.loc[scores.model.ne(WIND_BASELINE), 'model'].iloc[0],
        'daily_scores': scores.to_dict('records'),
        'oct_nov_scores': score_table(cutoff_comparison).sort_values('mae').to_dict('records'),
        'monthly_scores': monthly.to_dict('records'),
        'paired_vs_simple': {
            model: paired_bootstrap(predictions, WIND_BASELINE, model) for model in MODELS
        },
        'paired_vs_ridge': {
            model: paired_bootstrap(predictions, WIND_RIDGE, model) for model in (WIND_CNN, WIND_BLEND)
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / WIND_REPLAY_FOLDER)
    args = parser.parse_args()
    try:
        from src.neural_forecast import (
            BATCH_DAYS, CAPTURE_WEIGHT, DILATIONS, EPOCHS, LEARNING_RATE, SEED, WEIGHT_DECAY, WIDTH, torch,
        )
    except ModuleNotFoundError as exc:
        if exc.name != 'torch':
            raise
        parser.error('Install PyTorch to reproduce the wind CNN replay.')
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    hourly = load_hours(ROOT)
    stop = local_midnight((date.fromisoformat(END) + timedelta(days=1)).isoformat())
    hourly = hourly.loc[hourly.index < stop]
    predictions = replay(hourly)
    report = {
        'evaluation': 'Retrospective wind capture replay on previously inspected market dates',
        'issuance': '08:00 Pacific D−1',
        'label_cutoff_days': 3,
        'archived_vintages': 'Original label publication and revisions are unverified.',
        'refit_every_days': REFIT_DAYS,
        'refits': int(predictions.training_cutoff.nunique()),
        'max_training_days': HISTORY_DAYS,
        'nn_parameters': {
            'width': WIDTH, 'dilations': DILATIONS, 'epochs': EPOCHS, 'batch_days': BATCH_DAYS,
            'learning_rate': LEARNING_RATE, 'weight_decay': WEIGHT_DECAY, 'seed': SEED,
            'daily_capture_loss_weight': CAPTURE_WEIGHT, 'wind_night_clamp': False,
        },
        'blend_weights': {WIND_CNN: 0.5, WIND_XGB: 0.5},
        'software': {package: version(package) for package in ('torch', 'numpy', 'pandas', 'scikit-learn', 'xgboost')},
        'market_input_sha256': sha256(pd.util.hash_pandas_object(hourly[[
            'lmp_usd_per_mwh', 'wind_mwh_export', 'wind_mwh_import', 'wind_mwh_signed',
        ]]).to_numpy().tobytes()),
        **summarize(predictions),
    }
    args.output.mkdir(parents=True, exist_ok=True)
    output = args.output / 'predictions.csv'
    predictions.to_csv(output, index=False)
    report['outputs'] = {output.name: sha256(output.read_bytes())}
    (args.output / 'summary.json').write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    print(pd.DataFrame(report['daily_scores']).to_string(index=False))
    print(f'Results saved in {args.output}')


if __name__ == '__main__':
    main()
