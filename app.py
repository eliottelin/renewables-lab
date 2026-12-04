"""Renewables Lab dashboard navigation."""

from hashlib import sha256
from importlib import reload
from pathlib import Path

import streamlit as st

import src.dashboard_runtime as dashboard_runtime


# Existing Streamlit sessions can retain an older copy of the UI loader.
runtime_digest = sha256(Path(dashboard_runtime.__file__).read_bytes()).hexdigest()
if getattr(dashboard_runtime, "_source_digest", None) != runtime_digest:
    dashboard_runtime = reload(dashboard_runtime)
    setattr(dashboard_runtime, "_source_digest", runtime_digest)
ui_module = dashboard_runtime.ui_module

ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title="Renewables Lab", layout="wide")
st.title("Renewables Lab")
st.caption("CAISO market analysis and project economics")

replay, valuation, results, market, battery = st.tabs(
    ['Try a model', 'Project valuation', 'Forecast results', 'Explore the market', 'Battery scenarios'],
    key='dashboard_view', on_change='rerun',
)
if replay.open:
    with replay:
        ui_module('src.m3_replay_dashboard').render(ROOT)
if results.open:
    with results:
        tech = st.segmented_control('Technology', ['Solar', 'Wind'], default='Solar', required=True,
                                   key='results_technology', persist_state='session')
        if tech == 'Wind':
            ui_module('src.wind_dashboard').render(ROOT)
        else:
            f5 = ui_module('src.f5_dashboard')
            views = {'f5': 'Advanced models (F5)', 'weather': 'Weather study'}
            view = st.segmented_control('Solar results', list(views), format_func=views.__getitem__,
                                        default='f5' if f5.has_results(ROOT) else 'weather',
                                        required=True, key='solar_results_view', persist_state='session')
            if view == 'f5':
                f5.render(ROOT)
            else:
                ui_module('src.m3_extended_dashboard').render(ROOT)
if market.open:
    with market:
        ui_module("src.market_dashboard").render(ROOT)

if battery.open:
    with battery:
        ui_module('src.battery_dashboard').render(ROOT)

if valuation.open:
    with valuation:
        ui_module('src.valuation_dashboard').render()
