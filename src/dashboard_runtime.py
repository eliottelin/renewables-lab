"""Refresh editable UI helpers when a long-running Streamlit process caches imports."""
from importlib import import_module,reload
from pathlib import Path
from hashlib import sha256
from threading import RLock

_versions=globals().get('_versions',{})
_lock=globals().get('_lock',RLock())
_ALLOWED={'src.m3_extended_dashboard','src.m3_dashboard','src.m3_replay_dashboard','src.m3_replay','src.training_lab','src.training_lab_dashboard','src.live_forecast','src.wind_forecast','src.battery_dashboard','src.wind_dashboard'}


def ui_module(name):
    if name not in _ALLOWED:raise ValueError('Only dashboard/replay helpers may be refreshed; frozen model code is excluded')
    with _lock:
        module=import_module(name)
        digest=sha256(Path(module.__file__).read_bytes()).hexdigest()
        if _versions.get(name)!=digest:
            module=reload(module)
            _versions[name]=digest
        return module
