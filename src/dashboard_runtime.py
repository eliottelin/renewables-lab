"""Refresh editable UI helpers when a long-running Streamlit process caches imports."""
from hashlib import sha256
from importlib import import_module, reload
from pathlib import Path
from threading import RLock

_versions = globals().get('_versions', {})
_lock = globals().get('_lock', RLock())
_ALLOWED = {
    'src.battery', 'src.battery_dashboard', 'src.f5_dashboard', 'src.finance.grid_prices', 'src.finance.investment',
    'src.finance.investment_report', 'src.finance.solar', 'src.investment_dashboard',
    'src.live_forecast', 'src.long_horizon_dashboard', 'src.long_run_forecast',
    'src.m3_dashboard', 'src.m3_extended_dashboard', 'src.m3_replay',
    'src.m3_replay_dashboard', 'src.market_dashboard', 'src.next_year_forecast', 'src.training_lab',
    'src.training_lab_dashboard', 'src.valuation_dashboard', 'src.wind_dashboard', 'src.wind_forecast',
}
_DEPENDENCIES = {
    'src.battery_dashboard': ('src.battery',),
    'src.long_run_forecast': ('src.finance.grid_prices',),
    'src.long_horizon_dashboard': ('src.finance.grid_prices', 'src.long_run_forecast', 'src.next_year_forecast'),
    'src.finance.investment': ('src.finance.solar',),
    'src.finance.investment_report': ('src.finance.investment',),
    'src.investment_dashboard': ('src.finance.investment_report',),
    'src.valuation_dashboard': ('src.finance.grid_prices', 'src.finance.investment'),
}


def ui_module(name):
    if name not in _ALLOWED:
        raise ValueError('Only dashboard/replay helpers may be refreshed; frozen model code is excluded')
    with _lock:
        dependencies = _DEPENDENCIES.get(name, ())
        for dependency in dependencies:
            ui_module(dependency)
        module = import_module(name)
        source = module.__file__
        if source is None:
            raise ValueError(f'Dashboard helper has no source file: {name}')
        digest = (sha256(Path(source).read_bytes()).hexdigest(), tuple(_versions[entry] for entry in dependencies))
        if _versions.get(name) != digest:
            module = reload(module)
            _versions[name] = digest
        return module
