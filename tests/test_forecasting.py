"""Forecast timing, information boundaries and independent numerical checks."""
import numpy as np
import pandas as pd
import pytest
from src.forecasting import (FEATURES, calendar_features, issuance_and_cutoff,
    feature_candidates, baseline_values, walk_forward, checked_matrix, score_table, paired_bootstrap)


def synthetic():
    dates=pd.date_range("2025-01-01",periods=100)
    frame=calendar_features(dates)
    frame["actual"]=np.arange(100,dtype=float)
    for name in ["flat_price","actual_export_mwh","actual_load_mw"]: frame[name]=frame.actual
    return frame


def test_dst_clock_and_delivery_lengths():
    assert calendar_features(pd.to_datetime(["2025-03-09","2025-11-02"])).delivery_hours.tolist()==[23,25]
    for day,offset in [("2025-03-10","-07:00"),("2025-11-03","-08:00")]:
        issue,cutoff=issuance_and_cutoff(day)
        assert issue.hour==8 and issue.isoformat().endswith(offset)
        assert cutoff==pd.Timestamp(day)-pd.Timedelta(days=3)


def test_calendar_lags_preserve_missing_days():
    frame=synthetic(); frame.loc[frame.index[20],"actual"]=np.nan
    result=feature_candidates(frame)
    assert np.isnan(result.iloc[23].capture_lag3)
    assert result.iloc[24].capture_lag3==21
    with pytest.raises(ValueError):checked_matrix(frame,FEATURES+("actual",))


def test_future_mutation_cannot_change_forecast_or_training():
    frame=synthetic();day=frame.index[90]
    configs={"last_available":{"family":"baseline"},"ridge":{"family":"ridge","alpha":10}}
    first=walk_forward(frame,[day],configs)
    frame.loc[frame.index>day-pd.Timedelta(days=3),"actual"]=100000
    second=walk_forward(frame,[day],configs)
    np.testing.assert_allclose(first.prediction,second.prediction)
    assert first.n_train.tolist()==[88,88]
    assert first.prediction.iloc[0]==87


def test_missing_weekly_target_falls_back_without_row_shift():
    history=synthetic().actual.iloc[:90].drop(pd.Timestamp("2025-03-25"))
    values=baseline_values(history,pd.Timestamp("2025-04-01"))
    assert values["weekly_persistence"]==history.iloc[-1]


def test_known_metrics_and_paired_bootstrap():
    frame=pd.DataFrame({"delivery_date":["2026-01-01","2026-01-02"]*2,
        "model":["base","base","ml","ml"],"actual":[1,3,1,3],"prediction":[3,1,2,2]})
    scores=score_table(frame).set_index("model")
    assert scores.loc["base","mae"]==2 and scores.loc["base","rmse"]==2
    assert scores.loc["base","bias"]==0
    result=paired_bootstrap(frame,"base","ml",repetitions=100)
    assert result["ci95_low"]==result["ci95_high"]==1


def test_ridge_scaler_fits_only_eligible_training_window():
    from src.forecasting import make_estimator
    frame=synthetic();day=frame.index[90]
    result=walk_forward(frame,[day],{'ridge':{'family':'ridge','alpha':10}})
    eligible=frame.loc[frame.index<=day-pd.Timedelta(days=3)]
    model=make_estimator({'family':'ridge','alpha':10}).fit(checked_matrix(eligible),eligible.actual)
    np.testing.assert_allclose(result.prediction,[model.predict(checked_matrix(frame.loc[[day]]))[0]])
    np.testing.assert_allclose(model.named_steps['standardscaler'].mean_,checked_matrix(eligible).mean(axis=0))


def test_missing_actual_is_excluded_in_metrics_not_zero_filled():
    frame=pd.DataFrame({'model':['base']*3,'actual':[1,np.nan,-4],'prediction':[3,100,-3]})
    score=score_table(frame).iloc[0]
    assert score.n==2 and score.mae==1.5 and score.bias==1.5
