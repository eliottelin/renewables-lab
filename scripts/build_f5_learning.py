"""Reproduce the learning checkpoints for the first October F5 refit."""

import argparse
from datetime import date, timedelta
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.f5_results import FOLDER, LIVE_MODEL, load_summary
from src.forecasting_extended import ARCHIVED
from src.forecasting_weather import DAILY_WX, fitting_window, make_model
from src.hourly_forecast_blocks import capture_output, pack_days, training_indices
from src.weather_artifacts import RUN, load_study

EXAMPLE_DATE = '2026-10-01'


def build(root: Path) -> dict:
    from src.neural_forecast import EPOCHS, fit_neural, torch

    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    _, lock, _, manifest = load_study(root)
    summary = load_summary(root)
    if summary['weather_experiment_id'] != manifest['experiment_id']:
        raise ValueError('The F5 report and the weather archive use different inputs')
    bundle = pd.read_parquet(root / FOLDER / 'daily_predictions.parquet')
    daily_saved = bundle.loc[bundle.model.eq(LIVE_MODEL)].set_index('delivery_date')
    cutoff_text = daily_saved.loc[EXAMPLE_DATE, 'training_cutoff']
    cutoff = date.fromisoformat(cutoff_text)
    days = daily_saved.index[daily_saved.training_cutoff.eq(cutoff_text)].sort_values()
    daily = pd.read_parquet(root / 'data/processed' / RUN / 'all_daily.parquet')
    hourly = pd.read_parquet(root / 'data/processed' / RUN / 'all_hourly.parquet')
    blocks = pack_days(hourly)
    train = training_indices(blocks, cutoff)
    test = blocks.dates.get_indexer(pd.to_datetime(days))
    base_column = f"baseline_{lock['selected_baseline']}"
    train_daily = daily.loc[blocks.dates[train]]
    test_daily = daily.loc[pd.to_datetime(days)]
    train_base = train_daily[base_column].to_numpy()
    test_base = test_daily[base_column].to_numpy()
    actual = test_daily.actual.to_numpy()
    if (test < 0).any() or not np.isfinite(actual).all():
        raise ValueError('Expected a complete archived week for the learning view')

    def metrics(step, fitted, forecast, target):
        return {'step': step, 'train_mae': float(np.mean(np.abs(fitted - target))),
                'replay_mae': float(np.mean(np.abs(forecast - actual))), 'forecast': forecast.tolist()}

    epochs = []

    def record_epoch(epoch, fitted, forecast):
        training_capture, _, _ = capture_output(fitted, blocks.valid_hours[train], blocks.known_night[train], train_base)
        replay_capture, _, _ = capture_output(forecast, blocks.valid_hours[test], blocks.known_night[test], test_base)
        epochs.append(metrics(epoch, training_capture, replay_capture, train_daily.actual.to_numpy()))

    xgb_train, _, _ = fitting_window(daily, hourly, cutoff + timedelta(days=3))
    columns = list(ARCHIVED + DAILY_WX)
    target = xgb_train.actual.to_numpy()
    with threadpool_limits(limits=1):
        fit_neural(blocks, train, test, on_epoch=record_epoch)
        xgb = make_model('xgb').fit(xgb_train[columns].to_numpy(float), target)
        prep, regressor = xgb[:-1], xgb[-1]
        train_x = prep.transform(xgb_train[columns].to_numpy(float))
        test_x = prep.transform(test_daily[columns].to_numpy(float))
        n_trees = regressor.get_booster().num_boosted_rounds()
        trees = [metrics(step, regressor.predict(train_x, iteration_range=(0, step)),
                         regressor.predict(test_x, iteration_range=(0, step)), target)
                 for step in sorted({1, 5, 10, *range(20, n_trees, 10), n_trees})]

    expected = bundle.pivot(index='delivery_date', columns='model', values='prediction').loc[days]
    np.testing.assert_allclose(epochs[EPOCHS - 1]['forecast'], expected['temporal_convolution'], atol=1e-7, rtol=0)
    np.testing.assert_allclose(trees[-1]['forecast'], expected[LIVE_MODEL], atol=1e-7, rtol=0)
    np.testing.assert_allclose((np.array(epochs[-1]['forecast']) + trees[-1]['forecast']) / 2,
                               expected['cnn_daily_blend'], atol=1e-7, rtol=0)
    return {
        'weather_experiment_id': manifest['experiment_id'], 'cutoff': cutoff.isoformat(),
        'dates': days.tolist(), 'actual': actual.tolist(), 'train_days': {'cnn': len(train), 'xgb': len(xgb_train)},
        'epochs': epochs, 'trees': trees,
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / FOLDER / 'learning_process.json')
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(build(ROOT), indent=2, allow_nan=False) + '\n')
    print(f'Reproduced the F5 forecast checkpoints in {args.output}')
