"""Wind capture forecast rankings and earlier matched technology comparisons."""

from pathlib import Path

import pandas as pd
import streamlit as st

from src.wind_forecast import WIND_BASELINE, WIND_MODEL_NAMES, WIND_REPLAY_FOLDER, load_wind_replay


def render(root):
    st.subheader('Wind capture forecast evaluation')
    replay = Path(root) / WIND_REPLAY_FOLDER
    if (replay / 'summary.json').exists():
        try:
            render_replay(root)
        except (OSError, ValueError, KeyError) as exc:
            st.warning(f'The wind replay could not be loaded. {exc}')
        with st.expander('Earlier matched wind and solar comparison'):
            render_matched(root)
    else:
        render_matched(root)


def render_replay(root):
    summary, predictions = load_wind_replay(root)
    window = st.segmented_control('Wind replay dates', ['January–November 2026', 'October–November 2026'],
                                  default='January–November 2026', required=True, key='wind_replay_window')
    cutoff = '2026-10-01' if window == 'October–November 2026' else summary['first_delivery_date']
    key = 'oct_nov_scores' if window == 'October–November 2026' else 'daily_scores'
    scores = pd.DataFrame(summary[key])
    scores['Model'] = scores.model.map(WIND_MODEL_NAMES)
    simple_error = float(scores.loc[scores.model.eq(WIND_BASELINE), 'mae'].iloc[0])
    scores['Error reduction vs. simple (%)'] = 100 * (1 - scores.mae / simple_error)
    columns = {'n': 'Observed days', 'mae': 'MAE ($/MWh)', 'rmse': 'RMSE ($/MWh)', 'bias': 'Bias ($/MWh)'}
    table = scores.set_index('Model')[[*columns, 'Error reduction vs. simple (%)']].rename(columns=columns)
    leader = WIND_MODEL_NAMES[scores.iloc[0].model]
    st.metric('Lowest replay MAE ($/MWh)', f'{table.iloc[0]["MAE ($/MWh)"]:.2f}', border=True)
    st.caption(f'{leader} · {int(table.iloc[0]["Observed days"])} common observed days · retrospective')
    st.dataframe(table.round(2), alt='Wind forecast models ranked by mean absolute error')

    predictions = predictions.loc[predictions.delivery_date.ge(cutoff)]
    wide = predictions.pivot(index='delivery_date', columns='model', values='prediction').rename(columns=WIND_MODEL_NAMES)
    wide.insert(0, 'Observed', predictions.groupby('delivery_date').actual.first())
    lines = st.multiselect('Show wind forecast lines', list(wide.columns),
                           default=list(dict.fromkeys(['Observed', WIND_MODEL_NAMES[WIND_BASELINE], leader])),
                           key='wind_replay_lines')
    if lines:
        st.line_chart(wide[lines], x_label='Pacific delivery date', y_label='Wind capture price ($/MWh)',
                      alt='Observed and forecast SP15 wind capture prices in the retrospective replay')
    with st.expander('Wind replay method and data'):
        st.write('The models refit weekly on up to 730 earlier calendar days, with labels through D−3. '
                 'The CNN forecasts signed SP15 prices and wind exports for each UTC hour. Its blend averages '
                 'the CNN and daily XGBoost forecasts. The actuals use CAISO-wide exports, and their original '
                 'publication and revisions have yet to be verified.')
        missing = [day for day in summary['missing_actual_dates'] if day >= cutoff]
        if missing:
            st.caption(f'Incomplete observed days excluded from scoring ({", ".join(missing)}).')
        st.download_button('Download wind replay', predictions.to_csv(index=False),
                           'wind_model_predictions.csv', mime='text/csv')


def render_matched(root):
    folder = Path(root) / 'reports/wind_bess'
    try:
        scores = pd.read_csv(folder / 'capture_scores.csv')
        predictions = pd.read_csv(folder / 'capture_predictions.csv', parse_dates=['delivery_date'])
    except (OSError, ValueError) as exc:
        st.warning(f'Build the wind and battery report to load this comparison. {exc}')
        return
    st.caption(f"October–November 2026 · {int(scores.days.min())} observed days common to wind and solar · retrospective")
    summary = scores.pivot(index='model', columns='technology', values='mae_usd_mwh')
    baseline = summary.loc['Simple forecast']
    summary = summary.rename(columns={'solar': 'Solar MAE ($/MWh)', 'wind': 'Wind MAE ($/MWh)'})
    summary['Wind error reduction vs. simple (%)'] = 100 * (1 - summary['Wind MAE ($/MWh)'] / baseline['wind'])
    st.dataframe(summary.round(2), alt='Solar and wind model errors on the same observed dates')
    wind = predictions.loc[predictions.technology.eq('wind')].set_index('delivery_date')
    lines = ['actual', 'Simple forecast', 'Ridge: past values', 'XGBoost: past values']
    draw = st.multiselect('Show lines', lines, default=lines, key='wind_result_lines',
                          format_func=lambda value: 'Observed' if value == 'actual' else value)
    if draw:
        st.line_chart(wind[draw].rename(columns={'actual': 'Observed'}), y_label='Wind capture price ($/MWh)',
                      x_label='Pacific delivery date', alt='Observed and predicted daily SP15 wind capture prices')
    st.caption('Lower MAE is better. All models use the same delayed price and generation features for their own technology.')
    with st.expander('Method and data'):
        st.write('Models were refit weekly on up to 730 earlier calendar days. The same dates, eligible inputs, and model '
                 'settings apply to both technologies. Weather forecasts remain available in the separate solar study.')
        st.download_button('Download wind predictions', wind.to_csv(), 'wind_predictions.csv', mime='text/csv')
