"""Fixed M3 weather/hourly experiment, with an independent fresh-test lock."""
from datetime import datetime,timezone
from importlib.metadata import version
import json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import HistGradientBoostingRegressor  # loads sklearn native dependencies normally
from xgboost import XGBRegressor
from threadpoolctl import threadpool_limits
from src.caiso_pipeline import TZ,sha256,run_pipeline
from src.forecasting import daily_outcomes,issuance_and_cutoff,score_table,paired_bootstrap
from src.forecasting_extended import ARCHIVED,CALENDAR,BASES,features,checked_hourly
from src.weather_inputs import RUN,POINTS,acquire

WEATHER_START='2025-01-01'
VALIDATION=('2025-07-01','2026-10-01')
TEST=('2026-10-01','2026-12-01')
WX=tuple(f'{kind}_{point}' for kind in ['ghi','temp'] for point in POINTS)
DAILY_WX=tuple(f'fw_{col}_{stat}' for col in WX for stat in ['mean','max'])+('weather_share',)
HOUR_FEATURES=CALENDAR+('capture_lag3','capture_lag7','hour_sin','hour_cos','utc_offset')+WX+('price_lag3','price_lag7','solar_lag3','solar_lag7','weather_available')
MODELS=('daily_ridge_control','daily_xgb_control','daily_ridge_weather','daily_xgb_weather','hourly_ridge','hourly_xgb','blend_xgb')
PROTOCOL={'weather_start':WEATHER_START,'validation':list(VALIDATION),'test':list(TEST),'seed':2025,
 'issue':'08:00 Pacific D-1','actual_lag_days':3,'refit_every_days':7,'max_history_days':730,
 'models':list(MODELS),'baselines':list(BASES),'points':{name:list(value) for name,value in POINTS.items()},'weather_model':'HRRR 12 UTC D-1, source Last-Modified <= issuance',
 'daily_control_features':list(ARCHIVED),'daily_weather_features':list(ARCHIVED+DAILY_WX),'hour_features':list(HOUR_FEATURES),
 'ridge_alpha':100,'xgb':{'n_estimators':200,'max_depth':2,'learning_rate':.05,'min_child_weight':10,'reg_lambda':10,'subsample':.8,'colsample_bytree':.8},
 'blend':'equal daily weather XGBoost and hourly XGBoost','primary':'validation-selected ML vs validation-selected baseline',
 'criteria':{'mae_reduction_pct':5,'ci95_low_gt':0,'both_test_months_win':True},'bootstrap_repetitions':2000,'block_days':7}


def hashes(root):
    return {name:sha256((root/name).read_bytes()) for name in ['src/forecasting_weather.py','src/weather_inputs.py','src/forecasting_extended.py','src/forecasting.py','src/caiso_pipeline.py','src/market_value.py']}


def load_weather(root,start,end):
    folder=root/'data/processed'/RUN;name=f'weather_{start}_{end}'
    meta=json.loads((folder/f'{name}.json').read_text())
    body={k:v for k,v in meta.items() if k!='dataset_id'}
    if sha256(json.dumps(body,sort_keys=True).encode())[:16]!=meta['dataset_id']:raise ValueError('Weather manifest changed')
    if meta['code_sha256']!=sha256((root/'src/weather_inputs.py').read_bytes()):raise ValueError('Weather extractor changed')
    if sha256((folder/f'{name}.parquet').read_bytes())!=meta['parquet_sha256']:raise ValueError('Weather parquet changed')
    return pd.read_parquet(folder/f'{name}.parquet'),meta


def hourly_lags(raw,lag):
    local=raw.index.tz_convert(TZ);dates=local.strftime('%Y-%m-%d')
    grouped=raw[['lmp_usd_per_mwh','solar_mwh_export']].groupby([dates,local.hour]).agg(lambda s:s.mean() if s.notna().all() else np.nan)
    lag_dates=(pd.to_datetime(dates)-pd.Timedelta(days=lag)).strftime('%Y-%m-%d')
    return grouped.reindex(pd.MultiIndex.from_arrays([lag_dates,local.hour]))


def build_inputs(root,test=False):
    root=Path(root);frames=[];ids=[]
    periods=[('2023-10-01','2025-01-01'),('2025-01-01','2026-01-01'),('2026-01-01','2026-04-01'),('2026-04-01','2026-10-01')]
    if test:periods.append(TEST)
    for start,end in periods:
        frame,meta=checked_hourly(root,start,end);frames.append(frame);ids.append(meta['dataset_id'])
    raw=pd.concat(frames).sort_index()
    if raw.index.has_duplicates:raise ValueError('Overlapping hourly source periods')
    daily=features(daily_outcomes(raw))
    weather,meta=load_weather(root,WEATHER_START,TEST[0]);weather_ids=[meta['dataset_id']]
    if test:
        extra,extra_meta=load_weather(root,*TEST);weather=pd.concat([weather,extra]).sort_index();weather_ids.append(extra_meta['dataset_id'])
    for col in WX:
        groups=weather[col].groupby(weather.delivery_date)
        for stat in ['mean','max']:
            values=groups.agg(lambda s:getattr(s,stat)() if s.notna().all() else np.nan)
            daily[f'fw_{col}_{stat}']=pd.Series(daily.index.strftime('%Y-%m-%d'),index=daily.index).map(values)
    daily['weather_share']=pd.Series(daily.index.strftime('%Y-%m-%d'),index=daily.index).map(weather.weather_available.groupby(weather.delivery_date).mean()).fillna(0.)
    local=raw.index.tz_convert(TZ);dates=local.strftime('%Y-%m-%d');hour=pd.DataFrame(index=raw.index)
    for col in CALENDAR+('capture_lag3','capture_lag7'):
        hour[col]=daily[col].reindex(pd.to_datetime(dates)).to_numpy()
    hour['hour_sin']=np.sin(2*np.pi*local.hour/24);hour['hour_cos']=np.cos(2*np.pi*local.hour/24)
    hour['utc_offset']=[stamp.utcoffset().total_seconds()/3600 for stamp in local]
    hour=hour.join(weather[list(WX)+['weather_available']]);hour['weather_available']=hour.weather_available.fillna(0.)
    # Native DSWRF is an instantaneous forecast. Approximate the hourly mean
    # from both forecast endpoints, never crossing into a different run/day.
    first=pd.Series(dates,index=hour.index).groupby(dates).cumcount().eq(0)
    for point in POINTS:
        col=f'ghi_{point}';previous=hour[col].groupby(dates).shift(1)
        previous.loc[first]=hour.loc[first,col]  # first interval is local midnight
        hour[col]=(hour[col]+previous)/2
    for lag in [3,7]:
        values=hourly_lags(raw,lag)
        hour[f'price_lag{lag}']=values.lmp_usd_per_mwh.to_numpy();hour[f'solar_lag{lag}']=values.solar_mwh_export.to_numpy()
    hour['actual_price']=raw.lmp_usd_per_mwh;hour['actual_solar']=raw.solar_mwh_export
    hour['delivery_date']=dates
    return daily,hour,{'source_ids':ids,'weather_ids':weather_ids}


def make_model(family):
    if family=='ridge':model=Ridge(alpha=100)
    elif family=='xgb':model=XGBRegressor(**PROTOCOL['xgb'],objective='reg:squarederror',tree_method='hist',random_state=2025,n_jobs=1)
    else:raise ValueError('Unknown fixed model family')
    return make_pipeline(SimpleImputer(strategy='median',keep_empty_features=True),StandardScaler(),model)


def fitting_window(daily,hour,anchor):
    _,cutoff=issuance_and_cutoff(anchor);start=max(pd.Timestamp(WEATHER_START),cutoff-pd.DateOffset(days=729))
    train=daily.loc[(daily.index>=start)&(daily.index<=cutoff)&daily.actual.notna()]
    if len(train)<120:raise ValueError('Insufficient daily labels for the predefined warm-up')
    mask=hour.delivery_date.ge(start.strftime('%Y-%m-%d'))&hour.delivery_date.le(cutoff.strftime('%Y-%m-%d'))
    return train,hour.loc[mask],cutoff


def fit_models(daily,hour,anchor):
    train,htrain,cutoff=fitting_window(daily,hour,anchor);models={}
    for family in ['ridge','xgb']:
        for track in ['control','weather']:
            cols=ARCHIVED if track=='control' else ARCHIVED+DAILY_WX
            models[f'daily_{family}_{track}']=make_model(family).fit(train[list(cols)].to_numpy(float),train.actual.to_numpy(float))
        for target,label in [('actual_price','price'),('actual_solar','solar')]:
            observed=htrain.loc[htrain[target].notna()]
            models[f'hourly_{family}_{label}']=make_model(family).fit(observed[list(HOUR_FEATURES)].to_numpy(float),observed[target].to_numpy(float))
    return models,{'training_cutoff':cutoff.strftime('%Y-%m-%d'),'n_train':len(train),'last_training_label':train.index.max().strftime('%Y-%m-%d'),
                   'n_price_hours':int(htrain.actual_price.notna().sum()),'n_solar_hours':int(htrain.actual_solar.notna().sum())}


def plug_in_capture(prices,solar,baseline):
    prices=np.asarray(prices,float);solar=np.maximum(np.asarray(solar,float),0)
    if not np.isfinite(prices).all() or not np.isfinite(solar).all():raise ValueError('Nonfinite hourly prediction')
    total=float(solar.sum())
    if total<=1e-6:return float(baseline),True
    return float(np.dot(prices,solar)/total),False


def predict_day(models,daily,hour,day,baseline_name):
    row=daily.loc[[day]];hday=hour.loc[hour.delivery_date.eq(day.strftime('%Y-%m-%d'))]
    baseline=float(row[f'baseline_{baseline_name}'].iloc[0]);predictions={};hourly=[];fallback={}
    for family in ['ridge','xgb']:
        for track in ['control','weather']:
            cols=ARCHIVED if track=='control' else ARCHIVED+DAILY_WX
            name=f'daily_{family}_{track}';predictions[name]=float(models[name].predict(row[list(cols)].to_numpy(float))[0]);fallback[name]=False
        x=hday[list(HOUR_FEATURES)].to_numpy(float)
        price=models[f'hourly_{family}_price'].predict(x);solar=np.maximum(models[f'hourly_{family}_solar'].predict(x),0.)
        irradiance=hday[[f'ghi_{point}' for point in POINTS]]
        night=irradiance.notna().all(axis=1)&irradiance.le(0).all(axis=1);solar[night.to_numpy()]=0.
        name=f'hourly_{family}';predictions[name],fallback[name]=plug_in_capture(price,solar,baseline)
        hourly.append(pd.DataFrame({'interval_start_utc':hday.index,'delivery_date':day.strftime('%Y-%m-%d'),'model':name,'predicted_price':price,'predicted_solar_mwh':solar,
                                    'actual_price':hday.actual_price.to_numpy(),'actual_solar_mwh':hday.actual_solar.to_numpy(),'weather_available':hday.weather_available.to_numpy()}))
    predictions['blend_xgb']=(predictions['daily_xgb_weather']+predictions['hourly_xgb'])/2;fallback['blend_xgb']=fallback['hourly_xgb']
    return predictions,fallback,pd.concat(hourly,ignore_index=True)


def walk(daily,hour,dates,baseline_name='latest_weekly_blend'):
    records=[];components=[];models=None
    with threadpool_limits(limits=1):
        for n,day in enumerate(pd.DatetimeIndex(dates)):
            if n%7==0:models,training=fit_models(daily,hour,day)
            issued,feature_cutoff=issuance_and_cutoff(day)
            preds,fallback,hpred=predict_day(models,daily,hour,day,baseline_name);components.append(hpred)
            preds.update({name:float(daily.loc[day,f'baseline_{name}']) for name in BASES})
            for name,prediction in preds.items():
                history=training
                if name in BASES:
                    known=daily.loc[(daily.index<=feature_cutoff)&daily.actual.notna()]
                    history={'training_cutoff':feature_cutoff.strftime('%Y-%m-%d'),'n_train':len(known),
                             'last_training_label':known.index.max().strftime('%Y-%m-%d'),'n_price_hours':None,'n_solar_hours':None}
                records.append({'delivery_date':day.strftime('%Y-%m-%d'),'issued_at':issued.isoformat(),'model':name,'prediction':prediction,'actual':daily.loc[day,'actual'],
                    'feature_cutoff':feature_cutoff.strftime('%Y-%m-%d'),**history,'fallback':fallback.get(name,False),'weather_share':float(daily.loc[day,'weather_share'])})
            if (n+1)%28==0 or n+1==len(dates):print(f'Weather/hourly forecast dates: {n+1}/{len(dates)}',flush=True)
    return pd.DataFrame(records),pd.concat(components,ignore_index=True)


def verify_lock(root,lock):
    body={k:v for k,v in lock.items() if k!='lock_sha256'}
    if sha256(json.dumps(body,sort_keys=True).encode())!=lock['lock_sha256']:raise ValueError('Weather selection lock modified')
    if lock['protocol']!=PROTOCOL or lock['code_hashes']!=hashes(root):raise ValueError('Weather model/protocol changed after locking')
    if lock['software']!={name:version(name) for name in lock['software']}:raise ValueError('Weather experiment software changed')
    folder=root/'data/processed'/RUN
    for name,digest in lock['outputs'].items():
        if sha256((folder/name).read_bytes())!=digest:raise ValueError('Weather validation output changed')


def select(root):
    root=Path(root);folder=root/'data/processed'/RUN;folder.mkdir(parents=True,exist_ok=True);path=folder/'selection_lock.json'
    if path.exists():
        lock=json.loads(path.read_text());verify_lock(root,lock);print('Reusing weather lock',lock['lock_sha256'][:16],flush=True);return lock
    if list((root/'data/raw/caiso/fuel').glob('2026-1[01]-*.csv')):raise ValueError('Oct–Nov targets existed before the weather lock; cannot claim fresh acquisition')
    weather_raw=root/'data/raw/weather/hrrr/sfc'
    if weather_raw.exists() and any('20260930'<=p.name<='20261129' for p in weather_raw.iterdir() if p.is_dir()):
        raise ValueError('New-test forecast runs existed before the initial weather lock')
    daily,hour,inputs=build_inputs(root)
    daily.to_parquet(folder/'development_daily.parquet');hour.to_parquet(folder/'development_hourly.parquet')
    dates=pd.date_range(*VALIDATION,inclusive='left')
    baseline_rows=[{'model':name,'prediction':float(daily.loc[day,f'baseline_{name}']),'actual':daily.loc[day,'actual']}
                   for day in dates for name in BASES]
    base=score_table(pd.DataFrame(baseline_rows)).sort_values(['mae','model']).iloc[0].model
    print('Seven fixed learners and six baselines, weekly refits; 457 development forecast dates',flush=True)
    predictions,components=walk(daily,hour,dates,base)
    predictions.to_csv(folder/'validation_predictions.csv',index=False);components.to_parquet(folder/'validation_components.parquet')
    scores=score_table(predictions).sort_values(['mae','model']);scores.to_csv(folder/'validation_scores.csv',index=False)
    assert base==scores.loc[scores.model.isin(BASES)].iloc[0].model
    champ=scores.loc[scores.model.isin(MODELS)].iloc[0].model
    names=['development_daily.parquet','development_hourly.parquet','validation_predictions.csv','validation_components.parquet','validation_scores.csv']
    lock={'protocol':PROTOCOL,'selected_baseline':base,'selected_model':champ,'inputs':inputs,'locked_at_utc':datetime.now(timezone.utc).isoformat(),
          'code_hashes':hashes(root),'software':{name:version(name) for name in ['numpy','pandas','scikit-learn','xgboost','numcodecs','pyproj']},
          'outputs':{name:sha256((folder/name).read_bytes()) for name in names}}
    lock['lock_sha256']=sha256(json.dumps(lock,sort_keys=True).encode());path.write_text(json.dumps(lock,indent=2)+'\n')
    print('Weather choices locked BEFORE fresh acquisition:',base,champ,flush=True);return lock


def fetch_test(root,offline=False):
    root=Path(root);folder=root/'data/processed'/RUN;lock=json.loads((folder/'selection_lock.json').read_text());verify_lock(root,lock)
    quality=run_pipeline(root,*TEST,offline=offline)
    if quality['source_errors']:raise RuntimeError('New source errors; inspect quality before evaluation')
    acquire(root,*TEST,offline=offline)


def evaluate(root):
    root=Path(root);folder=root/'data/processed'/RUN;lock=json.loads((folder/'selection_lock.json').read_text());verify_lock(root,lock)
    daily,hour,inputs=build_inputs(root,test=True)
    if inputs['source_ids'][:-1]!=lock['inputs']['source_ids'] or inputs['weather_ids'][:1]!=lock['inputs']['weather_ids']:raise ValueError('Development input versions changed')
    # Verify every fresh raw target/forecast payload was acquired after selection.
    _,target=checked_hourly(root,*TEST);_,wxmeta=load_weather(root,*TEST)
    for item in target['raw_files']:
        path=root/'data/raw/caiso'/item['path'];meta=json.loads(path.with_suffix(path.suffix+'.json').read_text())
        if sha256(path.read_bytes())!=item['sha256'] or pd.Timestamp(meta['retrieved_at_utc'])<pd.Timestamp(lock['locked_at_utc']):raise ValueError('Fresh target provenance/order failed')
    for day in wxmeta['days']:
        for item in day['files']:
            path=root/'data/raw/weather/hrrr'/item['key']
            if sha256(path.read_bytes())!=item['sha256'] or pd.Timestamp(item['retrieved_at_utc'])<pd.Timestamp(lock['locked_at_utc']):raise ValueError('Fresh weather provenance/order failed')
    test,components=walk(daily,hour,pd.date_range(*TEST,inclusive='left'),lock['selected_baseline'])
    test.to_csv(folder/'test_predictions.csv',index=False);components.to_parquet(folder/'test_components.parquet')
    validation=pd.read_csv(folder/'validation_predictions.csv');validation['partition']='development';test['partition']='test'
    predictions=pd.concat([validation,test],ignore_index=True);predictions.to_csv(folder/'predictions.csv',index=False)
    score_table(predictions,('partition','model')).to_csv(folder/'scores.csv',index=False)
    predictions['month']=predictions.delivery_date.str[:7]
    monthly=score_table(predictions,('partition','month','model'));monthly.to_csv(folder/'monthly_scores.csv',index=False)
    scores=score_table(test).set_index('model');base,champ=lock['selected_baseline'],lock['selected_model']
    comparison=paired_bootstrap(test,base,champ);b=float(scores.loc[base,'mae']);m=float(scores.loc[champ,'mae']);gain=(b-m)/b*100
    month=monthly.loc[monthly.partition.eq('test')].pivot(index='month',columns='model',values='mae');wins=int((month[champ]<month[base]).sum())
    conclusion={'selected_baseline':base,'selected_model':champ,'baseline_mae':b,'model_mae':m,'mae_reduction_pct':gain,**comparison,
                'test_month_wins':wins,'criteria_met':bool(gain>=5 and comparison['ci95_low']>0 and wins==2),
                'calendar_days':61,'scored_days':int(scores.loc[base,'n']),'weather_mean_share':float(test.drop_duplicates('delivery_date').weather_share.mean()),
                'fallback_days':{name:int(group.fallback.sum()) for name,group in test.groupby('model')},'target_dataset_id':target['dataset_id'],'weather_dataset_id':wxmeta['dataset_id']}
    (folder/'conclusion.json').write_text(json.dumps(conclusion,indent=2)+'\n');daily.to_parquet(folder/'all_daily.parquet');hour.to_parquet(folder/'all_hourly.parquet')
    names=['test_predictions.csv','test_components.parquet','predictions.csv','scores.csv','monthly_scores.csv','conclusion.json','all_daily.parquet','all_hourly.parquet']
    identity={'lock_sha256':lock['lock_sha256'],'code_hashes':hashes(root),'inputs':inputs,'outputs':{name:sha256((folder/name).read_bytes()) for name in names}}
    manifest={**identity,'experiment_id':sha256(json.dumps(identity,sort_keys=True).encode())[:16]}
    (folder/'experiment_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print('Weather experiment',manifest['experiment_id'],json.dumps(conclusion),flush=True)
    return manifest
