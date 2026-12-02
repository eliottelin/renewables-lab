"""On-demand fitting of frozen configurations for a historical delivery day.

No network, writes, new hyperparameters, or live-next-day claims.
"""
from pathlib import Path
import numpy as np
import pandas as pd
from src.m3_extended_artifacts import load_extended


def replay_models(lock):
    return list(dict.fromkeys([*lock['family_representatives'],lock['selected_calendar'],'ensemble']))


def eligible_frame(outcomes,day):
    """Remove unreleased actuals before constructing any features."""
    from src.forecasting import issuance_and_cutoff
    from src.forecasting_extended import features
    day=pd.Timestamp(day);_,cutoff=issuance_and_cutoff(day)
    frame=outcomes.loc[outcomes.index<=day,['actual','flat_price','actual_export_mwh']].copy()
    if day not in frame.index:raise ValueError('Delivery date is not present in the historical data')
    frame.loc[frame.index>cutoff,:]=np.nan
    return features(frame)


def run_replay(root,day,model):
    """Actually fit now, then verify against the saved historical prediction."""
    from threadpoolctl import threadpool_limits
    from src.forecasting import issuance_and_cutoff
    from src.forecasting_extended import fit_predict,lock_verify,TEST
    root=Path(root);tables,lock,_,manifest=load_extended(root);lock_verify(root,lock)
    day=pd.Timestamp(day)
    if day.tz is not None or day!=day.normalize() or not pd.Timestamp(TEST[0])<=day<pd.Timestamp(TEST[1]):
        raise ValueError('Choose a Pacific delivery date from April 1 through September 30, 2026')
    if model not in replay_models(lock):raise ValueError('Choose a model configuration from the locked experiment')
    # load_extended verified this daily dataset's hash. Round-trip parsing preserves
    # float64 values; rebuilding hourly source aggregation on each click is unnecessary.
    outcomes=pd.read_csv(root/'data/processed/m3_extended_v1/all_features_and_outcomes.csv',
                         index_col='delivery_date',parse_dates=True,float_precision='round_trip')
    frame=eligible_frame(outcomes,day)
    members=lock['ensemble_members'] if model=='ensemble' else [model]
    fitted=[]
    with threadpool_limits(limits=1):
        for member in members:
            prediction,count,last=fit_predict(frame,day,lock['configs'][member])
            fitted.append({'model':member,'prediction':prediction,'n_train':count,'last_training_label':last.strftime('%Y-%m-%d')})
    prediction=float(np.mean([item['prediction'] for item in fitted]))
    day_text=day.strftime('%Y-%m-%d')
    saved=tables['predictions'].loc[lambda f:f.partition.eq('test')&f.delivery_date.eq(day_text)].set_index('model')
    expected=float(saved.loc[model,'prediction'])
    if not np.isclose(prediction,expected,atol=1e-7,rtol=0):raise ValueError('Replay does not match the saved experiment; inspect input/environment versions')
    issued,cutoff=issuance_and_cutoff(day)
    history=frame.loc[(frame.index<=cutoff)&frame.actual.notna(),'actual'].tail(90)
    return {'model':model,'delivery_date':day_text,'issued_at':issued.isoformat(),'training_cutoff':cutoff.strftime('%Y-%m-%d'),
            'prediction':prediction,'baseline_prediction':float(saved.loc[lock['selected_baseline'],'prediction']),
            'actual':float(saved.loc[model,'actual']),'n_train':min(item['n_train'] for item in fitted),
            'members':fitted,'history_dates':history.index.strftime('%Y-%m-%d').tolist(),'history_values':history.tolist(),
            'matches_saved_prediction':True,'experiment_id':manifest['experiment_id']}


def run_weather_replay(root,day,model):
    """Replay the new weekly-fit study without fetching data or changing settings."""
    from threadpoolctl import threadpool_limits
    from src.weather_artifacts import load_study
    from src.forecasting_weather import MODELS,TEST,fit_models,predict_day,verify_lock
    from src.forecasting import issuance_and_cutoff
    root=Path(root);tables,lock,_,manifest=load_study(root);verify_lock(root,lock);day=pd.Timestamp(day)
    if day.tz is not None or day!=day.normalize() or not pd.Timestamp(TEST[0])<=day<pd.Timestamp(TEST[1]):raise ValueError('Choose an October–November 2026 delivery date')
    if model not in MODELS:raise ValueError('Choose one of the fixed weather/hourly models')
    folder=root/'data/processed/m3_weather_v1';daily=pd.read_parquet(folder/'all_daily.parquet');hour=pd.read_parquet(folder/'all_hourly.parquet')
    issued,feature_cutoff=issuance_and_cutoff(day);daily=daily.loc[daily.index<=day].copy();hour=hour.loc[hour.delivery_date.le(day.strftime('%Y-%m-%d'))].copy()
    # Stored feature columns are already causal and hash-verified. Remove later labels before fitting.
    daily.loc[daily.index>feature_cutoff,'actual']=np.nan
    hour.loc[hour.delivery_date.gt(feature_cutoff.strftime('%Y-%m-%d')),['actual_price','actual_solar']]=np.nan
    anchor=pd.Timestamp(TEST[0])+pd.Timedelta(days=((day-pd.Timestamp(TEST[0])).days//7)*7)
    with threadpool_limits(limits=1):
        models,training=fit_models(daily,hour,anchor)
        predicted,_,_=predict_day(models,daily,hour,day,lock['selected_baseline'])
    saved=tables['predictions'].loc[lambda f:f.partition.eq('test')&f.delivery_date.eq(day.strftime('%Y-%m-%d'))].set_index('model')
    value=float(predicted[model])
    if not np.isclose(value,float(saved.loc[model,'prediction']),atol=1e-7,rtol=0):raise ValueError('Weather replay differs from the saved experiment')
    history=daily.loc[daily.index<=feature_cutoff,'actual'].dropna().tail(90)
    return {'model':model,'delivery_date':day.strftime('%Y-%m-%d'),'issued_at':issued.isoformat(),'training_cutoff':training['training_cutoff'],
            'feature_cutoff':feature_cutoff.strftime('%Y-%m-%d'),'prediction':value,'baseline_prediction':float(saved.loc[lock['selected_baseline'],'prediction']),
            'actual':float(saved.loc[model,'actual']),'n_train':training['n_solar_hours'] if model.startswith('hourly_') else training['n_train'],
            'training_unit':'hours' if model.startswith('hourly_') else 'days','members':[{'model':model,**training,'refit_date':anchor.strftime('%Y-%m-%d')}],
            'history_dates':history.index.strftime('%Y-%m-%d').tolist(),'history_values':history.tolist(),'matches_saved_prediction':True,'experiment_id':manifest['experiment_id']}
