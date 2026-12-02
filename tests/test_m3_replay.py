"""Replay eligibility, actual fitting, chart arithmetic and frozen-result parity."""
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
from src.m3_replay import eligible_frame,run_replay
from src.m3_extended_dashboard import comparison_figure,model_labels
ROOT=Path(__file__).resolve().parents[1]


def test_replay_erases_future_actuals_before_building_features():
    index=pd.date_range('2025-01-01',periods=180)
    raw=pd.DataFrame({'actual':np.arange(180,dtype=float),'flat_price':np.arange(180)+10.,'actual_export_mwh':np.arange(180)+100.},index=index)
    day=index[170];cutoff=day-pd.DateOffset(days=3)
    first=eligible_frame(raw,day)
    raw.loc[raw.index>cutoff,:]=999999
    second=eligible_frame(raw,day)
    pd.testing.assert_frame_equal(first,second)
    assert first.loc[first.index>cutoff,'actual'].isna().all()
    assert first.index.max()==day
    assert first.loc[day,'capture_lag3']==167


def test_error_plot_uses_only_errors_so_far_and_keeps_observed_line_separate():
    frame=pd.DataFrame({'delivery_date':['2026-06-01','2026-06-02'],'model':['xgb']*2,'prediction':[3,3],'actual':[1,3]})
    labels={'xgb':'XGBoost (exploratory)'}
    fig=comparison_figure(frame,['xgb'],labels)
    assert [trace.name for trace in fig.data]==['Observed capture price','XGBoost (exploratory)']
    errors=comparison_figure(frame,['xgb'],labels,error=True)
    np.testing.assert_allclose(errors.data[0].y,[2,1])
    assert len(comparison_figure(frame,[],labels).data)==1


@pytest.mark.skipif(not (ROOT/'data/processed/m3_extended_v1/experiment_manifest.json').exists(),reason='Build local experiment for replay tests')
@pytest.mark.parametrize('model',['xgb_d2_w730','ridge_a100_w730','ensemble'])
def test_on_demand_fit_reproduces_saved_forecast_and_keeps_artifacts_unchanged(model):
    path=ROOT/'data/processed/m3_extended_v1/experiment_manifest.json';before=path.read_bytes()
    result=run_replay(ROOT,'2026-06-15',model)
    assert result['matches_saved_prediction']
    assert result['training_cutoff']=='2026-06-12'
    assert result['n_train']==725
    assert max(result['history_dates'])<=result['training_cutoff']
    assert round(result['actual'],2)==21.14
    assert path.read_bytes()==before


@pytest.mark.skipif(not (ROOT/'data/processed/m3_extended_v1/experiment_manifest.json').exists(),reason='Build local experiment for replay tests')
def test_replay_cannot_be_used_as_an_unlabeled_future_forecast():
    with pytest.raises(ValueError,match='April 1 through September 30'):run_replay(ROOT,'2026-12-02','xgb_d2_w730')
    with pytest.raises(ValueError,match='locked experiment'):run_replay(ROOT,'2026-06-15','new_unvalidated_model')
