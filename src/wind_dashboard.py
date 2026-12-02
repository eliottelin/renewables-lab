"""Same-date benchmark and model accuracy for wind and solar."""

from pathlib import Path

import pandas as pd
import streamlit as st


def render(root):
    st.subheader('Wind capture forecast evaluation')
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
