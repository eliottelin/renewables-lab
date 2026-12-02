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
