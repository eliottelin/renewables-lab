"""Merge validated cached SP15 history with the multi-hub market study."""
import json
from pathlib import Path
import pandas as pd
from src.caiso_pipeline import sha256


def source_paths(root):
    folder=Path(root)/'data/processed'
    candidates=list(folder.glob('*/manifest.json'))+list((folder/'live_workspace/data/processed').glob('*/manifest.json'))
    return sorted(path for path in candidates if (path.parent/'hourly.parquet').exists())


def market_history(root,base):
    frames=[]
    for path in source_paths(root):
        manifest=json.loads(path.read_text());source=path.parent/'hourly.parquet'
        if 'hourly_parquet_sha256' not in manifest:continue
        if sha256(source.read_bytes())!=manifest['hourly_parquet_sha256']:raise ValueError('Market source checksum mismatch: '+str(path.parent.name))
        frame=pd.read_parquet(source)
        if 'lmp_usd_per_mwh' not in frame:continue
        frame['SP15']=frame.lmp_usd_per_mwh
        for col in ['NP15','ZP26','load_mw']:
            if col not in frame:frame[col]=float('nan')
        frames.append(frame)
    frames.append(base)
    merged=pd.concat(frames).sort_index(kind='stable')
    return merged.loc[~merged.index.duplicated(keep='last')]
