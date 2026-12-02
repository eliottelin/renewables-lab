"""Live clock, causal inputs, source failures and no-refit caching."""
import json
import numpy as np
import pandas as pd
import pytest
from src import live_forecast as live


def test_pacific_tomorrow_and_dst_cutoff():
    day, cutoff, now = live.forecast_clock('2026-03-08T14:59:00Z')
    assert str(day.date()) == '2026-03-09'
    assert cutoff.hour == 8 and cutoff.utcoffset().total_seconds() == -7*3600
    assert now < cutoff.tz_convert('UTC')
    with pytest.raises(ValueError):live.forecast_clock('2026-12-01')


def test_before_issue_does_not_fetch(tmp_path, monkeypatch):
    monkeypatch.setattr(live,'build_forecast',lambda *a:pytest.fail('Should not fetch'))
    assert live.get_live_forecast(tmp_path,'2026-12-01T15:59:00Z')['status']=='pending'


def test_failure_throttled_and_rollover_retries(tmp_path, monkeypatch):
    calls=[]
    def fail(*args):calls.append(args[1]);raise ValueError('Source unavailable')
    monkeypatch.setattr(live,'build_forecast',fail)
    for stamp in ['2026-12-01T17:00:00Z','2026-12-01T17:01:00Z']:
        assert live.get_live_forecast(tmp_path,stamp)['status']=='unavailable'
    assert len(calls)==1
    live.get_live_forecast(tmp_path,'2026-12-01T17:16:00Z')
    live.get_live_forecast(tmp_path,'2026-12-02T17:00:00Z')
    assert len(calls)==3 and calls[-1]==pd.Timestamp('2026-12-03')


def test_success_reused_and_snapshot_tamper_rejected(tmp_path, monkeypatch):
    calls=[]
    def build(root,day,cutoff,now):
        calls.append(day);folder=root/'data/processed/live_forecasts'/str(day.date());folder.mkdir(parents=True)
        for name in ['inputs.parquet','sources.json']:(folder/name).write_bytes(b'fixture')
        return {'version':live.VERSION,'status':'ready','inputs_sha256':live.sha256(b'fixture'),'sources_sha256':live.sha256(b'fixture')}
    monkeypatch.setattr(live,'build_forecast',build)
    live.get_live_forecast(tmp_path,'2026-12-01T17:00:00Z')
    assert live.get_live_forecast(tmp_path,'2026-12-01T18:00:00Z')['status']=='ready' and len(calls)==1
    (tmp_path/'data/processed/live_forecasts/2026-12-02/inputs.parquet').write_bytes(b'changed')
    with pytest.raises(ValueError,match='checksum'):live.get_live_forecast(tmp_path,'2026-12-01T18:01:00Z')


def test_live_features_mask_future_labels():
    from src.forecasting_extended import ARCHIVED
    from src.forecasting_weather import DAILY_WX,WX
    dates=pd.date_range('2025-01-01','2026-01-15')
    saved=pd.DataFrame({'actual':np.arange(len(dates),dtype=float),'actual_export_mwh':100.,'flat_price':25.,'actual_load_mw':50.,'actual_has_negative_prices':False},index=dates)
    for col in DAILY_WX:saved[col]=1.
    day=pd.Timestamp('2026-01-16');weather=pd.DataFrame({col:[1.,2.] for col in WX});weather['weather_available']=1.
    a=live.prepare_daily(saved,None,day,{day:weather})
    changed=saved.copy();changed.loc[changed.index>day-pd.DateOffset(days=3),['actual','actual_export_mwh','flat_price']]=999999.
    b=live.prepare_daily(changed,None,day,{day:weather})
    pd.testing.assert_series_equal(a.loc[day,list(ARCHIVED+DAILY_WX)],b.loc[day,list(ARCHIVED+DAILY_WX)])
    assert a.loc[day,'actual']!=a.loc[day,'actual']
    forecast=live.fit_forecast(a,day,'latest_weekly_blend',use_weather=False)
    assert np.isfinite(forecast['prediction']) and forecast['actuals_through']=='2026-01-13'
    a.loc[day,'weather_share']=0.
    with pytest.raises(ValueError,match='weather'):
        live.fit_forecast(a,day,'latest_weekly_blend')


def test_fallback_rechecks_weather_after_fifteen_minutes(tmp_path,monkeypatch):
    calls=[]
    def build(root,day,cutoff,now):
        calls.append(now);folder=root/'data/processed/live_forecasts'/str(day.date());folder.mkdir(parents=True,exist_ok=True)
        for name in ['inputs.parquet','sources.json']:(folder/name).write_bytes(b'fixture')
        return {'version':live.VERSION,'status':'ready','weather_available':False,'completed_at_utc':now.isoformat(),'inputs_sha256':live.sha256(b'fixture'),'sources_sha256':live.sha256(b'fixture')}
    monkeypatch.setattr(live,'build_forecast',build)
    for stamp in ['2026-12-01T17:00:00Z','2026-12-01T17:01:00Z','2026-12-01T17:16:00Z']:
        assert live.get_live_forecast(tmp_path,stamp)['status']=='ready'
    assert len(calls)==2


def test_native_index_and_cutoff_reject_wrong_weather():
    from types import SimpleNamespace
    from src.live_weather import indexed_fields, check_publication

    run = pd.Timestamp('2026-12-01T12:00Z')
    cutoff = pd.Timestamp('2026-12-01T16:00Z')
    index = ('1:0:d=2026120112:TMP:2 m above ground:44 hour fcst:\n'
             '2:120:d=2026120112:DSWRF:surface:43-44 hour ave fcst:\n'
             '3:122:d=2026120112:DSWRF:surface:44 hour fcst:\n'
             '4:200:d=2026120112:UGRD:surface:44 hour fcst:')
    assert indexed_fields(index, run, 44) == {'temp': (0, 119), 'ghi': (122, 199)}
    with pytest.raises(ValueError, match='instantaneous'):
        indexed_fields(index, run, 43)
    file = SimpleNamespace(url='https://example.com/weather', headers={
        'Last-Modified': 'Tue, 01 Dec 2026 15:20:07 GMT',
    })
    assert check_publication(file, cutoff)
    file.headers['Last-Modified'] = 'Tue, 01 Dec 2026 16:01:00 GMT'
    with pytest.raises(ValueError, match='after the cutoff'):
        check_publication(file, cutoff)


def test_missing_zarr_uses_equivalent_native_run(monkeypatch, tmp_path):
    from src import live_weather

    day = pd.Timestamp('2026-12-02')
    zarr = pd.DataFrame({'weather_available': [0.]})
    native = pd.DataFrame({'weather_available': [1.]})
    monkeypatch.setattr(live_weather, 'grid_points', lambda cache: ({}, []))
    monkeypatch.setattr(live_weather, 'day_weather', lambda *args: (zarr, {'errors': [{'reason': '404'}]}))
    monkeypatch.setattr(live_weather, 'native_weather', lambda root, selected: (
        native, {'errors': [], 'source': live_weather.SOURCE, 'delivery_date': str(selected.date())},
    ))
    frame, record, _ = live_weather.weather_for_day(tmp_path, day)
    assert frame is native and record['source'] == live_weather.SOURCE
    assert record['delivery_date'] == '2026-12-02' and record['zarr_errors'] == [{'reason': '404'}]
