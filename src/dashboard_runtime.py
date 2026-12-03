"""Refresh editable UI helpers when a long-running Streamlit process caches imports."""
from importlib import import_module,reload
from pathlib import Path
from hashlib import sha256
from threading import RLock

_versions=globals().get('_versions',{})
_lock=globals().get('_lock',RLock())
_ALLOWED={'src.m3_extended_dashboard','src.m3_dashboard','src.m3_replay_dashboard','src.m3_replay','src.training_lab','src.training_lab_dashboard','src.live_forecast','src.wind_forecast','src.battery_dashboard','src.wind_dashboard','src.valuation_dashboard','src.long_horizon_dashboard','src.finance.grid_prices','src.finance.solar','src.long_run_forecast','src.finance.investment','src.finance.investment_report','src.investment_dashboard'}
_DEPENDENCIES = {
    'src.long_run_forecast': ('src.finance.grid_prices',),
    'src.long_horizon_dashboard': ('src.finance.grid_prices', 'src.long_run_forecast'),
    'src.finance.investment': ('src.finance.solar',),
    'src.finance.investment_report': ('src.finance.investment',),
    'src.investment_dashboard': ('src.finance.investment_report',),
    'src.valuation_dashboard': ('src.finance.grid_prices', 'src.finance.investment', 'src.long_run_forecast'),
}


def ui_module(name):
    if name not in _ALLOWED:raise ValueError('Only dashboard/replay helpers may be refreshed; frozen model code is excluded')
    with _lock:
        dependencies = _DEPENDENCIES.get(name, ())
        for dependency in dependencies:
            ui_module(dependency)
        module=import_module(name)
        source=module.__file__
        if source is None:raise ValueError(f'Dashboard helper has no source file: {name}')
        digest=(sha256(Path(source).read_bytes()).hexdigest(), tuple(_versions[entry] for entry in dependencies))
        if _versions.get(name)!=digest:
            module=reload(module)
            _versions[name]=digest
        return module
