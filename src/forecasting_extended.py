"""Finite M3 extension; independent immutable lock, old M3 preserved.

Past actual features are explicitly conditional on archived D-3 readiness.
"""
from datetime import datetime, timezone
from importlib.metadata import version
import json
from pathlib import Path
import warnings

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor, HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge, ElasticNet
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVR
from threadpoolctl import threadpool_limits
# Import sklearn's OpenMP-using estimators first; its wheel supplies libomp on macOS.
from xgboost import XGBRegressor

from src.caiso_pipeline import TZ,sha256,run_pipeline
from src.forecasting import calendar_features,daily_outcomes,issuance_and_cutoff,baseline_values,score_table,paired_bootstrap,BASELINES

RUN='m3_extended_v1'
HISTORY=('2023-10-01','2025-01-01')
TEST=('2026-04-01','2026-10-01')
VALIDATION=('2025-01-01','2026-04-01')
CALENDAR=('doy_sin','doy_cos','dow_sin','dow_cos','is_weekend','delivery_hours','doy_sin2','doy_cos2','year_trend')
BASES=BASELINES+('ewm_7','latest_weekly_blend')
LAG_COLUMNS=tuple([f'capture_lag{n}' for n in [3,4,7,14,21,28]]+
    [f'capture_{stat}{n}_lag3' for n in [7,14,28] for stat in ['mean','std']]+
    ['capture_min7_lag3','capture_max7_lag3','capture_change3_7']+
    [f'{name}_lag{n}' for name in ['flat_price','actual_export_mwh'] for n in [3,7]]+
    [f'baseline_{name}' for name in BASES])
ARCHIVED=CALENDAR+LAG_COLUMNS
PROTOCOL={'run':RUN,'history':list(HISTORY),'validation':list(VALIDATION),'test':list(TEST),
 'issue':'08:00 Pacific D-1','cutoff_days':3,'refit':'daily','features_calendar':list(CALENDAR),
 'features_archived':list(ARCHIVED),'availability':'Conditional archived D-3 readiness/revision assumption; no certified point-in-time vintages',
 'bootstrap_repetitions':2000,'bootstrap_block_days':7,'material_skill_pct':5,'validation_month_wins':10,'test_month_wins':4,
 'seed':2025,'ensemble':'equal mean of validation-best representatives of three best distinct archived families'}


def code_hashes(root):
    return {name:sha256((root/name).read_bytes()) for name in ['src/forecasting_extended.py','src/forecasting.py','src/caiso_pipeline.py','src/market_value.py']}


def baseline_extended(history,day):
    result=baseline_values(history,day);valid=history.dropna()
    result['ewm_7']=float(valid.ewm(halflife=7,adjust=False).mean().iloc[-1])
    result['latest_weekly_blend']=(result['last_available']+result['weekly_persistence'])/2
    return result


def features(outcomes):
    """Only causal calendar-grid shifts; target fields remain separate."""
    if outcomes.index.has_duplicates:raise ValueError('Duplicate delivery dates')
    result=outcomes.reindex(pd.date_range(outcomes.index.min(),outcomes.index.max(),freq='D')).copy()
    cal=calendar_features(result.index)
    for name in cal:result[name]=cal[name]
    result['doy_sin2']=2*result.doy_sin*result.doy_cos
    result['doy_cos2']=result.doy_cos**2-result.doy_sin**2
    result['year_trend']=(result.index-pd.Timestamp('2023-01-01')).days/365.25
    for lag in [3,4,7,14,21,28]:result[f'capture_lag{lag}']=result.actual.shift(lag)
    delayed=result.actual.shift(3)
    for window in [7,14,28]:
        result[f'capture_mean{window}_lag3']=delayed.rolling(window,min_periods=window).mean()
        result[f'capture_std{window}_lag3']=delayed.rolling(window,min_periods=window).std(ddof=0)
    result['capture_min7_lag3']=delayed.rolling(7,min_periods=7).min()
    result['capture_max7_lag3']=delayed.rolling(7,min_periods=7).max()
    result['capture_change3_7']=result.capture_lag3-result.capture_lag7
    for name in ['flat_price','actual_export_mwh']:
        for lag in [3,7]:result[f'{name}_lag{lag}']=result[name].shift(lag)
    for name in BASES:result[f'baseline_{name}']=np.nan
    for day in result.index:
        past=result.loc[result.index<=day-pd.DateOffset(days=3),'actual']
        if past.notna().any():
            for name,value in baseline_extended(past,day).items():result.loc[day,f'baseline_{name}']=value
    return result


def matrix(frame,track):
    if track not in ['calendar','archived']:raise ValueError('Unknown audited feature set')
    cols=CALENDAR if track=='calendar' else ARCHIVED
    values=frame.loc[:,list(cols)].to_numpy(dtype=float)
    if np.isinf(values).any():raise ValueError('Infinite features')
    return values


def candidate_grid():
    configs={name:{'family':'baseline','track':'baseline','window':None} for name in BASES}
    for window in [365,730,None]:
        label=window or 'all'
        configs[f'calendar_ridge_w{label}']={'family':'ridge','track':'calendar','window':window,'alpha':100}
        for alpha in [1,10,100]:
            configs[f'ridge_a{alpha}_w{label}']={'family':'ridge','track':'archived','window':window,'alpha':alpha}
    for alpha in [.1,1]:configs[f'elastic_a{alpha}']={'family':'elastic','track':'archived','window':730,'alpha':alpha}
    configs['forest_w730']={'family':'forest','track':'archived','window':730,'depth':5}
    for window in [365,730]:
        configs[f'hist_w{window}']={'family':'hist','track':'archived','window':window}
        for depth in [2,3]:configs[f'xgb_d{depth}_w{window}']={'family':'xgb','track':'archived','window':window,'depth':depth}
        configs[f'residual_xgb_w{window}']={'family':'residual_xgb','track':'archived','window':window,'depth':2}
    for c in [10,50]:configs[f'svr_c{c}']={'family':'svr','track':'archived','window':730,'C':c}
    return configs


def estimator(config):
    family=config['family']
    if family=='ridge':model=Ridge(alpha=config['alpha'])
    elif family=='elastic':model=ElasticNet(alpha=config['alpha'],l1_ratio=.5,max_iter=10000,tol=1e-4,random_state=2025)
    elif family=='svr':model=SVR(C=config['C'],epsilon=1,kernel='rbf',gamma='scale')
    elif family=='forest':model=RandomForestRegressor(n_estimators=100,max_depth=config['depth'],min_samples_leaf=10,random_state=2025,n_jobs=1)
    elif family=='hist':model=HistGradientBoostingRegressor(max_iter=150,max_leaf_nodes=7,learning_rate=.05,l2_regularization=10,min_samples_leaf=15,early_stopping=False,random_state=2025)
    elif family in ['xgb','residual_xgb']:model=XGBRegressor(n_estimators=200,max_depth=config['depth'],learning_rate=.05,min_child_weight=10,reg_lambda=10,subsample=.8,colsample_bytree=.8,objective='reg:squarederror',tree_method='hist',random_state=2025,n_jobs=1)
    else:raise ValueError('Unknown family')
    # Even trees use the same training-only imputation; scaling is needed for penalized/kernel models.
    return make_pipeline(SimpleImputer(strategy='median',keep_empty_features=True),StandardScaler(),model)


def fit_predict(frame,day,config):
    _,cutoff=issuance_and_cutoff(day)
    train=frame.loc[(frame.index<=cutoff)&frame.actual.notna()]
    if config['window'] is not None:train=train.loc[train.index>=cutoff-pd.DateOffset(days=config['window']-1)]
    if len(train)<120:raise ValueError('Insufficient historical training targets')
    if config['family']=='residual_xgb':train=train.loc[train.baseline_trailing_7.notna()]
    model=estimator(config)
    y=train.actual.to_numpy()
    if config['family']=='residual_xgb':y=y-train.baseline_trailing_7.to_numpy()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        model.fit(matrix(train,config['track']),y)
    issues=[str(w.message) for w in caught if 'converg' in str(w.message).lower()]
    if issues:raise RuntimeError('Model failed to converge: '+issues[0])
    prediction=float(model.predict(matrix(frame.loc[[day]],config['track']))[0])
    if config['family']=='residual_xgb':prediction+=float(frame.loc[day,'baseline_trailing_7'])
    if not np.isfinite(prediction):raise ValueError('Nonfinite prediction')
    return prediction,len(train),train.index.max()


def walk(frame,dates,configs,progress=True):
    if frame.index.has_duplicates or not frame.index.is_monotonic_increasing:raise ValueError('Require unique chronological daily grid')
    rows=[]
    with threadpool_limits(limits=1):
        for number,day in enumerate(pd.DatetimeIndex(dates),1):
            issued,cutoff=issuance_and_cutoff(day)
            eligible=frame.loc[(frame.index<=cutoff)&frame.actual.notna()]
            for name,config in configs.items():
                if config['family']=='baseline':
                    pred=float(frame.loc[day,f'baseline_{name}']);count=len(eligible);last=eligible.index.max()
                else:pred,count,last=fit_predict(frame,day,config)
                rows.append({'delivery_date':day.strftime('%Y-%m-%d'),'issued_at':issued.isoformat(),'model':name,
                    'family':config['family'],'track':config['track'],'window_days':config['window'],
                    'prediction':pred,'actual':frame.loc[day,'actual'],'training_cutoff':cutoff.strftime('%Y-%m-%d'),
                    'last_training_label':last.strftime('%Y-%m-%d'),'n_train':count})
            if progress and (number%15==0 or number==len(dates)):print(f'Forecast dates: {number}/{len(dates)}; candidates {len(configs)}',flush=True)
    return pd.DataFrame(rows)


def checked_hourly(root,start,end):
    folder=root/'data/processed'/f'{start}_{end}'
    manifest=json.loads((folder/'manifest.json').read_text())
    if sha256((folder/'hourly.parquet').read_bytes())!=manifest['hourly_parquet_sha256']:raise ValueError('Hourly input checksum changed')
    return pd.read_parquet(folder/'hourly.parquet'),manifest


def development(root):
    frames=[];metadata=[]
    for start,end in [HISTORY,('2025-01-01','2026-01-01'),('2026-01-01','2026-04-01')]:
        hourly,manifest=checked_hourly(root,start,end);frames.append(hourly);metadata.append(manifest)
    hourly=pd.concat(frames).sort_index()
    if hourly.index.has_duplicates:raise ValueError('Overlapping input hours')
    return features(daily_outcomes(hourly)),metadata


def lock_verify(root,lock):
    body={k:v for k,v in lock.items() if k!='lock_sha256'}
    if sha256(json.dumps(body,sort_keys=True).encode())!=lock['lock_sha256']:raise ValueError('Extended selection lock changed')
    if lock['protocol']!=PROTOCOL or lock['code_hashes']!=code_hashes(root):raise ValueError('Frozen protocol/code changed after selection')
    if lock['software']!={name:version(name) for name in ['numpy','pandas','scikit-learn','xgboost']}:raise ValueError('Locked software changed')
    folder=root/'data/processed'/RUN
    for name,digest in lock['outputs'].items():
        if sha256((folder/name).read_bytes())!=digest:raise ValueError('Validation artifact changed: '+name)


def ensemble_rows(predictions,members,name='ensemble'):
    # Require every member on each date; never average over whichever happened to be present.
    subset=predictions.loc[predictions.model.isin(members)]
    wide=subset.pivot(index='delivery_date',columns='model',values='prediction').reindex(columns=members)
    if wide.isna().any().any():raise ValueError('Incomplete ensemble members')
    template=subset.loc[subset.model.eq(members[0])].set_index('delivery_date').copy()
    template['prediction']=wide.mean(axis=1);template['model']=name;template['family']='ensemble';template['track']='archived'
    template['window_days']=np.nan
    # Its members can use different window lengths; report ranges separately in lock/configs.
    template['n_train']=subset.groupby('delivery_date').n_train.min()
    return template.reset_index()


def select(root):
    root=Path(root);folder=root/'data/processed'/RUN;folder.mkdir(parents=True,exist_ok=True)
    path=folder/'selection_lock.json'
    if path.exists():
        lock=json.loads(path.read_text());lock_verify(root,lock);print('Reusing extended lock',lock['lock_sha256'][:16],flush=True);return lock
    if any((root/'data/raw/caiso/fuel').glob('2026-0[4-9]-*.csv')):raise ValueError('New test files exist before initial selection lock')
    frame,metadata=development(root)
    frame.to_csv(folder/'development_features.csv',index_label='delivery_date')
    configs=candidate_grid()
    print('Extended development: 455 dates,',len(configs),'fixed candidates',flush=True)
    predictions=walk(frame,pd.date_range(*VALIDATION,inclusive='left'),configs)
    scores=score_table(predictions).sort_values(['mae','model'])
    enriched=scores.merge(pd.DataFrame.from_dict(configs,orient='index').rename_axis('model').reset_index(),on='model')
    base=enriched.loc[enriched.family.eq('baseline')].iloc[0].model
    calendar=enriched.loc[enriched.track.eq('calendar')].iloc[0].model
    archived=enriched.loc[enriched.track.eq('archived')]
    representatives=archived.sort_values(['mae','model']).groupby('family',sort=False).head(1)
    members=representatives.head(3).model.tolist()
    predictions=pd.concat([predictions,ensemble_rows(predictions,members)],ignore_index=True)
    ensemble_score=score_table(predictions.loc[predictions.model.eq('ensemble')]).iloc[0]
    champion='ensemble' if ensemble_score.mae<float(representatives.iloc[0].mae) else representatives.iloc[0].model
    predictions.to_csv(folder/'validation_predictions.csv',index=False)
    score_table(predictions).sort_values(['mae','model']).to_csv(folder/'validation_scores.csv',index=False)
    enriched.to_csv(folder/'candidate_scores_and_configs.csv',index=False)
    audit=[]
    for name in ARCHIVED:
        audit.append({'feature':name,'track':'calendar' if name in CALENDAR else 'conditional_archived',
            'latest_information':'known before issuance' if name in CALENDAR else 'D-3 or earlier',
            'vintage_status':'deterministic' if name in CALENDAR else PROTOCOL['availability']})
    audit.append({'feature':'next-day weather / official forecast','track':'excluded','latest_information':'original issue/revision timestamp absent in probe','vintage_status':'do not infer publication time'})
    pd.DataFrame(audit).to_csv(folder/'feature_audit.csv',index=False)
    output_names=['development_features.csv','validation_predictions.csv','validation_scores.csv','candidate_scores_and_configs.csv','feature_audit.csv']
    lock={'protocol':PROTOCOL,'configs':configs,'selected_baseline':base,'selected_calendar':calendar,'selected_archived':champion,
        'family_representatives':representatives.model.tolist(),'ensemble_members':members,'code_hashes':code_hashes(root),
        'software':{name:version(name) for name in ['numpy','pandas','scikit-learn','xgboost']},
        'input_ids':[item['dataset_id'] for item in metadata],'locked_at_utc':datetime.now(timezone.utc).isoformat(),
        'outputs':{name:sha256((folder/name).read_bytes()) for name in output_names}}
    lock['lock_sha256']=sha256(json.dumps(lock,sort_keys=True).encode());path.write_text(json.dumps(lock,indent=2)+'\n')
    print('Extended choices locked before new test:',base,calendar,champion,'ensemble',members,flush=True)
    return lock


def fetch_test(root,offline=False):
    root=Path(root);lock=json.loads((root/'data/processed'/RUN/'selection_lock.json').read_text());lock_verify(root,lock)
    result=run_pipeline(root,*TEST,offline=offline)
    if result['source_errors']:raise RuntimeError('Test source errors: inspect quality report before scoring')
    return result


def evaluate(root):
    root=Path(root);folder=root/'data/processed'/RUN
    lock=json.loads((folder/'selection_lock.json').read_text());lock_verify(root,lock)
    frame,metadata=development(root)
    if [item['dataset_id'] for item in metadata]!=lock['input_ids']:raise ValueError('Development inputs changed')
    hourly,testmeta=checked_hourly(root,*TEST);retrieved=[]
    for item in testmeta['raw_files']:
        path=root/'data/raw/caiso'/item['path']
        if sha256(path.read_bytes())!=item['sha256']:raise ValueError('Test raw changed')
        sidecar=json.loads(path.with_suffix(path.suffix+'.json').read_text());stamp=sidecar['retrieved_at_utc']
        if pd.Timestamp(stamp)<pd.Timestamp(lock['locked_at_utc']):raise ValueError('New test retrieval predates lock')
        retrieved.append(stamp)
    frame=features(pd.concat([frame.loc[:,['actual','actual_export_mwh','actual_has_negative_prices','flat_price','actual_load_mw']],daily_outcomes(hourly)]))
    chosen=list(dict.fromkeys(list(BASES)+[lock['selected_calendar']]+lock['family_representatives']))
    configs={name:lock['configs'][name] for name in chosen}
    test=walk(frame,pd.date_range(*TEST,inclusive='left'),configs)
    test=pd.concat([test,ensemble_rows(test,lock['ensemble_members'])],ignore_index=True)
    validation=pd.read_csv(folder/'validation_predictions.csv');validation=validation.loc[validation.model.isin(chosen+['ensemble'])].copy()
    test['partition']='test';validation['partition']='development'
    predictions=pd.concat([validation,test],ignore_index=True)
    predictions.to_csv(folder/'predictions.csv',index=False)
    scores=score_table(predictions,('partition','model'));scores.to_csv(folder/'scores.csv',index=False)
    predictions['month']=predictions.delivery_date.str[:7]
    monthly=score_table(predictions,('partition','month','model'));monthly.to_csv(folder/'monthly_scores.csv',index=False)
    # Controlled history/feature comparison: same alpha=100 and identical dates, development only.
    all_validation=pd.read_csv(folder/'validation_predictions.csv')
    control_names=[f'{prefix}_w{length}' for prefix in ['calendar_ridge','ridge_a100'] for length in [365,730,'all']]
    controls=score_table(all_validation.loc[all_validation.model.isin(control_names)])
    controls['feature_track']=controls.model.map(lambda s:'calendar' if s.startswith('calendar') else 'conditional_archived')
    controls['history_window']=controls.model.str.split('_w').str[-1]
    controls.to_csv(folder/'history_feature_comparison.csv',index=False)
    threshold=float(frame.loc[frame.index<=pd.Timestamp('2026-03-29'),'actual_export_mwh'].quantile(.75))
    regimes=[];coverage=[]
    for partition,group in predictions.groupby('partition'):
        days=pd.to_datetime(group.delivery_date);outcomes=frame.reindex(days)
        season=np.array(['DJF' if d.month in [12,1,2] else 'MAM' if d.month in [3,4,5] else 'JJA' if d.month in [6,7,8] else 'SON' for d in days])
        masks={'negative_daily_capture':group.actual.lt(0).to_numpy(),'nonnegative_daily_capture':group.actual.ge(0).to_numpy(),
               'any_negative_hourly_price':outcomes.actual_has_negative_prices.fillna(False).to_numpy(dtype=bool),
               'high_solar_output':outcomes.actual_export_mwh.ge(threshold).to_numpy()}
        masks.update({f'season_{label}':season==label for label in ['DJF','MAM','JJA','SON']})
        for regime,mask in masks.items():
            selected=group.loc[mask];coverage.append({'partition':partition,'regime':regime,'unique_scored_days':selected.loc[selected.actual.notna(),'delivery_date'].nunique()})
            if len(selected):
                table=score_table(selected);table['partition']=partition;table['regime']=regime;regimes.append(table)
    pd.concat(regimes,ignore_index=True).to_csv(folder/'error_slices.csv',index=False)
    pd.DataFrame(coverage).to_csv(folder/'regime_coverage.csv',index=False)
    sign=[]
    for name,group in test.groupby('model'):
        group=group.loc[group.actual.notna()];negative=group.actual.lt(0);predicted=group.prediction.lt(0)
        tp=int((negative&predicted).sum());fp=int((~negative&predicted).sum());fn=int((negative&~predicted).sum())
        sign.append({'model':name,'n':len(group),'actual_negative_days':int(negative.sum()),'predicted_negative_days':int(predicted.sum()),
            'sign_accuracy':float((negative==predicted).mean()),'negative_recall':tp/(tp+fn) if tp+fn else np.nan,'negative_precision':tp/(tp+fp) if tp+fp else np.nan})
    pd.DataFrame(sign).to_csv(folder/'negative_sign_scores.csv',index=False)
    base,champ=lock['selected_baseline'],lock['selected_archived']
    comparison=paired_bootstrap(test,base,champ)
    test_scores=scores.loc[scores.partition.eq('test')].set_index('model')
    base_mae=float(test_scores.loc[base,'mae']);champ_mae=float(test_scores.loc[champ,'mae']);skill=(base_mae-champ_mae)/base_mae*100
    wins={}
    for partition in ['development','test']:
        wide=monthly.loc[monthly.partition.eq(partition)].pivot(index='month',columns='model',values='mae')
        wins[partition]=int((wide[champ]<wide[base]).sum())
    conclusion={'selected_baseline':base,'selected_calendar':lock['selected_calendar'],'selected_archived':champ,
        'baseline_test_mae':base_mae,'champion_test_mae':champ_mae,'mae_reduction_pct':skill,**comparison,
        'validation_month_wins':wins['development'],'validation_months':15,'test_month_wins':wins['test'],'test_months':6,
        'criteria_met':bool(skill>=5 and comparison['ci95_low']>0 and wins['development']>=10 and wins['test']>=4),
        'availability':PROTOCOL['availability'],'first_test_retrieval_utc':min(retrieved),'high_output_threshold_mwh':threshold,
        'test_calendar_days':183,'test_scored_days':int(test_scores.loc[base,'n'])}
    (folder/'conclusion.json').write_text(json.dumps(conclusion,indent=2)+'\n')
    frame.to_csv(folder/'all_features_and_outcomes.csv',index_label='delivery_date')
    outputs=['predictions.csv','scores.csv','monthly_scores.csv','history_feature_comparison.csv','error_slices.csv','regime_coverage.csv','negative_sign_scores.csv','conclusion.json','all_features_and_outcomes.csv']
    identity={'selection_lock_sha256':lock['lock_sha256'],'holdout_dataset_id':testmeta['dataset_id'],
        'code_hashes':code_hashes(root),'software':lock['software'],'outputs':{name:sha256((folder/name).read_bytes()) for name in outputs}}
    manifest={**identity,'experiment_id':sha256(json.dumps(identity,sort_keys=True).encode())[:16]}
    (folder/'experiment_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print('Extended experiment',manifest['experiment_id'],json.dumps(conclusion),flush=True)
    return manifest
