"""Read-only checksummed extended forecast bundle; no model imports."""
import json
from pathlib import Path
import pandas as pd
from src.caiso_pipeline import sha256
RUN='m3_extended_v1'

def load_extended(root):
    root=Path(root);folder=root/'data/processed'/RUN
    lock=json.loads((folder/'selection_lock.json').read_text())
    manifest=json.loads((folder/'experiment_manifest.json').read_text())
    body={k:v for k,v in lock.items() if k!='lock_sha256'}
    if sha256(json.dumps(body,sort_keys=True).encode())!=lock['lock_sha256'] or lock['lock_sha256']!=manifest['selection_lock_sha256']:
        raise ValueError('Extended selection lock changed')
    for name,digest in manifest['code_hashes'].items():
        if sha256((root/name).read_bytes())!=digest:raise ValueError('Extended forecast code changed: '+name)
    for name,digest in {**lock['outputs'],**manifest['outputs']}.items():
        if sha256((folder/name).read_bytes())!=digest:raise ValueError('Extended forecast artifact changed: '+name)
    names=['predictions','scores','monthly_scores','history_feature_comparison','error_slices','regime_coverage','negative_sign_scores','feature_audit','candidate_scores_and_configs']
    tables={name:pd.read_csv(folder/f'{name}.csv') for name in names}
    return tables,lock,json.loads((folder/'conclusion.json').read_text()),manifest
