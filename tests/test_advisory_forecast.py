from datetime import date, datetime, timezone
import json
from pathlib import Path
from typing import TypedDict

import pandas as pd
import pytest

from advisory.tools.forecast_brief import forecast_brief
from src.f5_results import FOLDER, LIVE_MODEL


class RankedModel(TypedDict):
    model: str
    rank: int
    role: str


@pytest.fixture
def comparison_root(tmp_path: Path) -> Path:
    folder = tmp_path / FOLDER
    folder.mkdir(parents=True)
    rows: list[RankedModel] = [
        {'model': 'cnn_daily_blend', 'rank': 1, 'role': 'replay'},
        {'model': LIVE_MODEL, 'rank': 2, 'role': 'live default'},
        {'model': 'temporal_convolution', 'rank': 3, 'role': 'replay'},
    ]
    scores = [{'model': row['model'], 'mae': 5 + row['rank'], 'n': 333} for row in rows]
    report = {'comparison': rows, 'periods': {'jan_nov': {'daily_scores': scores}},
              'evaluation': 'Retrospective', 'weather_experiment_id': 'test',
              'first_delivery_date': '2026-01-01', 'last_delivery_date': '2026-11-30'}
    (folder/'summary.json').write_text(json.dumps(report))
    pd.DataFrame([
        {'model': row['model'], 'delivery_date': '2026-11-01', 'prediction': 12 + row['rank'], 'actual': float('nan'),
         'issued_at': '2026-10-31T08:00:00-07:00', 'feature_cutoff': '2026-10-29'}
        for row in rows
    ]).to_parquet(folder/'daily_predictions.parquet')
    return tmp_path


def test_brief_limits_models_and_preserves_missing_observation(comparison_root):
    result = forecast_brief(comparison_root, '2026-11-01')
    assert result['established_model']['model'] == LIVE_MODEL
    assert result['live_default']['model'] == 'cnn_daily_blend'
    assert result['replay_leader']['model'] == 'cnn_daily_blend'
    assert len(result['replay']['forecasts']) == 2
    assert result['replay']['actual_capture_price'] is None
    assert result['replay']['forecasts'][0]['capture_price'] == 14
    with pytest.raises(ValueError, match='in the bundled replay'):
        forecast_brief(comparison_root, '2026-12-03')


def test_live_advisory_uses_existing_live_forecast(comparison_root, monkeypatch):
    from src import training_lab

    def predict(root, models, days):
        assert models == ('cnn_daily_blend', LIVE_MODEL)
        assert days == 730
        return date(2026, 12, 4), date(2026, 12, 1), datetime(2026, 12, 3, 17, tzinfo=timezone.utc), pd.DataFrame(
            [{'Model': 'CNN + daily XGBoost', 'Forecast ($/MWh)': 28.70}],
        )

    monkeypatch.setattr(training_lab, 'predict_tomorrow', predict)
    assert forecast_brief(comparison_root, live=True)['tomorrow']['delivery_date'] == '2026-12-04'


def test_advisory_rejects_forecasts_that_disagree_with_scorecard_checksum(comparison_root):
    summary = comparison_root / FOLDER / 'summary.json'
    report = json.loads(summary.read_text())
    report['outputs'] = {'daily_predictions.parquet': '0' * 64}
    summary.write_text(json.dumps(report))

    with pytest.raises(ValueError, match='checksum differs'):
        forecast_brief(comparison_root, '2026-11-01')
