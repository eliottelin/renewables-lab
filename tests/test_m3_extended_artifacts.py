"""Integration evidence for expanded M3 lock, timing and fair scoring."""
from pathlib import Path
import shutil
import numpy as np
import pandas as pd
import pytest
from src.m3_extended_artifacts import load_extended
ROOT=Path(__file__).resolve().parents[1]
pytestmark=pytest.mark.skipif(not (ROOT/'data/processed/m3_extended_v1/experiment_manifest.json').exists(),reason='Build expanded artifacts for local integration checks')


def test_new_acquisition_order_same_dates_and_chronology():
    tables,lock,c,manifest=load_extended(ROOT)
    assert pd.Timestamp(lock['locked_at_utc'])<pd.Timestamp(c['first_test_retrieval_utc'])
    predictions=tables['predictions'];test=predictions.query("partition == 'test'")
    assert test.groupby('model').size().eq(183).all()
    assert test.groupby('model').actual.count().nunique()==1
    assert not test.duplicated(['delivery_date','model']).any()
    assert (pd.to_datetime(predictions.delivery_date)-pd.to_datetime(predictions.training_cutoff)).dt.days.eq(3).all()
    assert (pd.to_datetime(predictions.last_training_label)<=pd.to_datetime(predictions.training_cutoff)).all()
    scores=tables['scores'].query("partition == 'test'").set_index('model')
    assert scores.n.nunique()==1
    for name,group in test.groupby('model'):
        np.testing.assert_allclose(scores.loc[name,'mae'],(group.prediction-group.actual).abs().mean())
    wide=test.pivot(index='delivery_date',columns='model',values='prediction')
    np.testing.assert_allclose(wide['ensemble'],wide[lock['ensemble_members']].mean(axis=1))
    controls=tables['history_feature_comparison'];assert len(controls)==6 and controls.n.nunique()==1


def test_extended_tampering_rejected(tmp_path):
    folder=tmp_path/'data/processed/m3_extended_v1';shutil.copytree(ROOT/'data/processed/m3_extended_v1',folder)
    for name in ['forecasting_extended.py','forecasting.py','caiso_pipeline.py','market_value.py']:
        (tmp_path/'src').mkdir(exist_ok=True);shutil.copy(ROOT/'src'/name,tmp_path/'src'/name)
    with (folder/'scores.csv').open('a') as stream:stream.write('modified\n')
    with pytest.raises(ValueError,match='artifact changed'):load_extended(tmp_path)


def test_new_price_regime_preserves_total_lmp_and_reconciles_with_ghg():
    frame=pd.read_parquet(ROOT/'data/processed/2026-04-01_2026-10-01/hourly.parquet')
    total=frame[['energy_price','congestion_price','loss_price','ghg_price']].sum(axis=1,min_count=4)
    assert frame.lmp_usd_per_mwh.notna().all()
    assert frame.ghg_price.gt(0).any()
    np.testing.assert_allclose(frame.lmp_usd_per_mwh,total,atol=.001,rtol=0)
    # The old diagnostic is intentionally three-component; the discrepancy is not missing total LMP.
    np.testing.assert_allclose(frame.price_component_residual,frame.ghg_price,atol=.001,rtol=0)
