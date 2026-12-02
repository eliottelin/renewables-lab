"""Integrity and chronological checks on the actual local experiment."""
import json
from pathlib import Path
import shutil
import numpy as np
import pandas as pd
import pytest
from src.m3_artifacts import load_m3
ROOT=Path(__file__).resolve().parents[1]
pytestmark=pytest.mark.skipif(not (ROOT/'data/processed/m3_2025_2026/experiment_manifest.json').exists(),reason='Build M3 artifacts for integration checks')


def test_lock_precedes_test_acquisition_and_all_models_share_scoring_dates():
    tables,lock,c,manifest=load_m3(ROOT)
    assert pd.Timestamp(lock['locked_at_utc'])<pd.Timestamp(c['first_holdout_retrieval_utc'])
    predictions=tables['predictions']
    test=predictions.query("partition == 'test'")
    assert test.model.nunique()==6
    assert len(test)==90*6
    assert test.groupby('model').actual.count().nunique()==1
    assert tables['scores'].query("partition == 'test'").n.nunique()==1
    days=pd.to_datetime(predictions.delivery_date)
    cutoff=pd.to_datetime(predictions.training_cutoff)
    assert ((days-cutoff).dt.days==3).all()
    assert (pd.to_datetime(predictions.last_training_label)<=cutoff).all()
    assert not test.duplicated(["delivery_date","model"]).any()
    score=tables['scores'].query("partition == 'test'").set_index('model')
    for model,group in test.groupby('model'):
        np.testing.assert_allclose(score.loc[model,'mae'],(group.prediction-group.actual).abs().mean())


def test_changed_forecast_file_is_rejected(tmp_path):
    folder=tmp_path/'data/processed/m3_2025_2026'
    shutil.copytree(ROOT/'data/processed/m3_2025_2026',folder)
    (tmp_path/'src').mkdir();shutil.copy(ROOT/'src/forecasting.py',tmp_path/'src/forecasting.py')
    with (folder/'predictions.csv').open('a') as stream:stream.write('changed\n')
    with pytest.raises(ValueError,match='artifact changed'):load_m3(tmp_path)
