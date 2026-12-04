"""Guided forecasts and chronological comparisons."""
from datetime import timedelta
from pathlib import Path
from typing import cast

import altair as alt
import pandas as pd
import streamlit as st

from src.dashboard_runtime import ui_module

PREDICT = 'Predict'
NEXT_YEAR = 'Predict next year'
PROJECT_YEARS = 'Forecast project years'
COMPARE = 'Compare forecasts'


@st.cache_data(show_spinner=False, max_entries=4)
def data(root, stamp, technology):
    if technology == 'Wind':
        return ui_module('src.wind_forecast').load_frame(root)
    return ui_module('src.training_lab').load_frame(root)[0]


def historical_data(root, technology):
    from src.dashboard_data import source_paths
    root = Path(root)
    if technology == 'Wind':
        paths = [root / 'src/wind_forecast.py', *source_paths(root)]
    else:
        folder = root / 'data/processed/m3_weather_v1'
        paths = [root / 'src/training_lab.py', folder / 'experiment_manifest.json', folder / 'all_daily.parquet']
        paths.extend(ui_module('src.training_lab').live_snapshot_manifests(root))
    stamp = tuple((str(path), path.stat().st_mtime_ns, path.stat().st_size) for path in paths)
    return data(str(root), stamp, technology)


def show_comparison(result, technology):
    predictions, scores = result['predictions'], result['scores']
    st.subheader('Comparison results')
    st.caption(f"{len(predictions):,} of {result['requested_days']:,} evaluation days scored · {result['training_days']:,} training days")
    table = scores.rename_axis('Model').reset_index()
    st.dataframe(table, hide_index=True, alt='Errors on common evaluation days',
                 column_config={name: st.column_config.NumberColumn(format='%.2f') for name in scores})
    values = predictions.rename_axis('Date').reset_index()
    base_chart = alt.Chart(values).transform_fold(list(predictions), as_=['Series', 'Price'])
    chart = cast(alt.Chart, base_chart.mark_line(point=len(values) < 31)).encode(
        x=alt.X('Date:T', title='Pacific delivery date', scale=alt.Scale(type='utc')),
        y=alt.Y('Price:Q', title=f'{technology} capture price ($/MWh)'),
        color='Series:N',
        tooltip=[alt.Tooltip('Date:T', format='%Y-%m-%d'), 'Series:N', alt.Tooltip('Price:Q', format='.2f')],
    ).properties(height=280)
    st.altair_chart(chart, width='stretch', alt=f'Observed and predicted {technology.lower()} capture prices by day', key='guided_forecast_chart')
    st.caption('MAE is the average absolute miss. RMSE gives large misses more weight. Lower is better for both.')
    with st.expander('Run details and data'):
        st.write('Each model fits once on the displayed training period. Lag inputs update using observations through three days before each delivery day. Historical publication and revision timing remains an assumption.')
        st.caption('These are exploratory comparisons on cached historical data.')
        st.download_button('Download predictions', predictions.to_csv(), 'forecast_comparison.csv', 'text/csv')


def show_learning_curve(lab, frame, draft, maximum, result, root, technology):
    st.markdown('**Does more training history help?**')
    if st.button('Compare training sizes', key='guided_learning_curve'):
        progress = st.progress(0., text='Fitting several history lengths…')
        try:
            result['curve'] = lab.compare_training_sizes(
                frame, *draft['dates'], draft['models'], draft['days'], maximum,
                lambda fraction, label: progress.progress(fraction, text=f'Finished {label}'),
                root=root, technology=technology,
            )
        except (OSError, ValueError, RuntimeError, ImportError) as exc:
            st.warning(str(exc))
        finally:
            progress.empty()
    if 'curve' not in result:
        return
    curve = result['curve']
    baseline = curve.loc[curve.Model.eq(lab.BASELINE_NAME), 'MAE ($/MWh)'].iloc[0]
    points = curve.loc[curve.Model.ne(lab.BASELINE_NAME)]
    lines = cast(alt.Chart, alt.Chart(points).mark_line(point=True)).encode(
        x=alt.X('Observed training days:Q', scale=alt.Scale(zero=False), axis=alt.Axis(tickMinStep=1)),
        y=alt.Y('MAE ($/MWh):Q', title='Later-period MAE ($/MWh)'),
        color='Model:N',
        tooltip=['Model:N', 'Calendar days:Q', 'Observed training days:Q',
                 alt.Tooltip('MAE ($/MWh):Q', format='.2f')],
    )
    baseline_chart = alt.Chart(pd.DataFrame({'Simple forecast': [baseline]}))
    rule = cast(alt.Chart, baseline_chart.mark_rule(strokeDash=[5, 4], color='#888888')).encode(y=alt.Y('Simple forecast:Q'), tooltip=[alt.Tooltip('Simple forecast:Q', format='.2f')])
    st.altair_chart((lines + rule).properties(height=220), width='stretch',
                    alt='Error on identical evaluation dates as training history increases', key='guided_learning_chart')
    st.caption('Each point is a new fit on a different amount of history. The dashed line is the simple forecast. Every point uses the same evaluation dates.')


def render(root):
    if st.session_state.get('forecast_path') == 'Predict tomorrow':
        st.session_state['forecast_path'] = PREDICT
    mode = st.segmented_control('What would you like to do?', [PREDICT, COMPARE],
                                key='forecast_path', persist_state='session')
    if not mode:
        st.caption('Predict tomorrow or explore project-year prices. Compare forecasts on observed dates.')
        return
    if mode == PREDICT:
        if st.session_state.get('forecast_horizon') == 'Project years':
            st.session_state['forecast_horizon'] = PROJECT_YEARS
        horizon = st.segmented_control(
            'Forecast horizon', ('Tomorrow', NEXT_YEAR, PROJECT_YEARS), default='Tomorrow',
            key='forecast_horizon', required=True, persist_state='session',
        )
        if horizon == NEXT_YEAR:
            ui_module('src.long_horizon_dashboard').render_next_year(root)
            return
        if horizon == PROJECT_YEARS:
            ui_module('src.long_horizon_dashboard').render_project_years(root)
            return
    technology = st.segmented_control('Technology', ['Solar', 'Wind'], default='Solar',
                                      key='guided_technology', required=True, persist_state='session')
    if technology not in ('Solar', 'Wind'):
        return
    lab = ui_module('src.training_lab')
    live = ui_module('src.live_forecast')
    tomorrow = mode == PREDICT
    wind = ui_module('src.wind_forecast') if technology == 'Wind' else None
    names = wind.WIND_MODEL_NAMES if wind else lab.MODEL_NAMES
    model_options = list(wind.ranked_wind_models(root)) if wind else list(lab.MODEL_NAMES)
    preferred = model_options[0]
    state_key = 'guided_tomorrow' if tomorrow else 'guided_compare'
    if wind:
        state_key += '_wind'
    default_models = (preferred,) if wind else ('cnn_daily_blend', 'daily_xgb_weather')
    draft = st.session_state.setdefault(state_key, {'step': 1, 'models': default_models})
    step = draft['step']
    total = 2 if tomorrow else 3

    if step == 1:
        with st.container(border=True):
            st.subheader('Choose models')
            st.caption(f'Step 1 of {total} · Includes a simple forecast as a benchmark.')
            if wind:
                st.caption('Wind models use past wind exports and prices.')
            else:
                st.caption('The CNN + XGBoost blend led the solar replay. It uses issued weather and runs as an experimental forecast.')
            models = st.pills('Models', model_options, selection_mode='multi',
                              default=list(draft['models']), format_func=names.__getitem__,
                              key=f'{state_key}_models')
            if st.button('Continue', key=f'{state_key}_next_models', type='primary', disabled=not models):
                draft.update(step=2, models=tuple(models))
                draft.pop('result', None)
                st.rerun()
        return

    st.caption(' · '.join(names[name] for name in draft['models']))
    split_models = ('daily_xgb_control',) if wind else draft['models']
    try:
        frame = historical_data(root, technology)
        if not wind and not tomorrow and any(name in lab.SOLAR_ADVANCED for name in draft['models']):
            from src.f5_results import load_summary

            # The advanced historical refit uses the issued hourly weather archive.
            archive_end = load_summary(Path(root))['last_delivery_date']
            frame = frame.loc[:archive_end]
    except (OSError, ValueError, KeyError, ImportError) as exc:
        st.error(f'Forecast data could not be loaded. {exc}')
        return
    if tomorrow:
        day, _, _ = live.forecast_clock(pd.Timestamp.now(tz='UTC'))
        start = end = day.date()
    else:
        available = lab.comparison_dates(frame, split_models)
        if available.empty:
            st.caption('No cached dates have enough earlier history for these models.')
            if st.button('Back to models', key='no_dates_back'):
                draft['step'] = 1
                st.rerun()
            return
        if step == 2:
            first, last = available[0].date(), available[-1].date()
            default = (max(first, last - timedelta(days=27)), last)
            previous = draft.get('dates', default)
            if previous[0] < first or previous[1] > last:
                previous = default
            with st.container(border=True):
                st.subheader('Choose evaluation dates')
                st.caption(f'Step 2 of {total} · Pacific dates · Choose the days you want to score.')
                dates = st.date_input('Evaluation date range', value=previous, min_value=first,
                                      max_value=last, key='guided_evaluation_dates_wind' if wind else 'guided_evaluation_dates')
                with st.container(horizontal=True):
                    if st.button('Back', key='guided_dates_back'):
                        draft['step'] = 1
                        st.rerun()
                    if st.button('Continue', key='guided_next_dates', type='primary', disabled=len(dates or ()) != 2):
                        draft.update(step=3, dates=tuple(dates))
                        draft.pop('result', None)
                        st.rerun()
            return
        start, end = draft['dates']

    cutoff = lab.delivery_day(start) - pd.DateOffset(days=3)
    history = lab.common_training_history(frame, cutoff, split_models)
    if tomorrow:
        # The live fetch may extend the cached tail. Allow the full archive span.
        history = frame.loc[(frame.index <= cutoff) & frame.actual.notna()]
        if lab.needs_weather(split_models):
            st.caption('Weather models check both HRRR feeds for the original forecast run.')
    maximum = max(lab.MIN_TRAINING_DAYS, (cutoff - history.index[0]).days + 1) if len(history) else lab.MIN_TRAINING_DAYS
    minimum = lab.MIN_TRAINING_DAYS
    if not tomorrow and len(history) >= minimum:
        minimum = (cutoff - history.index[-minimum]).days + 1
    with st.container(border=True):
        st.subheader('Choose training history')
        st.caption(f'Step {total} of {total} · ' + (f'Tomorrow is {start:%b %d, %Y} in Pacific time.' if tomorrow else f'Evaluation {start:%b %d, %Y} to {end:%b %d, %Y}.'))
        default_history = 730 if preferred in draft['models'] else 365
        default_days = min(maximum, max(minimum, draft.get('days', default_history)))
        if maximum > minimum:
            days = st.slider('Calendar days of training history', minimum, maximum, default_days,
                             key=f'{state_key}_history_{start}_{"_".join(draft["models"])}')
        else:
            days = maximum
            if not tomorrow and len(history) == lab.MIN_TRAINING_DAYS:
                st.caption(
                    f'One training window fits these dates. All {len(history):,} usable days are needed '
                    'to meet the minimum. A later evaluation start gives you more history to choose from.'
                )
            else:
                st.caption(f'{days:,} calendar days of history available.')
        draft['days'] = days
        training_start = cutoff - pd.DateOffset(days=days-1)
        st.caption(f'Training window {training_start:%b %d, %Y} to {cutoff:%b %d, %Y}.')
        issue = None
        if not tomorrow:
            try:
                train, evaluation = lab.comparison_split(frame, start, end, split_models, days)
                st.caption(f'{len(train):,} usable training days · {len(evaluation):,} common evaluation days · No overlapping dates.')
                if lab.needs_weather(split_models):
                    st.caption('All models use the same dates with complete weather coverage.')
            except ValueError as exc:
                issue = str(exc)
                st.warning(issue)
        with st.container(horizontal=True):
            if st.button('Edit models' if tomorrow else 'Edit evaluation dates', key='guided_history_back'):
                draft['step'] -= 1
                draft.pop('result', None)
                st.rerun()
            run = st.button('Run forecast' if tomorrow else 'Run comparison',
                            key='guided_run', type='primary', disabled=bool(issue))

    signature = (start, end, draft['models'], days)
    if run:
        draft.pop('result', None)
        try:
            if tomorrow:
                with st.spinner('Checking available inputs and fitting your models…'):
                    if wind:
                        forecasts = wind.predict_wind_tomorrow(root, draft['models'], days)
                    else:
                        forecasts = lab.predict_tomorrow(root, draft['models'], days, load_inputs=live.load_live_inputs)
                    result = {'tomorrow': forecasts}
            else:
                progress = st.progress(0., text='Fitting models…')
                try:
                    predictions, scores = lab.compare_range(
                        frame, start, end, draft['models'], days,
                        lambda fraction, name: progress.progress(fraction, text=f'Finished {name}'),
                        root=root, technology=technology,
                    )
                finally:
                    progress.empty()
                result = {'predictions': predictions, 'scores': scores, 'training_days': len(train),
                          'requested_days': (end-start).days+1}
            draft['result'] = (signature, result)
        except (OSError, ValueError, KeyError, RuntimeError, ImportError) as exc:
            st.warning(f'Forecast could not run. {exc}')
    saved = draft.get('result')
    if saved is None:
        return
    if saved[0] != signature:
        st.caption('Training settings changed. Run again to update the result.')
        return
    result = saved[1]
    if tomorrow:
        delivery, actuals, issued, forecasts = result['tomorrow']
        st.subheader(f'Tomorrow’s {technology.lower()} capture price')
        pacific = pd.Timestamp(issued).tz_convert('America/Los_Angeles')
        st.caption(f'{delivery} delivery · generated {pacific:%b %d at %H:%M %Z} · actual history through {actuals}')
        st.dataframe(forecasts, hide_index=True, alt='Tomorrow estimates and model data availability',
                     column_config={'Forecast ($/MWh)': st.column_config.NumberColumn(format='%.2f')})
        st.download_button('Download forecast', forecasts.assign(delivery_date=delivery, generated_at=issued.isoformat(),
                           training_window_days=days, history_through=actuals).to_csv(index=False),
                           f'tomorrow_{technology.lower()}_forecast.csv', 'text/csv')
    else:
        show_comparison(result, technology)
        if minimum < maximum:
            show_learning_curve(lab, frame, draft, maximum, result, root, technology)
