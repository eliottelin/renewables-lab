"""Local integration checks; skipped on code-only checkouts without M2 artifacts."""

from datetime import date
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest

ROOT=Path(__file__).resolve().parents[1]
pytestmark=pytest.mark.skipif(not (ROOT/'data/processed/m2_2025/analysis_manifest.json').exists(),reason="Build local M2 data before dashboard integration tests")


def dashboard(view='Explore the market'):
    app = AppTest.from_file(str(ROOT / 'app.py'), default_timeout=60)
    switch_view(app, view)
    return app


def switch_view(app, view):
    app.session_state['dashboard_view'] = view
    if view == 'Forecast results':
        app.session_state['solar_results_view'] = 'weather'
    app.run()
    assert not app.exception


def forecast_path(app, path, mode_key):
    app.session_state['forecast_path'] = path
    app.run()
    assert not app.exception
    assert not app.date_input and not app.slider
    app.button(key=f'{mode_key}_next_models').click().run()
    assert not app.exception


def metric(app,label):
    return next(item.value for item in app.metric if item.label==label)


def test_tomorrow_forecast_waits_for_run_and_uses_chosen_settings(monkeypatch):
    import pandas as pd
    from src.dashboard_runtime import ui_module
    lab = ui_module('src.training_lab')
    calls = []
    def predict(root, models, days, **kwargs):
        calls.append((models, days))
        tomorrow = pd.Timestamp.now(tz='America/Los_Angeles').date()
        stamp = pd.Timestamp.now(tz='UTC')
        return tomorrow, tomorrow, stamp, pd.DataFrame({
            'Model': ['XGBoost: past values'], 'Forecast ($/MWh)': [20.5],
        })
    monkeypatch.setattr(lab, 'predict_tomorrow', predict)
    app = dashboard('Try a model')
    forecast_path(app, 'Predict', 'guided_tomorrow')
    assert app.session_state['forecast_horizon'] == 'Tomorrow'
    assert not app.date_input
    app.slider[0].set_value(500).run()
    assert not calls
    app.button(key='guided_run').click().run()
    assert not app.exception
    assert calls == [(('cnn_daily_blend', 'daily_xgb_weather'), 500)]
    assert app.dataframe[0].value['Forecast ($/MWh)'].tolist() == [20.5]


def test_default_june_capture_and_negative_price_policy():
    app=dashboard()
    assert metric(app,'Export capture price ($/MWh)')=='14.01'
    assert metric(app,'Time-weighted price ($/MWh)')=='27.53'
    assert metric(app,'Generation/price hours')=='720/720'


@pytest.mark.parametrize('method', ['Ridge ML', 'XGBoost'])
def test_next_year_forecast_run_and_valuation_handoff(method):
    app = dashboard('Try a model')
    app.session_state['forecast_path'] = 'Predict'
    app.session_state['forecast_horizon'] = 'Predict next year'
    app.run()
    assert not app.dataframe
    app.button(key='next_year_run').click().run()
    assert not app.exception and not app.warning
    summary = app.dataframe[0].value
    assert set(summary['Method']) == {'Ridge ML', 'XGBoost', 'Seasonal baseline'}
    assert summary['Backtest MAE ($/MWh)'].dropna().is_monotonic_increasing
    assert app.segmented_control(key='next_year_valuation_model').value == summary.at[0, 'Method']
    assert len(app.dataframe[1].value) == 12
    assert 'XGBoost' in app.dataframe[1].value.columns
    selected = round(summary.set_index('Method').at[method, 'Annual capture ($/MWh)'], 2)
    year = int(app.dataframe[1].value['Month'].iloc[0][:4])
    app.segmented_control(key='next_year_valuation_model').set_value(method).run()
    app.button(key='next_year_open_valuation').click().run()
    assert app.session_state['dashboard_view'] == 'Project valuation'
    assert app.number_input(key='valuation_first_price').value == selected
    assert app.number_input(key='valuation_first_year').value == year
    app.button(key='valuation_run').click().run()
    assert not app.exception
    assert any(f'{method} + custom path' in item.value for item in app.caption)


@pytest.mark.parametrize(
    ('period', 'price', 'source_date'),
    [('June 2025', 14.01, 'Jun 01, 2025'), ('March 2025', -5.35, 'Mar 01, 2025')],
)
def test_solar_market_price_carries_into_payback(period, price, source_date):
    app = dashboard()
    app.sidebar.selectbox(key='date_preset').select(period).run()
    app.button(key='use_market_capture_in_valuation').click().run()
    assert not app.exception
    assert app.number_input(key='valuation_first_price').value == price
    assert app.number_input(key='valuation_tenth_price').value == 18.0
    assert any(source_date in item.value for item in app.caption)
    app.button(key='valuation_run').click().run()
    assert not app.exception
    assert any('Year 1 source · SP15 solar capture' in item.value for item in app.caption)
    app.session_state['valuation_detail_1'] = 'Merchant'
    app.session_state['valuation_chart_1'] = 'Payback'
    app.run()
    assert not app.exception
    sales = app.dataframe[1].value.iloc[0]
    assert sales['Energy (MWh)'] == pytest.approx(229_424.4)
    assert sales['Price ($/MWh)'] == price
    assert sales['Sales ($)'] == pytest.approx(price * 229_424.4)
    assert any('Project does not pay back within 25 years.' in item.value for item in app.caption)

    app.button(key='valuation_edit').click().run()
    app.number_input(key='valuation_first_price').set_value(19.0)
    app.button(key='valuation_run').click().run()
    assert not any('Year 1 source · SP15 solar capture' in item.value for item in app.caption)


def test_technology_and_hub_filters_change_results():
    app=dashboard()
    app.sidebar.selectbox[0].select('wind')
    app.sidebar.selectbox[1].select('NP15')
    app.run()
    assert not app.exception
    assert app.sidebar.selectbox[1].value=='NP15'
    assert metric(app,'Export capture price ($/MWh)')!='14.01'
    assert metric(app,'Generation/price hours')=='720/720'
    assert not any(button.key == 'use_market_capture_in_valuation' for button in app.button)


def test_incomplete_november_and_monthly_control_are_explicit():
    app=dashboard()
    app.sidebar.selectbox[2].select('November 2025')
    next(item for item in app.radio if item.label=='Calendar aggregation').set_value('monthly')
    app.run()
    assert not app.exception
    assert metric(app,'Export capture price ($/MWh)')=='Unavailable'
    assert metric(app,'Generation/price hours')=='719/721'
    assert any('unavailable' in warning.value.lower() for warning in app.warning)
    assert not any(button.key == 'use_market_capture_in_valuation' for button in app.button)


def test_negative_march_capture_is_not_zeroed():
    app=dashboard()
    app.sidebar.selectbox[2].select('March 2025')
    app.run()
    assert not app.exception
    assert metric(app,'Export capture price ($/MWh)')=='-5.35'


def test_full_year_preset_changes_both_dates_and_coverage():
    app=dashboard()
    app.sidebar.selectbox[2].select('Full year 2025').run()
    assert not app.exception
    assert app.date_input[0].value==date(2025,1,1)
    assert app.date_input[1].value==date(2025,12,31)
    assert metric(app,'Generation/price hours')=='8,758/8,760'
    assert metric(app,'Export capture price ($/MWh)')=='Unavailable'


def test_custom_range_survives_other_filters_and_switches_back_to_month():
    app=dashboard()
    app.date_input[0].set_value(date(2025,2,1)).run()
    app.date_input[1].set_value(date(2025,2,28)).run()
    assert not app.exception
    assert app.sidebar.selectbox[2].value=='Custom dates'
    assert metric(app,'Generation/price hours')=='672/672'
    app.sidebar.selectbox[0].select('wind')
    app.sidebar.selectbox[1].select('NP15')
    app.run()
    assert app.date_input[0].value==date(2025,2,1)
    assert app.date_input[1].value==date(2025,2,28)
    app.sidebar.selectbox[2].select('January 2025').run()
    assert not app.exception
    assert app.date_input[0].value==date(2025,1,1)
    assert app.date_input[1].value==date(2025,1,31)
    assert metric(app,'Generation/price hours')=='744/744'


def test_reversed_custom_range_can_be_corrected():
    app=dashboard()
    app.date_input[0].set_value(date(2025,7,1)).run()
    assert not app.exception
    assert any('end date' in info.value.lower() for info in app.info)
    app.date_input[1].set_value(date(2025,7,31)).run()
    assert not app.exception
    assert metric(app,'Generation/price hours')=='744/744'


def test_forecast_tab_and_2026_filter_are_independent_of_market_dates():
    path=ROOT/'data/processed/m3_2025_2026/experiment_manifest.json'
    if not path.exists():pytest.skip('Build M3 artifacts before forecast integration test')
    app=dashboard('Forecast results');next(item for item in app.checkbox if item.key=='load_archived_results').check().run()
    assert any(item.label=='Earlier experiment — January–March 2026' for item in app.expander)
    assert metric(app,'ML test MAE ($/MWh)')
    control=next(box for box in app.selectbox if box.label=='Forecast test period')
    control.select('2026-03').run()
    assert not app.exception
    assert next(box for box in app.selectbox if box.label=='Forecast test period').value=='2026-03'


def test_expanded_forecasts_have_own_test_period_and_preserve_market_filters():
    path=ROOT/'data/processed/m3_extended_v1/experiment_manifest.json'
    if not path.exists():pytest.skip('Build expanded M3 artifacts before integration test')
    app=dashboard('Forecast results');next(item for item in app.checkbox if item.key=='load_archived_results').check().run()
    assert any(tab.label=='Forecast results' for tab in app.tabs)
    assert metric(app,'Ridge error ($/MWh)')=='9.12'
    assert metric(app,'XGBoost error ($/MWh)')=='8.37'
    control=next(box for box in app.selectbox if box.label=='Forecast dates')
    control.select('June 2026').run()
    assert not app.exception
    assert next(box for box in app.selectbox if box.label=='Forecast dates').value=='June 2026'
    assert next(box for box in app.selectbox if box.label=='Forecast test period').value=='Full test quarter'


def test_friendly_navigation_keeps_xgboost_on_chart_with_optional_extra_models():
    app=dashboard('Forecast results');next(item for item in app.checkbox if item.key=='load_archived_results').check().run()
    assert [tab.label for tab in app.tabs]==[
        'Try a model', 'Project valuation', 'Forecast results', 'Explore the market', 'Battery scenarios',
    ]
    choices=next(item for item in app.multiselect if item.label=='Additional models')
    assert choices.value==[]
    choices.set_value(['Ridge (preselected)']).run()
    assert not app.exception
    import json
    chart=next(item for item in app.get('plotly_chart') if item.key=='expanded_forecast_chart_v2')
    spec=json.loads(chart.proto.spec)
    assert [trace['name'] for trace in spec['data']]==['Observed capture price','Simple forecast (recent + weekly)','XGBoost (exploratory)','Ridge (preselected)']
    assert spec['layout']['legend']['itemclick'] is False


def test_replay_waits_for_click_and_reveals_actual_only_on_request():
    app=dashboard('Try a model');next(item for item in app.checkbox if item.key=='load_saved_replays').check().run()
    assert not any(item.label=='Replay model forecast ($/MWh)' for item in app.metric)
    next(item for item in app.button if item.label=='Run historical forecast').click().run(timeout=60)
    assert not app.exception
    assert metric(app,'Replay model forecast ($/MWh)')=='9.11'
    assert metric(app,'Eligible training targets')=='725'
    assert not any(item.label=='Observed replay price ($/MWh)' for item in app.metric)
    next(item for item in app.checkbox if item.label=='Reveal the observed capture price').check().run()
    assert metric(app,'Observed replay price ($/MWh)')=='21.14'
    next(item for item in app.select_slider if item.label=='Replay delivery date (Pacific)').set_value('2026-06-16')
    next(item for item in app.button if item.label=='Run historical forecast').click().run(timeout=60)
    assert not app.exception
    assert not next(item for item in app.checkbox if item.label=='Reveal the observed capture price').value


def test_invalid_market_dates_do_not_block_forecast_or_replay_views():
    app = dashboard()
    app.date_input[0].set_value(date(2025, 7, 1)).run()
    assert app.info
    switch_view(app, 'Forecast results')
    assert metric(app, 'Weather XGBoost error ($/MWh)') == '8.54'
    switch_view(app, 'Try a model')
    assert app.get('segmented_control')
    switch_view(app, 'Explore the market')
    assert app.date_input[0].value == date(2025, 7, 1)


def test_latest_weather_chart_includes_both_xgboost_routes_without_callout_boxes():
    if not (ROOT/'data/processed/m3_weather_v1/experiment_manifest.json').exists():pytest.skip('Build updated study')
    import json
    app=dashboard('Forecast results')
    assert metric(app,'Weather XGBoost error ($/MWh)')=='8.54'
    assert metric(app,'Hourly XGBoost error ($/MWh)')=='10.02'
    chart=next(item for item in app.get('plotly_chart') if item.key=='weather_forecast_chart_v1')
    names=[trace['name'] for trace in json.loads(chart.proto.spec)['data']]
    assert 'Weather XGBoost' in names and 'Hourly price + solar: XGBoost' in names
    assert not any('Promising, not yet conclusive' in item.value for item in app.info)
    selector=next(item for item in app.multiselect if item.key=='weather_forecast_lines')
    selector.set_value(['Observed','Weather XGBoost']).run()
    assert not app.exception
    chart=next(item for item in app.get('plotly_chart') if item.key=='weather_forecast_chart_v1')
    spec=json.loads(chart.proto.spec)
    assert [trace['name'] for trace in spec['data']]==['Observed','Weather XGBoost']
    assert spec['layout']['legend']['itemclick']=='toggle'
    next(item for item in app.multiselect if item.key=='weather_forecast_lines').set_value([]).run()
    assert not app.exception


def test_updated_weather_replay_runs_and_matches_saved_forecast():
    if not (ROOT/'data/processed/m3_weather_v1/experiment_manifest.json').exists():pytest.skip('Build updated study')
    import pandas as pd
    app=dashboard('Try a model');next(item for item in app.checkbox if item.key=='load_saved_replays').check().run()
    next(item for item in app.button if item.label=='Run forecast').click().run(timeout=60)
    assert not app.exception
    frame=pd.read_csv(ROOT/'data/processed/m3_weather_v1/test_predictions.csv')
    expected=frame.loc[frame.delivery_date.eq('2026-10-15')&frame.model.eq('daily_xgb_weather')].iloc[0]
    assert metric(app,'Forecast ($/MWh)')==f'{expected.prediction:.2f}'
    assert not any(item.label=='Observed price ($/MWh)' for item in app.metric)
    next(item for item in app.checkbox if item.label=='Reveal observed price').check().run()
    assert metric(app,'Observed price ($/MWh)')==f'{expected.actual:.2f}'


def test_guided_comparison_waits_for_run_and_hides_stale_results():
    app = dashboard('Try a model')
    app.session_state['forecast_path'] = 'Compare forecasts'
    app.run()
    app.get('pills')[0].set_value(['daily_xgb_control', 'daily_ridge_control']).run()
    app.button(key='guided_compare_next_models').click().run()
    assert not app.slider
    app.date_input[0].set_value((date(2024, 6, 15), date(2024, 6, 21))).run()
    app.button(key='guided_next_dates').click().run()
    assert not app.exception
    assert not app.dataframe
    assert any('Jun 15, 2024' in item.value for item in app.caption)
    app.button(key='guided_run').click().run()
    assert not app.exception
    scores = app.dataframe[0].value
    assert set(scores.Model) == {'XGBoost: past values', 'Ridge: past values', 'Simple forecast'}
    app.button(key='guided_learning_curve').click().run()
    assert not app.exception
    assert any('Each point is a new fit' in item.value for item in app.caption)
    app.slider[0].set_value(int(app.slider[0].min)).run()
    assert not app.exception
    assert not app.dataframe
    assert any('Run again' in item.value for item in app.caption)


def test_earliest_weather_start_explains_fixed_window_and_later_start_enables_slider():
    app = dashboard('Try a model')
    app.session_state['forecast_path'] = 'Compare forecasts'
    app.run()
    app.get('pills')[0].set_value(['daily_xgb_weather']).run()
    app.button(key='guided_compare_next_models').click().run()
    app.date_input[0].set_value((date(2025, 5, 3), date(2025, 5, 10))).run()
    app.button(key='guided_next_dates').click().run()
    assert not app.exception and not app.slider
    assert any('All 120 usable days' in item.value for item in app.caption)
    app.button(key='guided_run').click().run()
    assert not app.exception and app.dataframe
    assert not any(button.key == 'guided_learning_curve' for button in app.button)
    app.button(key='guided_history_back').click().run()
    app.date_input[0].set_value((date(2025, 7, 1), date(2025, 7, 10))).run()
    app.button(key='guided_next_dates').click().run()
    assert not app.exception
    assert (app.slider[0].min, app.slider[0].max) == (120, 179)


def test_market_and_saved_result_dates_extend_beyond_original_windows():
    app = dashboard()
    app.sidebar.selectbox[2].select('June 2024').run()
    assert metric(app, 'Generation/price hours') == '717/720'
    switch_view(app, 'Forecast results')
    selector = lambda: next(item for item in app.selectbox if item.key == 'weather_forecast_period')
    selector().select('October 2026').run()
    assert metric(app, 'Weather XGBoost error ($/MWh)') == '8.54'
    app.button(key='apply_saved_forecast_dates').click().run()
    october = metric(app, 'Weather XGBoost error ($/MWh)')
    assert october == '7.24'
    selector().select('November 2026').run()
    assert metric(app, 'Weather XGBoost error ($/MWh)') == october
    app.button(key='apply_saved_forecast_dates').click().run()
    assert metric(app, 'Weather XGBoost error ($/MWh)') == '9.94'
    selector().set_value('All evaluated dates').run()
    app.button(key='apply_saved_forecast_dates').click().run()
    assert not app.exception
    assert any('Includes dates used during model development' in item.value for item in app.caption)
    selector().select('Custom dates').run()
    next(item for item in app.date_input if item.key == 'weather_chart_dates').set_value(
        (date(2026, 10, 15), date(2026, 10, 15))
    ).run()
    app.button(key='apply_saved_forecast_dates').click().run()
    assert not app.exception
    assert metric(app, 'Weather XGBoost error ($/MWh)') == '6.29'


def test_wind_selection_uses_wind_features_and_hides_solar_weather_choices():
    app = dashboard('Try a model')
    app.session_state['forecast_path'] = 'Compare forecasts'
    app.run()
    app.get('segmented_control')[-1].set_value('Wind').run()
    models = app.get('pills')[0]
    assert all('weather' not in label.lower() for label in models.options)
    models.set_value(['daily_ridge_control']).run()
    app.button(key='guided_compare_wind_next_models').click().run()
    app.date_input(key='guided_evaluation_dates_wind').set_value((date(2026, 10, 1), date(2026, 10, 7))).run()
    app.button(key='guided_next_dates').click().run()
    app.button(key='guided_run').click().run()
    assert not app.exception
    assert sorted(app.dataframe[0].value.Model) == ['Ridge: past values', 'Simple forecast']


def test_battery_scenario_default_values_and_sensitivity_form():
    app = dashboard('Battery scenarios')
    forecast = app.selectbox(key='bess_forecast_model')
    assert forecast.value == 'hourly_transformer'
    forecast.set_value('past_prices').run()
    next(b for b in app.button if b.label == 'Run battery scenario').click().run()
    assert not app.exception
    assert metric(app, 'Fixed hours') == '$11,460'
    assert metric(app, 'Predicted prices') == '$13,923'
    assert metric(app, 'Perfect foresight') == '$14,427'
    app.slider(key='bess_spread').set_value(.5)
    next(b for b in app.button if b.label == 'Run battery scenario').click().run()
    assert not app.exception
    assert metric(app, 'Predicted prices') == '$4,347'
