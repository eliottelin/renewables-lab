"""Reproduce the F5 matched next-day solar capture-price replay."""

import argparse
from datetime import date
from functools import partial
from importlib.metadata import version
import json
from pathlib import Path
import sys
from typing import Any

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.caiso_pipeline import sha256
from src.forecasting import issuance_and_cutoff, paired_bootstrap, score_table
from src.forecasting_weather import make_model
from src.f5_results import LABELS, LIVE_MODEL
from src.hourly_forecast_blocks import capture_output, delivery_hours, pack_days, training_indices
from src.weather_artifacts import RUN, load_study

START = '2026-01-01'
OCTOBER = '2026-10-01'
END = '2026-11-30'
BASELINE = 'latest_weekly_blend'
DAILY = LIVE_MODEL
HOURLY = 'hourly_xgb_matched'
NEURAL = 'temporal_convolution'
GRU = 'bidirectional_gru'
TRANSFORMER = 'hourly_transformer'
BLEND = 'cnn_daily_blend'
CNN_WEIGHT = .5


def replay(saved, blocks, neural_models):
    saved = saved.loc[saved.model.isin([DAILY, BASELINE]) & saved.delivery_date.between(START, END)].copy()
    daily_control = saved.loc[saved.model.eq(DAILY)].set_index('delivery_date').sort_index()
    baseline = saved.loc[saved.model.eq(BASELINE)].set_index('delivery_date').sort_index()
    expected = pd.date_range(START, END).strftime('%Y-%m-%d')
    if not daily_control.index.equals(expected) or not baseline.index.equals(expected):
        raise ValueError('Missing or duplicated daily comparison dates')
    if not daily_control.actual.equals(baseline.actual) or not np.isfinite(saved.prediction).all():
        raise ValueError('Saved forecasts must have common outcomes and finite predictions')
    if saved[['issued_at', 'feature_cutoff', 'training_cutoff']].isna().any().any():
        raise ValueError('Missing forecast issue or cutoff metadata')

    hourly_rows, daily_rows = [], []
    saved['n_train_hours'] = np.nan
    folds = daily_control.groupby('training_cutoff', sort=True)
    for i, (cutoff_date, fold) in enumerate(folds, start=1):
        cutoff = date.fromisoformat(str(cutoff_date))
        dates = pd.to_datetime(fold.index)
        for day, expected_issue, latest_label in zip(dates, fold.issued_at, fold.feature_cutoff):
            issue, max_cutoff = issuance_and_cutoff(day)
            if cutoff > max_cutoff.date() or issue != pd.Timestamp(expected_issue) or max_cutoff != pd.Timestamp(latest_label):
                raise ValueError(f'Saved forecast metadata disagree with the issued feature cutoff for {day.date()}')
        train = training_indices(blocks, cutoff)
        test = blocks.dates.get_indexer(dates)
        if (test < 0).any() or len(train) < 120:
            raise ValueError('A fold lacks test features or sufficient complete training days')
        train_hours = blocks.valid_hours[train]
        test_hours = blocks.valid_hours[test]
        matrices = {
            **{name: fit(blocks, train, test) for name, fit in neural_models.items()},
            HOURLY: np.zeros((len(test), test_hours.shape[1], 2), dtype=float),
        }
        train_x = blocks.inputs[train][train_hours]
        train_y = blocks.outcomes[train][train_hours]
        test_x = blocks.inputs[test][test_hours]
        for target in range(train_y.shape[1]):
            estimator = make_model('xgb').fit(train_x, train_y[:, target])
            matrices[HOURLY][..., target][test_hours] = estimator.predict(test_x)

        observed = blocks.outcomes[test]
        if fold.actual.notna().any():
            settled = fold.actual.notna().to_numpy()
            raw_capture, _, _ = capture_output(observed[settled], test_hours[settled],
                                              np.zeros_like(test_hours[settled]), np.full(settled.sum(), np.nan))
            np.testing.assert_allclose(raw_capture, fold.actual.to_numpy()[settled], rtol=1e-9, atol=1e-9)
        for model, values in matrices.items():
            prediction, adjusted, fallback = capture_output(
                values, test_hours, blocks.known_night[test], baseline.loc[fold.index, 'prediction'].to_numpy()
            )
            result = fold[['issued_at', 'actual', 'feature_cutoff', 'training_cutoff', 'weather_share', 'partition']].copy()
            result = result.assign(model=model, prediction=prediction, fallback=fallback, n_train=len(train),
                                   last_training_label=blocks.dates[train[-1]].date().isoformat(),
                                   n_train_hours=int(train_hours.sum()))
            daily_rows.append(result.reset_index())
            for j, delivery_date in enumerate(fold.index):
                mask = test_hours[j]
                hourly_rows.append(pd.DataFrame({
                    'delivery_date': delivery_date, 'interval_start_utc': delivery_hours(delivery_date), 'model': model,
                    'predicted_price': adjusted[j, mask, 0], 'predicted_solar_mwh': adjusted[j, mask, 1],
                    'actual_price': observed[j, mask, 0], 'actual_solar_mwh': observed[j, mask, 1],
                }))
        if i == 1 or i % 8 == 0 or i == folds.ngroups:
            print(f'Refit {i}/{folds.ngroups} · cutoff {cutoff} · {len(train)} complete training days', flush=True)

    metrics_columns = daily_rows[0].columns
    daily = pd.concat([saved[metrics_columns], *daily_rows], ignore_index=True)
    hourly = pd.concat(hourly_rows, ignore_index=True).sort_values(['interval_start_utc', 'model'])
    negative_dates = hourly.loc[hourly.actual_price.lt(0), 'delivery_date'].unique()
    daily['negative_price_hour'] = daily.delivery_date.isin(negative_dates)
    for model, frame in daily.groupby('model'):
        if not pd.Index(frame.delivery_date).equals(expected):
            raise ValueError(f'{model} lacks the complete matched set of delivery dates')
    return daily.sort_values(['delivery_date', 'model']), hourly


def add_blend(daily):
    cnn = daily.loc[daily.model.eq(NEURAL)].set_index('delivery_date')
    tree = daily.loc[daily.model.eq(DAILY)].set_index('delivery_date')
    blend = cnn.assign(model=BLEND, prediction=CNN_WEIGHT * cnn.prediction + (1 - CNN_WEIGHT) * tree.prediction)
    return pd.concat([daily, blend.reset_index()], ignore_index=True).sort_values(['delivery_date', 'model'])


def negative_capture_alerts(frame):
    """Score a screening rule that flags days forecast below $0/MWh."""
    actual_negative = frame.actual.lt(0)
    alert = frame.prediction.lt(0)
    return frame.assign(alert=alert, correct_alert=alert & actual_negative,
                        false_alert=alert & ~actual_negative, missed_day=~alert & actual_negative).groupby('model').agg(
        alerts=('alert', 'sum'), correct_alerts=('correct_alert', 'sum'),
        false_alerts=('false_alert', 'sum'), missed_days=('missed_day', 'sum'),
    ).reset_index().to_dict('records')


def summarize(daily, hourly) -> dict[str, Any]:
    scored = daily.loc[daily.actual.notna()]
    aligned_hours = hourly.loc[hourly.delivery_date.isin(scored.delivery_date)]
    if not np.isfinite(aligned_hours[['actual_price', 'actual_solar_mwh']]).all().all():
        raise ValueError('A scored delivery day lacks a complete set of hourly outcomes')
    report: dict[str, Any] = {'missing_actual_dates': sorted(daily.loc[daily.actual.isna(), 'delivery_date'].unique().tolist())}
    periods = {'jan_nov': scored, 'oct_nov': scored.loc[scored.delivery_date.ge(OCTOBER)]}
    report['periods'] = {}
    for name, frame in periods.items():
        results = score_table(frame).set_index('model')
        relevant_hours = aligned_hours.loc[aligned_hours.delivery_date.isin(frame.delivery_date)]
        price_error = (relevant_hours.predicted_price - relevant_hours.actual_price).abs()
        solar_error = (relevant_hours.predicted_solar_mwh - relevant_hours.actual_solar_mwh).abs()
        components = relevant_hours.assign(price_mae_usd_per_mwh=price_error, solar_mae_mwh=solar_error).groupby('model').agg(
            hours=('actual_price', 'size'), price_mae_usd_per_mwh=('price_mae_usd_per_mwh', 'mean'),
            solar_mae_mwh=('solar_mae_mwh', 'mean'),
        )
        report['periods'][name] = {
            'daily_scores': results.reset_index().to_dict('records'),
            'hourly_scores': components.reset_index().to_dict('records'),
            'neural_vs_daily_mae_reduction_pct': float((1 - results.loc[NEURAL, 'mae'] / results.loc[DAILY, 'mae']) * 100),
            'neural_vs_daily_bootstrap': paired_bootstrap(frame, DAILY, NEURAL),
            'neural_vs_hourly_bootstrap': paired_bootstrap(frame, HOURLY, NEURAL),
            'negative_price_hour_days': score_table(frame.loc[frame.negative_price_hour]).to_dict('records'),
            'negative_capture_days': score_table(frame.loc[frame.actual.lt(0)]).to_dict('records'),
            'negative_capture_alerts': negative_capture_alerts(frame),
        }
    monthly = score_table(scored.assign(month=scored.delivery_date.str[:7]), ('month', 'model'))
    report['monthly_scores'] = monthly.to_dict('records')
    month_mae = monthly.pivot(index='month', columns='model', values='mae').loc[['2026-10', '2026-11']]
    primary = report['periods']['jan_nov']
    report['gate'] = {
        'five_percent_mae_reduction': primary['neural_vs_daily_mae_reduction_pct'] >= 5,
        'bootstrap_lower_bound_positive': primary['neural_vs_daily_bootstrap']['ci95_low'] > 0,
        'lower_error_in_both_october_and_november': bool(month_mae[NEURAL].lt(month_mae[DAILY]).all()),
    }
    if BLEND in daily.model.values:
        ranked = score_table(scored).set_index('model').sort_values('mae')
        daily_mae = float(ranked.at[DAILY, 'mae'])
        comparison = []
        for rank, (model, mae) in enumerate(ranked.mae.items(), start=1):
            row = {'model': model, 'rank': rank, 'role': 'live default' if model == DAILY else 'replay'}
            if model != DAILY:
                reduction = float(100 * (1 - mae / daily_mae))
                paired = paired_bootstrap(scored, DAILY, model)
                wins_months = bool(month_mae[model].lt(month_mae[DAILY]).all())
                row.update(mae_reduction_pct=reduction, paired_vs_daily=paired, wins_both_recent_months=wins_months,
                           advance_to_holdout=reduction >= 5 and paired['ci95_low'] > 0 and wins_months)
            comparison.append(row)
        report['comparison'] = comparison
    report['fallback_days'] = daily.groupby('model').fallback.sum().to_dict()
    return report


def plot_results(path, report):
    order = [row['model'] for row in report['comparison']] if 'comparison' in report else [BASELINE, DAILY, HOURLY, NEURAL]
    palette = {BASELINE: '#91a0b3', DAILY: '#167b83', HOURLY: '#81b3b6', NEURAL: '#ba4c2a',
               GRU: '#7373a7', TRANSFORMER: '#527b66', BLEND: '#bd861f'}
    height = 2 + .4 * len(order) if 'comparison' in report else 3.5
    fig, axes = plt.subplots(1, 2, figsize=(10, height), layout='constrained', sharex=True, sharey=True)
    period_labels = {'jan_nov': 'January–November', 'oct_nov': 'October–November'}
    for ax, (period, results) in zip(axes, report['periods'].items()):
        scores = pd.DataFrame(results['daily_scores']).set_index('model')
        bars = ax.barh([LABELS[name] for name in order], scores.loc[order, 'mae'],
                       color=[palette[name] for name in order])
        ax.bar_label(bars, fmt='%.2f', padding=3, fontsize=9)
        ax.set(title=f'{period_labels[period]} · {scores.loc[DAILY, "n"]} scored days',
               xlabel='Mean absolute error ($/MWh)')
        ax.tick_params(axis='both', length=0)
        ax.spines[['top', 'left', 'right']].set_visible(False)
    axes[0].invert_yaxis()
    axes[0].set_xlim(0, max(row['mae'] for period in report['periods'].values() for row in period['daily_scores']) * 1.18)
    fig.suptitle('Next-day solar capture price · 2026 retrospective replay', weight='bold')
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--extended', action='store_true', help='Include GRU, Transformer and the fixed blend')
    parser.add_argument('--output', type=Path, help='Where to save the replay')
    args = parser.parse_args()
    output = args.output or ROOT/'data/processed'/('f5_models' if args.extended else 'f5_neural')
    try:
        from src.neural_forecast import (
            ATTENTION_HEADS, ATTENTION_MLP, BATCH_DAYS, CAPTURE_WEIGHT, DILATIONS, EPOCHS,
            GRU_HIDDEN_PER_DIRECTION, LEARNING_RATE, SEED, WEIGHT_DECAY, WIDTH, fit_neural, torch,
        )
    except ModuleNotFoundError as exc:
        if exc.name != 'torch':
            raise
        parser.error('F5 requires PyTorch. Install it with .venv/bin/python -m pip install torch==2.15.0')
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    tables, _, _, manifest = load_study(ROOT)
    blocks = pack_days(pd.read_parquet(ROOT/'data/processed'/RUN/'all_hourly.parquet'))
    candidates = {NEURAL: fit_neural}
    if args.extended:
        candidates.update({GRU: partial(fit_neural, architecture='gru'),
                           TRANSFORMER: partial(fit_neural, architecture='transformer')})
    with threadpool_limits(limits=1):
        daily, hourly = replay(tables['predictions'], blocks, candidates)
    if args.extended:
        daily = add_blend(daily)
    summary = summarize(daily, hourly)
    report = {
        'evaluation': 'Retrospective chronological replay of previously inspected dates',
        'weather_experiment_id': manifest['experiment_id'], 'torch_version': torch.__version__,
        'first_delivery_date': START, 'last_delivery_date': END, 'max_training_days': 730,
        'neural_parameters': {'channels': WIDTH, 'dilations': DILATIONS, 'epochs': EPOCHS, 'batch_days': BATCH_DAYS,
                              'learning_rate': LEARNING_RATE, 'weight_decay': WEIGHT_DECAY,
                              'daily_capture_loss_weight': CAPTURE_WEIGHT, 'seed': SEED},
        **summary,
    }
    output.mkdir(parents=True, exist_ok=True)
    if args.extended:
        report['models'] = {
            NEURAL: {'channels': WIDTH, 'kernel_size': 3, 'dilations': DILATIONS},
            GRU: {'layers': 1, 'hidden_per_direction': GRU_HIDDEN_PER_DIRECTION, 'bidirectional': True},
            TRANSFORMER: {'layers': 1, 'channels': WIDTH, 'attention_heads': ATTENTION_HEADS,
                          'feedforward_width': ATTENTION_MLP, 'dropout': 0.0},
            BLEND: {NEURAL: CNN_WEIGHT, DAILY: 1 - CNN_WEIGHT},
        }
        report['software'] = {name: version(name) for name in ['numpy', 'pandas', 'scikit-learn', 'xgboost', 'pyarrow']}
        report['source_sha256'] = {f'data/processed/{RUN}/{name}': manifest['outputs'][name]
                                   for name in ['all_hourly.parquet', 'predictions.csv']}
        daily.to_parquet(output/'daily_predictions.parquet', index=False)
        hourly.to_parquet(output/'hourly_predictions.parquet', index=False)
    else:
        daily.to_csv(output/'daily_predictions.csv', index=False)
        hourly.to_csv(output/'hourly_predictions.csv', index=False)
    plot_results(output/'forecast_errors.png', report)
    if args.extended:
        report['outputs'] = {name: sha256((output/name).read_bytes())
                             for name in ['daily_predictions.parquet', 'hourly_predictions.parquet', 'forecast_errors.png']}
    (output/'summary.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    for period, results in summary['periods'].items():
        print(period, pd.DataFrame(results['daily_scores']).to_string(index=False), sep='\n')
        print(results['neural_vs_daily_bootstrap'])
    print(f'Results: {output}')


if __name__ == '__main__':
    main()
