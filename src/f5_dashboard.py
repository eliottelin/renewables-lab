"""Visualize saved F5 forecasts without fitting models."""

from datetime import date
import json
from pathlib import Path
from typing import cast

import altair as alt
import pandas as pd
import streamlit as st

from src import f5_results


OBSERVED = 'observed'
SERIES = {OBSERVED: 'Observed', **f5_results.LABELS}
COLORS = {
    OBSERVED: '#9ba2ad',
    'latest_weekly_blend': '#946c3e',
    f5_results.LIVE_MODEL: '#0072b2',
    'hourly_xgb_matched': '#5791a5',
    'temporal_convolution': '#d55e00',
    'bidirectional_gru': '#8464a8',
    'hourly_transformer': '#208263',
    'cnn_daily_blend': '#b34382',
}
PERIODS = {'jan_nov': 'January–November 2026', 'oct_nov': 'October–November 2026',
           'negative_hours': 'Days with a negative SP15 hour'}


def has_results(root: Path) -> bool:
    folder = root / f5_results.FOLDER
    return all((folder / name).is_file() for name in ('summary.json', 'daily_predictions.parquet'))


def _score_chart(scores: pd.DataFrame) -> None:
    order = scores['forecast'].tolist()
    chart = alt.Chart(scores).encode(
        x=alt.X('mae:Q', title='Mean absolute error ($/MWh)',
                scale=alt.Scale(domain=[0, float(scores['mae'].max()) * 1.16])),
        y=alt.Y('forecast:N', title=None, sort=order, axis=alt.Axis(labelLimit=330)),
    )
    bars = cast(alt.Chart, chart.mark_bar(size=20, cornerRadiusEnd=3)).encode(
        color=alt.Color('model:N', legend=None,
                        scale=alt.Scale(domain=scores['model'].tolist(), range=scores['model'].map(COLORS).tolist())),
        tooltip=[alt.Tooltip('forecast:N', title='Model'), alt.Tooltip('n:Q', title='Days'),
                 alt.Tooltip('mae:Q', title='MAE ($/MWh)', format='.2f'),
                 alt.Tooltip('rmse:Q', title='RMSE ($/MWh)', format='.2f'),
                 alt.Tooltip('bias:Q', title='Bias ($/MWh)', format='+.2f')],
    )
    values = cast(alt.Chart, chart.mark_text(align='left', dx=6)).encode(text=alt.Text('mae:Q', format='.2f'))
    st.altair_chart((bars + values).properties(height=235), width='stretch',
                    alt='Mean absolute error for all seven F5 models, ordered by January–November rank')


def _line_chart(frame: pd.DataFrame, models: list[str], actual: str, forecast: str, *,
                hourly: bool, title: str, alt_text: str) -> None:
    if not models:
        return
    lines = frame.loc[frame['model'].isin(models), ['time', 'model', forecast]].rename(columns={forecast: 'value'})
    if OBSERVED in models:
        observed = frame.drop_duplicates('time')[['time', actual]].rename(columns={actual: 'value'})
        lines = pd.concat([observed.assign(model=OBSERVED), lines], ignore_index=True)
    lines['series'] = lines['model'].map(SERIES)
    if hourly:
        lines['pacific_hour'] = lines['time'].dt.tz_convert('America/Los_Angeles').dt.strftime('%H:%M %Z')
        tooltip_time = alt.Tooltip('pacific_hour:N', title='Pacific delivery hour')
    else:
        lines['pacific_date'] = lines['time'].dt.strftime('%Y-%m-%d')
        tooltip_time = alt.Tooltip('pacific_date:N', title='Pacific delivery date')

    points = alt.OverlayMarkDef(size=18, opacity=0.65) if hourly else False
    chart = cast(alt.Chart, alt.Chart(lines).mark_line(point=points)).encode(
        x=alt.X('time:T', title='UTC delivery hour' if hourly else 'Pacific delivery date',
                scale=alt.Scale(type='utc'), axis=alt.Axis(format='%H:%M' if hourly else '%b %d')),
        y=alt.Y('value:Q', title=title),
        color=alt.Color('series:N', title=None, legend=alt.Legend(orient='top'),
                        scale=alt.Scale(domain=[SERIES[m] for m in models], range=[COLORS[m] for m in models])),
        tooltip=[tooltip_time, alt.Tooltip('series:N', title='Series'),
                 alt.Tooltip('value:Q', title=title, format=',.2f')],
    ).properties(height=220 if hourly else 330)
    st.altair_chart(chart if hourly else chart.interactive(bind_y=False), width='stretch', alt=alt_text)


def _render_hourly(folder: Path, days: list[str], order: list[str]) -> None:
    day = st.selectbox('Hourly delivery date (Pacific)', days, index=len(days) - 1, key='f5_hourly_day')
    try:
        frame = pd.read_parquet(folder / 'hourly_predictions.parquet', filters=[('delivery_date', '==', day)])
        frame['time'] = pd.to_datetime(frame['interval_start_utc'], utc=True)
    except (OSError, ValueError, KeyError):
        st.error('The saved F5 hourly forecasts could not be read.')
        return
    available = [name for name in order if name in frame['model'].unique()]
    if not available:
        st.info('Hourly forecasts are unavailable for this delivery date.')
        return
    models = st.multiselect('Hourly lines on chart', [OBSERVED, *available], default=[OBSERVED, available[0]],
                            format_func=SERIES.__getitem__, key='f5_hourly_lines')
    st.caption('Hourly models forecast SP15 prices and CAISO solar exports. Their forecast MWh weight the hourly '
               'prices to calculate daily capture price. The baseline, daily weather XGBoost and the blend '
               'produce daily capture prices only.')
    if not models:
        st.info('Select a line to see the hourly forecasts.')
    _line_chart(frame, models, 'actual_price', 'predicted_price', hourly=True,
                title='SP15 price ($/MWh)', alt_text='Hourly SP15 prices by model and UTC delivery hour')
    _line_chart(frame, models, 'actual_solar_mwh', 'predicted_solar_mwh', hourly=True,
                title='CAISO solar exports (MWh)', alt_text='Hourly solar exports by model and UTC delivery hour')
    if frame[['actual_price', 'actual_solar_mwh']].isna().any().any():
        st.caption('Gaps in the observed lines reflect missing source readings on this delivery date.')


def _learning_curve(checkpoints: pd.DataFrame, step: int, label: str, alt_text: str) -> None:
    errors = checkpoints.rename(columns={'train_mae': 'Training days', 'replay_mae': 'Replay days'}).melt(
        id_vars='step', value_vars=['Training days', 'Replay days'], var_name='sample', value_name='mae',
    )
    chart = alt.Chart(errors, mark='line').encode(
        x=alt.X('step:Q', title=label, axis=alt.Axis(tickMinStep=1)),
        y=alt.Y('mae:Q', title='Mean absolute error ($/MWh)'),
        color=alt.Color('sample:N', title=None, legend=alt.Legend(orient='top')),
        tooltip=[alt.Tooltip('step:Q', title=label), alt.Tooltip('sample:N', title='Sample'),
                 alt.Tooltip('mae:Q', title='Error ($/MWh)', format='.2f')],
    )
    selected = alt.Chart(pd.DataFrame({'step': [step]}),
                         mark=alt.MarkDef(type='rule', color='#777777', strokeDash=[4, 4])).encode(x='step:Q')
    st.altair_chart(alt.layer(chart, selected).properties(height=180), width='stretch', alt=alt_text)


def _render_learning(path: Path) -> None:
    try:
        trace = json.loads(path.read_text())
        days = trace['dates']
        n = trace['train_days']
        epochs = pd.DataFrame(trace['epochs']).set_index('step', drop=False)
        trees = pd.DataFrame(trace['trees']).set_index('step', drop=False)
    except (OSError, ValueError, KeyError, TypeError):
        st.error('The saved training replay could not be read.')
        return
    st.caption(f'Replay {days[0]} to {days[-1]} · Training cutoff {trace["cutoff"]} · '
               f'Training days {n["cnn"]} for the CNN and {n["xgb"]} for XGBoost.')
    cnn_col, xgb_col = st.columns(2)
    with cnn_col:
        epoch = st.select_slider('CNN epochs', options=epochs.index.tolist(), value=int(epochs.index[-1]),
                                 key='f5_cnn_epoch')
        _learning_curve(epochs, epoch, 'Passes through the training data', 'CNN training and replay error by epoch')
    with xgb_col:
        tree_count = st.select_slider('XGBoost trees', options=trees.index.tolist(), value=int(trees.index[-1]),
                                      key='f5_xgb_trees')
        _learning_curve(trees, tree_count, 'Trees added', 'XGBoost training and replay error by trees added')

    cnn = pd.Series(epochs.at[epoch, 'forecast'])
    xgb = pd.Series(trees.at[tree_count, 'forecast'])
    blend = (cnn + xgb) / 2
    st.caption(f'Equal-weight blend · Replay MAE ${(blend - trace["actual"]).abs().mean():.2f}/MWh. '
               'The sliders replay saved training checkpoints.')
    models = [OBSERVED, 'cnn_daily_blend', 'temporal_convolution', f5_results.LIVE_MODEL]
    chart_rows = pd.concat([
        pd.DataFrame({'time': pd.to_datetime(days, utc=True), 'model': model, 'actual': trace['actual'],
                      'prediction': prediction})
        for model, prediction in zip(models[1:], [blend, cnn, xgb])
    ], ignore_index=True)
    _line_chart(chart_rows, models, 'actual', 'prediction', hourly=False, title='Capture price ($/MWh)',
                alt_text='Blend forecast by checkpoint and observed capture prices')


def render(root: Path) -> None:
    st.subheader('F5 model comparison')
    if not has_results(root):
        st.info('F5 results are unavailable in this checkout. You can open the Weather study above.')
        return
    folder = root / f5_results.FOLDER
    try:
        summary = f5_results.load_summary(root)
        order = [row['model'] for row in summary['comparison']]
        ranks = {row['model']: row['rank'] for row in summary['comparison']}
        score_rows = {name: summary['periods'][name]['daily_scores'] for name in ('jan_nov', 'oct_nov')}
        score_rows['negative_hours'] = summary['periods']['jan_nov']['negative_price_hour_days']
        for row in summary['monthly_scores']:
            score_rows.setdefault(row['month'], []).append(row)
        daily = pd.read_parquet(folder / 'daily_predictions.parquet',
                                columns=['delivery_date', 'model', 'actual', 'prediction', 'negative_price_hour'])
        period_options = {**PERIODS, **{month: date.fromisoformat(month + '-01').strftime('%B %Y')
                                      for month in sorted(score_rows.keys() - PERIODS.keys())}}
        period = st.selectbox('Evaluation period', list(period_options), format_func=period_options.__getitem__,
                              key='f5_period') or 'jan_nov'
        scores = pd.DataFrame(score_rows[period]).set_index('model').loc[order].reset_index()
        scores['forecast'] = [f'{ranks[m]}. {SERIES[m]}' + (' · live benchmark' if m == f5_results.LIVE_MODEL else '')
                              for m in order]
        days = int(scores['n'].iloc[0])
    except (OSError, ValueError, TypeError, KeyError, IndexError):
        st.error('The saved F5 comparison could not be read. You can open the Weather study above.')
        return

    st.caption(f'Retrospective replay on {days} matched delivery days. Models are ordered by January–November '
               'MAE. In Predict, the experimental blend runs alongside the live weather XGBoost benchmark.')
    _score_chart(scores)

    if period == 'oct_nov':
        daily = daily.loc[daily['delivery_date'].ge('2026-10-01')]
    elif period == 'negative_hours':
        daily = daily.loc[daily['negative_price_hour']]
    elif period != 'jan_nov':
        daily = daily.loc[daily['delivery_date'].str.startswith(period)]

    st.subheader('Daily capture price')
    st.caption('SP15 day-ahead prices weighted by CAISO-wide solar exports. The benchmark keeps negative prices.')
    models = st.multiselect('Daily lines on chart', [OBSERVED, *order],
                            default=list(dict.fromkeys([OBSERVED, order[0], f5_results.LIVE_MODEL])),
                            format_func=SERIES.__getitem__, key='f5_daily_lines')
    if not models:
        st.info('Select a line to see the daily forecasts.')
    matched = daily.loc[daily['actual'].notna()].assign(time=lambda frame: pd.to_datetime(frame['delivery_date'], utc=True))
    _line_chart(matched, models, 'actual', 'prediction', hourly=False, title='Daily solar capture price ($/MWh)',
                alt_text='Observed and forecast daily solar capture prices on matched dates')

    if st.checkbox('Show hourly forecasts', key='f5_show_hourly'):
        _render_hourly(folder, sorted(daily['delivery_date'].unique()), order)

    learning = folder / 'learning_process.json'
    if learning.is_file() and st.checkbox('Show training replay', key='f5_show_learning'):
        _render_learning(learning)

    with st.expander('How the models work'):
        st.write('The recent + weekly blend uses earlier capture prices. Daily weather XGBoost forecasts capture '
                 'price directly. The CNN + daily XGBoost model averages the temporal CNN and daily XGBoost '
                 'capture-price forecasts.')
        st.write('Hourly weather XGBoost fits separate price and export forecasts. The temporal CNN, '
                 'bidirectional GRU and Transformer use the sequence of hourly inputs to forecast both.')
