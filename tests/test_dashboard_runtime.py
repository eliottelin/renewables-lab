"""Regression for the actual long-running server's stale imported UI module."""
import pytest
from src import dashboard_runtime


def test_missing_symbol_in_cached_ui_module_is_restored(monkeypatch):
    import src.m3_extended_dashboard as cached
    monkeypatch.setattr(cached,'model_labels',None)
    monkeypatch.setattr(dashboard_runtime,'_versions',{})
    refreshed=dashboard_runtime.ui_module('src.m3_extended_dashboard')
    assert callable(refreshed.model_labels)


def test_runtime_cannot_reload_frozen_model_code():
    with pytest.raises(ValueError,match='frozen model code'):dashboard_runtime.ui_module('src.forecasting_extended')


def test_new_projection_module_refreshes_its_pricing_dependency(monkeypatch):
    from src.finance import grid_prices

    monkeypatch.delattr(grid_prices, 'verified_table')
    monkeypatch.setattr(dashboard_runtime, '_versions', {})
    dashboard_runtime.ui_module('src.long_horizon_dashboard')
    assert callable(grid_prices.verified_table)


def test_valuation_refreshes_cached_solar_finance_dependencies(monkeypatch):
    from src.finance import solar

    monkeypatch.delattr(solar, 'simple_payback_thresholds')
    monkeypatch.setattr(dashboard_runtime, '_versions', {})
    valuation = dashboard_runtime.ui_module('src.valuation_dashboard')
    assert valuation.simple_payback_thresholds is solar.simple_payback_thresholds
