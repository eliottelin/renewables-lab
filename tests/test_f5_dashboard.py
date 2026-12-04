"""Exercise the F5 saved forecast routes with a small replay bundle."""

import json
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pytest

pytest.importorskip('streamlit')
from streamlit.testing.v1 import AppTest

from src import f5_results


ROOT = Path(__file__).resolve().parents[1]
MODELS = (
    'cnn_daily_blend', 'daily_xgb_weather', 'temporal_convolution', 'bidirectional_gru',
    'hourly_transformer', 'hourly_xgb_matched', 'latest_weekly_blend',
)


@pytest.fixture
def replay_bundle(tmp_path, monkeypatch):
    monkeypatch.setattr(f5_results, 'FOLDER', tmp_path)
    days = {'2026-01-04': 2.0, '2026-10-03': -4.0, '2026-11-01': None}
    daily = pd.DataFrame([
        {'delivery_date': day, 'model': model, 'actual': actual, 'prediction': 5.0 + i,
         'negative_price_hour': day == '2026-10-03'}
        for day, actual in days.items() for i, model in enumerate(MODELS)
    ])
    daily.to_parquet(tmp_path / 'daily_predictions.parquet', index=False)
    times = pd.date_range('2026-11-01 07:00', periods=25, freq='h', tz='UTC')
    hourly = pd.DataFrame([
        {'delivery_date': '2026-11-01', 'model': model, 'interval_start_utc': time,
         'actual_price': -2.0, 'predicted_price': -1.0, 'actual_solar_mwh': None if time == times[1] else 0.0,
         'predicted_solar_mwh': 1.0}
        for model in MODELS[2:6] for time in times
    ])
    hourly.to_parquet(tmp_path / 'hourly_predictions.parquet', index=False)
    full_scores = [dict(model=model, n=2, mae=5 + i, rmse=6 + i, bias=5 + i)
                   for i, model in enumerate(MODELS)]
    recent_scores = [dict(row, n=1, mae=14 - i) for i, row in enumerate(full_scores)]
    summary = {
        'comparison': [dict(model=model, rank=i, role='live default' if i == 2 else 'replay')
                       for i, model in enumerate(MODELS, 1)],
        'periods': {'jan_nov': {'daily_scores': full_scores, 'negative_price_hour_days': recent_scores},
                    'oct_nov': {'daily_scores': recent_scores}},
        'monthly_scores': [dict(row, month='2026-10') for row in recent_scores],
    }
    (tmp_path / 'summary.json').write_text(json.dumps(summary))
    return tmp_path


def forecast_results():
    app = AppTest.from_file(str(ROOT / 'app.py'))
    app.session_state['dashboard_view'] = 'Forecast results'
    app.run()
    assert not app.exception
    return app


def chart_data(app, prefix):
    chart = next(item for item in app.get('vega_lite_chart') if item.proto.alt.startswith(prefix))
    spec = json.loads(chart.proto.spec)
    dataset = next(data for data in chart.proto.datasets if data.name == spec['data']['name'])
    return spec, pa.ipc.open_stream(dataset.data.data).read_all().to_pandas()


def test_replay_defaults_to_ranked_models_and_updates_both_charts(replay_bundle):
    app = forecast_results()
    score, rows = chart_data(app, 'Mean absolute error')
    rank = score['layer'][0]['encoding']['y']['sort']
    assert rank[:3] == ['1. CNN + daily XGBoost', '2. Daily weather XGBoost · live benchmark', '3. Temporal CNN']
    assert len(rank) == 7
    assert rows.iloc[0]['mae'] == 5
    daily_lines = app.multiselect(key='f5_daily_lines')
    assert daily_lines.value == ['observed', 'cnn_daily_blend', 'daily_xgb_weather']
    _, rows = chart_data(app, 'Observed and forecast daily')
    assert rows['series'].nunique() == 3
    assert rows['time'].nunique() == 2
    assert rows['value'].min() == -4

    daily_lines.set_value(['observed', 'hourly_transformer']).run()
    app.selectbox(key='f5_period').set_value('oct_nov').run()
    assert not app.exception
    score, rows = chart_data(app, 'Mean absolute error')
    assert score['layer'][0]['encoding']['y']['sort'] == rank
    assert rows.iloc[0]['mae'] == 14
    _, rows = chart_data(app, 'Observed and forecast daily')
    assert set(rows['series']) == {'Observed', 'Hourly Transformer'}
    assert rows['time'].nunique() == 1


def test_hourly_replay_uses_distinct_utc_hours_and_excludes_daily_models(replay_bundle):
    app = forecast_results()
    app.checkbox(key='f5_show_hourly').check().run()
    app.selectbox(key='f5_hourly_day').select('2026-11-01').run()
    assert not app.exception
    options = app.multiselect(key='f5_hourly_lines').options
    assert set(options) == {'Observed', 'Temporal CNN', 'Bidirectional GRU',
                            'Hourly Transformer', 'Hourly weather XGBoost'}
    _, prices = chart_data(app, 'Hourly SP15 prices')
    _, exports = chart_data(app, 'Hourly solar exports')
    assert prices['time'].nunique() == exports['time'].nunique() == 25
    assert {'01:00 PDT', '01:00 PST'} <= set(prices['pacific_hour'])
    assert prices['value'].min() == -2
    assert exports.loc[exports['series'].eq('Observed'), 'value'].isna().sum() == 1


def test_corrupt_replay_bundle_keeps_weather_study_reachable(replay_bundle):
    (replay_bundle / 'summary.json').write_text('{')
    app = forecast_results()
    assert app.error
    app.session_state['solar_results_view'] = 'weather'
    app.run()
    assert not app.exception
    assert not app.get('vega_lite_chart')


def test_blend_training_checkpoints_update_the_combined_forecast(replay_bundle):
    def checkpoints(steps, forecasts):
        return [dict(step=step, train_mae=2.0, replay_mae=3.0, forecast=[value])
                for step, value in zip(steps, forecasts)]

    trace = {'dates': ['2026-10-03'], 'actual': [4.0], 'cutoff': '2026-09-28',
             'train_days': {'cnn': 20, 'xgb': 21},
             'epochs': checkpoints([1, 25], [6.0, 8.0]), 'trees': checkpoints([1, 200], [2.0, 10.0])}
    (replay_bundle / 'learning_process.json').write_text(json.dumps(trace))
    app = forecast_results()
    app.checkbox(key='f5_show_learning').check().run()
    _, rows = chart_data(app, 'Blend forecast by checkpoint')
    assert rows.loc[rows['series'].eq('CNN + daily XGBoost'), 'value'].tolist() == [9.0]
    app.select_slider(key='f5_cnn_epoch').set_value(1).run()
    _, rows = chart_data(app, 'Blend forecast by checkpoint')
    assert rows.loc[rows['series'].eq('CNN + daily XGBoost'), 'value'].tolist() == [8.0]
    assert not app.exception
