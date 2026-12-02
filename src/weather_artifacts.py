"""Read-only validated weather/hourly study artifacts, without fitting imports."""
import json
from pathlib import Path
import pandas as pd
from src.caiso_pipeline import sha256
RUN='m3_weather_v1'


def load_study(root):
    root=Path(root);folder=root/'data/processed'/RUN
    lock=json.loads((folder/'selection_lock.json').read_text());manifest=json.loads((folder/'experiment_manifest.json').read_text())
    body={k:v for k,v in lock.items() if k!='lock_sha256'}
    if sha256(json.dumps(body,sort_keys=True).encode())!=lock['lock_sha256'] or manifest['lock_sha256']!=lock['lock_sha256']:raise ValueError('Weather study selection lock changed')
    for name,digest in manifest['code_hashes'].items():
        if sha256((root/name).read_bytes())!=digest:raise ValueError('Weather model code changed: '+name)
    for name,digest in {**lock['outputs'],**manifest['outputs']}.items():
        if sha256((folder/name).read_bytes())!=digest:raise ValueError('Weather study file changed: '+name)
    tables={name:pd.read_csv(folder/f'{name}.csv') for name in ['predictions','scores','monthly_scores','validation_scores']}
    tables['components']=pd.read_parquet(folder/'test_components.parquet')
    return tables,lock,json.loads((folder/'conclusion.json').read_text()),manifest


LABELS={'daily_ridge_control':'Daily ridge: past values','daily_xgb_control':'Daily XGBoost: past values',
'daily_ridge_weather':'Daily ridge + weather','daily_xgb_weather':'Weather XGBoost','hourly_ridge':'Hourly price + solar: ridge',
'hourly_xgb':'Hourly price + solar: XGBoost','blend_xgb':'Daily/hourly XGBoost blend',
'last_available':'Latest value','weekly_persistence':'Last week','trailing_7':'Recent average','weekday_seasonal':'Same weekday',
'ewm_7':'Weighted recent average','latest_weekly_blend':'Recent + weekly blend'}
