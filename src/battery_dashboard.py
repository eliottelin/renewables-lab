"""Streamlit battery comparison on validated SP15 price history."""

from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from src import f5_results
from src.battery import Battery, FORECAST, simulate, summarize
from src.caiso_pipeline import TZ
from src.dashboard_data import source_paths
from src.wind_forecast import load_hours


PAST_PRICES = 'past_prices'


@st.cache_data(show_spinner=False, max_entries=4)
def prices(root, fingerprint):
    return load_hours(root).lmp_usd_per_mwh


@st.cache_data(show_spinner=False, max_entries=4)
def replay_models(root: Path, fingerprint: int) -> tuple[date, date, dict[str, float]]:
    summary = f5_results.load_summary(root)
    scores = summary['periods']['jan_nov']['hourly_scores']
    ranked = {row['model']: float(row['price_mae_usd_per_mwh'])
              for row in sorted(scores, key=lambda row: row['price_mae_usd_per_mwh'])}
    first = date.fromisoformat(summary['first_delivery_date'])
    last = date.fromisoformat(summary['last_delivery_date'])
    return first, last, ranked


@st.cache_data(show_spinner=False, max_entries=4)
def replay_prices(path: Path, model: str, fingerprint: int) -> tuple[pd.Series, pd.Series]:
    hourly = pd.read_parquet(path, columns=['interval_start_utc', 'actual_price', 'predicted_price'],
                             filters=[('model', '==', model)]).set_index('interval_start_utc')
    return hourly['actual_price'], hourly['predicted_price']


def render(root):
    st.subheader('Battery energy arbitrage')
    st.caption('Standalone grid charging at historical SP15 day-ahead prices.')
    root = Path(root)
    sources = source_paths(root)
    archive = root / f5_results.FOLDER / 'hourly_predictions.parquet'
    model = PAST_PRICES
    forecast_name = FORECAST
    replay_bounds = None
    if archive.is_file():
        try:
            summary = archive.with_name('summary.json')
            first, last, scores = replay_models(root, summary.stat().st_mtime_ns)
            labels = {name: f'{f5_results.LABELS[name]} (F5 replay)' for name in scores}
        except (OSError, ValueError, KeyError) as exc:
            st.caption(f'Saved F5 hourly forecasts are unavailable. {exc}')
        else:
            options = [*scores, PAST_PRICES]
            labels[PAST_PRICES] = 'Past hourly prices (D−3/D−7)'
            model = st.selectbox('Dispatch price forecast', options, format_func=labels.__getitem__,
                                 key='bess_forecast_model') or PAST_PRICES
            if model != PAST_PRICES:
                replay_bounds = (first, last)
                forecast_name = labels[model]
                st.caption(f'Historical replay · {first:%b %d, %Y} to {last:%b %d, %Y} · '
                           f'${scores[model]:.3f}/MWh hourly SP15 MAE on the common F5 sample.')
            else:
                st.caption('F5 replay choices are ordered by hourly SP15 price error.')
    try:
        forecast_prices = None
        if replay_bounds is not None:
            first, last = replay_bounds
            history, forecast_prices = replay_prices(archive, model, archive.stat().st_mtime_ns)
        else:
            fingerprint = tuple((str(path), path.stat().st_mtime_ns) for path in sources)
            history = prices(str(root), fingerprint)
            first = history.index.min().tz_convert(TZ).date()
            last = history.index.max().tz_convert(TZ).date()
    except (OSError, ValueError, KeyError) as exc:
        st.error(f'Unable to load SP15 prices. {exc}')
        return
    replay = replay_bounds is not None
    with st.form('battery_scenario'):
        a, b = st.columns(2)
        default_day = first if replay else max(first, min(date(2025, 6, 1), last))
        day = a.date_input('Start date (Pacific)', default_day, min_value=first, max_value=last,
                           key='bess_f5_start' if replay else 'bess_start')
        count = b.number_input('Delivery days', 1, 31, 7, key='bess_days')
        a, b, c = st.columns(3)
        power = a.number_input('Power limit (MW)', 1, 1000, 20, key='bess_power')
        duration = b.number_input('Stored duration (hours)', 1., 12., 4., step=.5, key='bess_duration')
        efficiency = c.slider('Round-trip efficiency (%)', 60, 100, 85, key='bess_efficiency')
        with st.expander('Cycling, wear and price spreads'):
            a, b, c = st.columns(3)
            cycles = a.number_input('Full-equivalent cycles per day', .25, 3., 1., step=.25, key='bess_cycles')
            wear = b.number_input('Wear cost ($/MWh discharged)', 0., 100., 5., step=1., key='bess_wear')
            spread = c.slider('Within-day price spread multiplier', 0., 2., 1., step=.1, key='bess_spread')
        run = st.form_submit_button('Run battery scenario', type='primary')

    if run:
        st.session_state.pop('battery_result', None)
        if (last-day).days+1 < count:
            st.warning(f'Choose dates ending on or before {last:%b %d, %Y}.')
            return
        try:
            battery = Battery(power, power*duration, efficiency/100, cycles, wear)
            with st.spinner('Comparing the battery schedules…'):
                plan, skipped = simulate(history, day, count, battery, spread, forecast_prices=forecast_prices)
            if replay:
                plan.loc[plan.strategy.eq(FORECAST), 'strategy'] = forecast_name
            st.session_state['battery_result'] = (plan, skipped, battery, spread)
        except (ValueError, RuntimeError) as exc:
            st.warning(str(exc))
            return
    saved = st.session_state.get('battery_result')
    if saved is None:
        return
    plan, skipped, battery, spread = saved
    totals = summarize(plan)
    if forecast_name not in totals.index:
        return
    dates = sorted(plan.delivery_date.unique())
    st.caption(f'{dates[0]} to {dates[-1]} · {len(dates)} scored days · '
               f'{battery.power_mw:g} MW / {battery.energy_mwh:g} MWh stored · '
               f'{battery.round_trip_efficiency:.0%} round-trip efficiency · {spread:g}× price spread')
    if skipped:
        st.caption(f'{len(skipped)} days excluded from all strategies because required prices were missing.')
    columns = st.columns(len(totals))
    for column, (name, row) in zip(columns, totals.iterrows()):
        column.metric(str(name), f"${row['energy_margin_usd']:,.0f}", help='Gross arbitrage margin minus assumed wear.')
    st.caption('All values are energy margin after wear. Perfect foresight is the hindsight ceiling.')
    with st.expander('Charging costs, sales and wear'):
        st.dataframe(totals.rename(columns={
            'charge_mwh': 'Charged MWh', 'discharge_mwh': 'Discharged MWh',
            'purchase_cost_usd': 'Charging cost ($)', 'sale_revenue_usd': 'Discharge sales ($)',
            'gross_arbitrage_usd': 'Gross arbitrage ($)', 'wear_usd': 'Assumed wear ($)',
            'energy_margin_usd': 'Energy margin ($)',
        }).round(2), alt='Charge, discharge and margin by schedule')
        st.download_button('Download hourly schedules', plan.to_csv(index=False), 'battery_dispatch.csv', 'text/csv')
    a, b = st.columns(2)
    strategy = a.selectbox('Dispatch to inspect', list(totals.index), index=list(totals.index).index(forecast_name),
                           key='bess_strategy')
    selected = b.selectbox('Delivery day', dates, key='bess_detail_day')
    hourly = plan.loc[plan.strategy.eq(strategy) & plan.delivery_date.eq(selected)].copy()
    hourly.index = hourly.interval_start_utc.dt.tz_convert(TZ).dt.strftime('%H:%M %Z')
    hourly['Grid charge'] = -hourly.charge_mwh
    hourly['Grid discharge'] = hourly.discharge_mwh
    st.bar_chart(hourly[['Grid charge', 'Grid discharge']], y_label='Energy per hour (MWh)', x_label='Pacific delivery hour',
                 alt='Grid charging below zero and grid discharge above zero')
    a, b = st.columns(2)
    a.line_chart(hourly[['stored_mwh']].rename(columns={'stored_mwh': 'Stored MWh'}),
                 alt='Stored energy at the end of each delivery hour')
    b.line_chart(hourly[['price_usd_mwh', 'predicted_price_usd_mwh']].rename(columns={
        'price_usd_mwh': 'Settlement price', 'predicted_price_usd_mwh': 'Predicted price',
    }), y_label='$/MWh', alt='Forecast and settlement prices for the battery schedule')
    with st.expander('How dispatch works'):
        st.write('Fixed hours charges from 10 a.m. to 4 p.m. and discharges from 5 p.m. to 11 p.m. '
                 'Perfect foresight plans with the recorded settlement-price series.')
        if replay:
            st.write('F5 replay schedules dispatch with saved hourly forecasts and settles against the observed SP15 '
                     'series at matching UTC hours. The spread control scales deviations from each series’ daily mean.')
        else:
            st.write('Predicted prices uses matching hours from three and seven days earlier.')
        st.write('Each schedule starts and ends the day empty. Power, stored energy, efficiency and cycles '
                 'constrain dispatch. This energy-only screen excludes capex, capacity payments and ancillary services.')
