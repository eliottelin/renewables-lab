"""Chronological training-size comparisons and wider-date model refits."""
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
from src.training_lab import eligible_dates,forecast,learning_curve,load_frame,training_rows
ROOT=Path(__file__).resolve().parents[1]
pytestmark=pytest.mark.skipif(not (ROOT/'data/processed/m3_weather_v1/experiment_manifest.json').exists(),reason='Build cached studies')


@pytest.fixture(scope='module')
def frame():return load_frame(ROOT)[0]


def test_dates_expand_and_all_history_is_really_larger(frame):
    dates=eligible_dates(frame,'daily_xgb_control')
    assert dates.min()<pd.Timestamp('2025-01-01')
    assert pd.Timestamp('2026-05-01') in eligible_dates(frame,'daily_xgb_weather')
    assert not (eligible_dates(frame,'daily_xgb_weather')<pd.Timestamp('2025-01-01')).any()
    small=forecast(frame,'2026-10-15','daily_ridge_control',365)
    large=forecast(frame,'2026-10-15','daily_ridge_control',None)
    assert large['n_train']>small['n_train'] and large['training_start']=='2023-10-01'
    assert large['training_end']=='2026-10-12'


def test_single_day_forecast_ignores_later_labels(frame):
    changed=frame.copy();changed.loc[changed.index>pd.Timestamp('2026-10-12'),'actual']=999999.
    a=forecast(frame,'2026-10-15','daily_ridge_control',365)
    b=forecast(changed,'2026-10-15','daily_ridge_control',365)
    assert a['prediction']==b['prediction']


def test_learning_curve_common_dates_and_training_precedes_evaluation(frame):
    scores,predictions,split=learning_curve(frame,'2026-09-30','daily_ridge_control')
    assert len(scores)==4 and scores.training_days.is_monotonic_increasing
    assert (pd.to_datetime(scores.training_end)<pd.Timestamp(split['evaluation_start'])).all()
    sets=[set(group.delivery_date) for _,group in predictions.groupby('history')]
    assert all(dates==sets[0] for dates in sets)
    assert scores.baseline_mae.nunique()==1 and scores.validation_days.eq(28).all()
    for _,score in scores.iterrows():
        rows=predictions.loc[predictions.history.eq(score.history)]
        assert np.isclose(score.validation_mae,np.abs(rows.prediction-rows.actual).mean())


def test_small_window_and_invalid_model_fail(frame):
    with pytest.raises(ValueError,match='120'):training_rows(frame,pd.Timestamp('2026-10-01'),30,'daily_ridge_control')
    with pytest.raises(ValueError,match='Unknown'):eligible_dates(frame,'invented')


def test_range_comparison_has_common_rows_and_excludes_evaluation_targets(frame):
    from src.training_lab import comparison_split, compare_range, compare_training_sizes

    models = ('daily_ridge_control', 'daily_ridge_weather')
    start, end = '2026-10-25', '2026-11-05'
    train, evaluation = comparison_split(frame, start, end, models, 365)
    assert train.index.max() == pd.Timestamp('2026-10-22')
    assert train.weather_share.eq(1).all()
    assert set(train.index).isdisjoint(evaluation.index)
    assert pd.Timestamp('2026-11-01') not in evaluation.index
    predictions, scores = compare_range(frame, start, end, models, 365)
    pd.testing.assert_index_equal(predictions.index, evaluation.index)
    for name, score in scores['MAE ($/MWh)'].items():
        assert np.isclose(score, (predictions[name] - predictions.Observed).abs().mean())
    curve = compare_training_sizes(frame, start, end, models, 365, 600)
    assert curve.groupby('Model')['Observed training days'].nunique().min() > 2
    assert curve.loc[curve['Calendar days'].eq(365)].set_index('Model')['MAE ($/MWh)'].to_dict() == scores['MAE ($/MWh)'].to_dict()
