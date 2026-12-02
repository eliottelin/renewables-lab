"""Integration checks on the fresh weather/hourly comparison."""
from pathlib import Path
import json,shutil
import numpy as np
import pandas as pd
import pytest
from src.weather_artifacts import load_study
ROOT=Path(__file__).resolve().parents[1]
pytestmark=pytest.mark.skipif(not (ROOT/'data/processed/m3_weather_v1/experiment_manifest.json').exists(),reason='Build weather study for local checks')


def test_same_scoring_dates_weekly_cutoffs_and_predicted_weights():
    tables,lock,c,m=load_study(ROOT);pred=tables['predictions'];test=pred.query("partition == 'test'")
    assert test.groupby('model').size().eq(61).all()
    assert test.groupby('model').actual.count().nunique()==1
    assert (pd.to_datetime(pred.last_training_label)<=pd.to_datetime(pred.training_cutoff)).all()
    assert (pd.to_datetime(pred.training_cutoff)<=pd.to_datetime(pred.feature_cutoff)).all()
    assert (pd.to_datetime(pred.delivery_date)-pd.to_datetime(pred.feature_cutoff)).dt.days.eq(3).all()
    component=tables['components']
    assert component.predicted_solar_mwh.ge(0).all()
    for (day,name),group in component.groupby(['delivery_date','model']):
        match=test.loc[test.delivery_date.eq(day)&test.model.eq(name)].iloc[0]
        if not match.fallback:
            expected=np.dot(group.predicted_price,group.predicted_solar_mwh)/group.predicted_solar_mwh.sum()
            assert match.prediction==pytest.approx(expected,abs=1e-8)
    assert test.weather_share.eq(1).all()


def test_new_source_acquisition_and_weather_publication_order():
    from src.weather_inputs import published_before
    _,lock,_,_=load_study(ROOT)
    folder=ROOT/'data/processed/m3_weather_v1'
    meta=json.loads((folder/'weather_2026-10-01_2026-12-01.json').read_text())
    for day in meta['days']:
        for item in day['files']:
            assert pd.Timestamp(item['retrieved_at_utc'])>=pd.Timestamp(lock['locked_at_utc'])
            assert published_before(item,day['issued_at'])


def test_weather_model_replay_matches_frozen_forecast():
    from src.m3_replay import run_weather_replay
    for model in ['daily_xgb_weather','hourly_xgb']:
        result=run_weather_replay(ROOT,'2026-10-15',model)
        assert result['matches_saved_prediction']
        assert result['feature_cutoff']=='2026-10-12'
        assert result['training_cutoff']=='2026-10-12'
