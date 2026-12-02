"""Weather publication eligibility, UTC/DST alignment and forecast-only weights."""
import numpy as np
import pandas as pd
import pytest
from numcodecs import Blosc
from src.weather_inputs import published_before,decode,day_weather
from src.forecasting_weather import plug_in_capture,fitting_window,fit_models,predict_day,HOUR_FEATURES,DAILY_WX,MODELS
from src.forecasting_extended import features
from src.caiso_pipeline import TZ,expected_index


def test_publication_timestamp_required_and_must_precede_issuance():
    issue=pd.Timestamp('2026-07-01 08:00',tz=TZ)
    assert published_before({'source_last_modified':'Wed, 01 Jul 2026 14:59:59 GMT'},issue)
    assert not published_before({'source_last_modified':'Wed, 01 Jul 2026 15:00:01 GMT'},issue)
    assert not published_before({},issue)


def test_weather_decode_preserves_missing_and_checks_shape():
    values=np.array([1,-9999,3],dtype='<f4');body=Blosc().encode(values)
    meta={'compressor':{'id':'blosc'},'filters':None,'dtype':'<f4','chunks':[3],'fill_value':-9999}
    result=decode(body,meta)
    assert result[0]==1 and np.isnan(result[1])
    with pytest.raises(ValueError,match='shape mismatch'):decode(body,{**meta,'chunks':[4]})


def test_component_capture_uses_predicted_energy_signed_prices_and_explicit_fallback():
    value,fallback=plug_in_capture([-10,30],[1,3],99)
    assert value==20 and not fallback
    assert plug_in_capture([-10,30],[-1,0],99)==(99,True)
    assert plug_in_capture([-10,30],[1,0],99)==(-10,False)


def synthetic_inputs():
    dates=pd.date_range('2024-10-01',periods=300)
    outcomes=pd.DataFrame({'actual':np.sin(np.arange(300)/20)*10,'actual_export_mwh':1000.,'flat_price':20.},index=dates)
    daily=features(outcomes)
    for col in DAILY_WX:daily[col]=1.
    index=pd.date_range(dates[0].tz_localize(TZ),periods=300*24,freq='h').tz_convert('UTC')
    hour=pd.DataFrame(1.,index=index,columns=list(HOUR_FEATURES))
    hour['delivery_date']=hour.index.tz_convert(TZ).strftime('%Y-%m-%d')
    hour['actual_price']=20+np.sin(np.arange(len(hour))/24)
    hour['actual_solar']=np.maximum(np.sin(hour.index.tz_convert(TZ).hour/24*2*np.pi),0)*100
    return daily,hour


def test_refit_and_future_mutation_do_not_change_earlier_forecast():
    from threadpoolctl import threadpool_limits
    daily,hour=synthetic_inputs();anchor=pd.Timestamp('2025-07-01');day=pd.Timestamp('2025-07-02')
    train,htrain,cutoff=fitting_window(daily,hour,anchor)
    assert train.index.max()<=cutoff
    assert htrain.delivery_date.max()<=cutoff.strftime('%Y-%m-%d')
    with threadpool_limits(limits=1):
        models,_=fit_models(daily,hour,anchor)
        first,_,_=predict_day(models,daily,hour,day,'latest_weekly_blend')
        daily.loc[daily.index>cutoff,'actual']=999999
        hour.loc[hour.delivery_date.gt(cutoff.strftime('%Y-%m-%d')),['actual_price','actual_solar']]=999999
        changed,_=fit_models(daily,hour,anchor)
        second,_,_=predict_day(changed,daily,hour,day,'latest_weekly_blend')
    assert set(first)==set(MODELS)
    np.testing.assert_allclose(list(first.values()),list(second.values()),atol=1e-7)


def test_hourly_lag_uses_local_clock_through_fall_back_without_shifting_rows():
    from src.forecasting_weather import hourly_lags
    index=expected_index('2025-11-02','2025-11-06','h')
    raw=pd.DataFrame({'lmp_usd_per_mwh':np.arange(len(index),dtype=float),'solar_mwh_export':100.},index=index)
    local=index.tz_convert(TZ);ambiguous=(local.strftime('%Y-%m-%d')=='2025-11-02')&(local.hour==1)
    raw.loc[ambiguous,'solar_mwh_export']=np.nan
    lag=hourly_lags(raw,3)
    target=(local.strftime('%Y-%m-%d')=='2025-11-05')&(local.hour==1)
    assert lag.loc[target,'lmp_usd_per_mwh'].iloc[0]==raw.loc[ambiguous,'lmp_usd_per_mwh'].mean()
    assert np.isnan(lag.loc[target,'solar_mwh_export'].iloc[0])
