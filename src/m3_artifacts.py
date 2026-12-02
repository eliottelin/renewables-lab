"""Read-only, integrity-checked forecast artifacts; no model fitting imports."""
import json
from pathlib import Path
import pandas as pd
from src.caiso_pipeline import sha256

RUN='m3_2025_2026'
def load_m3(root):
    folder=Path(root)/'data/processed'/RUN
    manifest=json.loads((folder/'experiment_manifest.json').read_text())
    lock=json.loads((folder/'selection_lock.json').read_text())
    body={k:v for k,v in lock.items() if k!='lock_sha256'}
    if sha256(json.dumps(body,sort_keys=True).encode())!=lock['lock_sha256'] or manifest['selection_lock_sha256']!=lock['lock_sha256']:
        raise ValueError('Forecast selection lock changed')
    if sha256((Path(root)/'src/forecasting.py').read_bytes())!=manifest['forecast_code_sha256']:
        raise ValueError('Forecast code changed since evaluation')
    for name,digest in {**lock['validation_outputs'],**manifest['outputs']}.items():
        if sha256((folder/name).read_bytes())!=digest:raise ValueError(f'Forecast artifact changed: {name}')
    tables={name:pd.read_csv(folder/f'{name}.csv') for name in ['predictions','scores','monthly_scores','error_slices','ridge_coefficients','forest_importance','feature_audit','selection_scores']}
    return tables,lock,json.loads((folder/'conclusion.json').read_text()),manifest
