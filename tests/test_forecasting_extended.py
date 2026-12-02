"""Causal feature boundaries, training transforms and fixed-grid comparisons."""
import numpy as np
import pandas as pd
import pytest
from src.forecasting_extended import (features,fit_predict,walk,estimator,matrix,ensemble_rows,
                                    candidate_grid,CALENDAR,ARCHIVED)


def synthetic(periods=850):
    index=pd.date_range('2023-01-01',periods=periods)
    frame=pd.DataFrame({'actual':10+np.sin(np.arange(periods)/10)*5,
                        'flat_price':20+np.cos(np.arange(periods)/8),
                        'actual_export_mwh':100+np.arange(periods),
                        'actual_has_negative_prices':False,'actual_load_mw':np.nan},index=index)
    return frame


def test_three_calendar_day_boundary_and_missing_day_not_compressed():
    raw=synthetic(160);raw.loc[raw.index[100],'actual']=np.nan
    frame=features(raw)
    assert np.isnan(frame.iloc[103].capture_lag3)
    assert frame.iloc[104].capture_lag3==raw.iloc[101].actual
    day=raw.index[120]
    np.testing.assert_allclose(frame.loc[day,'capture_mean7_lag3'],raw.actual.iloc[111:118].mean())
    assert set(CALENDAR).issubset(ARCHIVED)
    assert not set(['actual','actual_export_mwh','flat_price','actual_load_mw'])&set(ARCHIVED)


def test_future_target_price_and_output_mutation_cannot_change_prediction():
    raw=synthetic(180);day=raw.index[170];cutoff=day-pd.DateOffset(days=3)
    first=features(raw)
    raw.loc[raw.index>cutoff,['actual','flat_price','actual_export_mwh']]=1000000
    second=features(raw)
    np.testing.assert_allclose(matrix(first.loc[[day]],'archived'),matrix(second.loc[[day]],'archived'),equal_nan=True)
    config={'family':'xgb','track':'archived','window':365,'depth':2}
    one=fit_predict(first,day,config);two=fit_predict(second,day,config)
    np.testing.assert_allclose(one[0],two[0])
    assert one[2]==two[2]==cutoff


def test_history_window_counts_and_train_only_imputer_scaler():
    frame=features(synthetic());day=frame.index[800]
    config={'family':'ridge','track':'archived','window':365,'alpha':100}
    prediction,count,last=fit_predict(frame,day,config)
    assert count==365 and last==day-pd.DateOffset(days=3)
    older={**config,'window':730}
    assert fit_predict(frame,day,older)[1]==730
    train=frame.loc[(frame.index<=last)&(frame.index>=last-pd.DateOffset(days=364))]
    model=estimator(config).fit(matrix(train,'archived'),train.actual)
    np.testing.assert_allclose(prediction,model.predict(matrix(frame.loc[[day]],'archived'))[0])
    with pytest.raises(ValueError):matrix(frame,'future_actual')


def test_every_fixed_family_fits_and_predicts_without_future_inputs():
    frame=features(synthetic(180));day=frame.index[170]
    configs={}
    for name,config in candidate_grid().items():
        if config['family'] not in [v['family'] for v in configs.values()]:configs[name]=config
    result=walk(frame,[day],configs,progress=False)
    assert np.isfinite(result.prediction).all()
    assert result.training_cutoff.nunique()==1


def test_equal_weight_ensemble_requires_all_fixed_members():
    frame=pd.DataFrame({'delivery_date':['2026-01-01']*3,'model':['a','b','c'],
        'prediction':[1,4,7],'actual':[3]*3,'family':['ridge']*3,'track':['archived']*3,
        'n_train':[300,500,700],'window_days':[365,730,None]})
    result=ensemble_rows(frame,['a','b','c'])
    assert result.prediction.iloc[0]==4 and result.n_train.iloc[0]==300
    with pytest.raises(ValueError):ensemble_rows(frame,['a','b','missing'])
