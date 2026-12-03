"""Streamlit market history and capture-price analysis."""

from datetime import date, timedelta
from decimal import Decimal
import json
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from src.caiso_pipeline import expected_index, sha256
from src.dashboard_data import market_history, source_paths
from src.m2_analysis import add_benchmark, capture_table, load_built, negative_exposure
from src.market_value import period_values


@st.cache_data(show_spinner=False)
def cached_bundle(root: Path, fingerprint):
    return load_built(root)


@st.cache_data(show_spinner=False)
def all_market_history(root: Path, stamp, _hourly):
    return market_history(root, _hourly)


def render(root: Path) -> None:
    try:
        folder = root / 'data/processed/m2_2025'
        manifest_path = folder / 'analysis_manifest.json'
        if not manifest_path.exists():
            st.info('Market history needs the local data cache. See docs/DATA_CACHE.md for setup.')
            return
        manifest_bytes = manifest_path.read_bytes()
        metadata = json.loads(manifest_bytes)
        output_stats = [(folder / name).stat() for name in metadata['output_sha256']]
        fingerprint = (sha256(manifest_bytes), tuple((stat.st_mtime_ns, stat.st_size) for stat in output_stats))
        hourly, tables, manifest = cached_bundle(root, fingerprint)
        source_stamp = tuple((path, path.stat().st_mtime_ns) for path in source_paths(root))
        hourly = all_market_history(root, (fingerprint, source_stamp), hourly)
    except (OSError, ValueError, KeyError) as exc:
        st.error(f'Market files could not be verified: {exc}')
        st.code('python scripts/build_m2.py')
        return

    market_first = hourly.index.min().tz_convert('America/Los_Angeles').date()
    market_last = hourly.index.max().tz_convert('America/Los_Angeles').date()
    st.sidebar.header('Market history filters')
    st.sidebar.caption(f'Explore the market only · {market_first:%b %Y}–{market_last:%b %Y}')
    technology = st.sidebar.selectbox(
        'Technology', ['solar', 'wind'], format_func=str.title, key='market_technology', persist_state='session',
    )
    hub = st.sidebar.selectbox(
        'Price hub', ['SP15', 'NP15', 'ZP26'], key='market_hub', persist_state='session',
        help='A regional price benchmark. Changing the hub keeps the same CAISO-wide generation weights.',
    )
    periods: dict[str, tuple[date, date] | None] = {}
    for month in pd.date_range(market_first.replace(day=1), market_last, freq='MS'):
        start = max(month.date(), market_first)
        end = min((month + pd.offsets.MonthEnd()).date(), market_last)
        periods[month.strftime('%B %Y')] = (start, end)
    periods['All available'] = (market_first, market_last)
    periods['Full year 2025'] = (date(2025, 1, 1), date(2025, 12, 31))
    periods['Custom dates'] = None

    def apply_date_preset() -> None:
        chosen = periods[st.session_state.date_preset]
        if chosen is not None:
            st.session_state.delivery_start, st.session_state.delivery_end = chosen

    def use_custom_dates() -> None:
        st.session_state.date_preset = 'Custom dates'

    st.session_state.setdefault('date_preset', 'June 2025')
    st.session_state.setdefault('delivery_start', date(2025, 6, 1))
    st.session_state.setdefault('delivery_end', date(2025, 6, 30))
    st.sidebar.selectbox(
        'Date range', list(periods), key='date_preset', on_change=apply_date_preset, persist_state='session',
    )
    with st.sidebar.expander('Edit start and end dates'):
        first = st.date_input(
            'Start date (Pacific)', min_value=market_first, max_value=market_last,
            key='delivery_start', on_change=use_custom_dates, persist_state='session',
        )
        last = st.date_input(
            'End date (Pacific)', min_value=market_first, max_value=market_last,
            key='delivery_end', on_change=use_custom_dates, persist_state='session',
        )
        st.caption('Changes update market history immediately. Forecast controls are in Try a model.')

    render_market(first, last, hourly, tables, manifest, technology, hub)


def formatted(value, digits=2):
    return f'{value:,.{digits}f}' if pd.notna(value) else 'Unavailable'


def open_valuation_with_price(first: date, last: date, price: Decimal) -> None:
    from src.finance.cases import Sp15SolarPrice

    st.session_state.valuation_price_handoff = Sp15SolarPrice(first, last, price)
    st.session_state.dashboard_view = 'Project valuation'


def render_market(first, last, hourly, tables, manifest, technology, hub):
    st.subheader('What did generation earn at market prices?')
    if first > last:
        st.info('Choose an end date on or after the start date.')
        return
    end = last + timedelta(days=1)
    selected = hourly.reindex(expected_index(first.isoformat(), end.isoformat(), 'h'))
    scenario = selected.assign(lmp_usd_per_mwh=selected[hub])
    result = add_benchmark(period_values(scenario, technology, len(scenario)), selected[hub], np.ones(len(scenario)))
    if hub != 'SP15' and (first < date(2025, 1, 1) or last > date(2025, 12, 31)):
        st.caption('NP15 and ZP26 prices are available for 2025 only.')
    if selected.load_mw.isna().all():
        st.caption('Demand data is unavailable for this period.')
    st.caption(f'{technology.title()} · {hub} prices · {first:%b %d, %Y}–{last:%b %d, %Y} · Pacific delivery dates')
    capture_price, flat_price, discount, coverage = st.columns(4)
    capture_price.metric(
        'Export capture price ($/MWh)', formatted(result['export_capture_price']),
        help='The average price weighted by exported MWh.',
    )
    flat_price.metric(
        'Time-weighted price ($/MWh)', formatted(result['time_weighted_price']),
        help='The flat market-price benchmark gives each hour equal weight.',
    )
    discount.metric(
        'Capture discount ($/MWh)', formatted(result['capture_discount_usd_per_mwh']),
        help='Flat benchmark minus capture price. A negative value indicates a premium.',
    )
    coverage.metric(
        'Generation/price hours', f"{result['available_hours']:,}/{result['expected_hours']:,}",
        help='Usable hourly observations divided by expected hours.',
    )
    if result['status'] != 'ok':
        st.warning('Capture price is unavailable. It requires complete generation and price data and positive exports.')
    elif pd.notna(result['capture_discount_usd_per_mwh']):
        difference = result['capture_discount_usd_per_mwh']
        direction = 'below' if difference >= 0 else 'above'
        st.caption(f"{technology.title()} captured ${abs(difference):.2f}/MWh {direction} the flat benchmark.")
    if technology == 'solar' and hub == 'SP15' and result['status'] == 'ok':
        price = Decimal(str(result['export_capture_price'])).quantize(Decimal('.01'))
        st.button(
            'Use capture price in valuation', key='use_market_capture_in_valuation', icon=':material/arrow_forward:',
            help='Prefill the year-one merchant capture price with this observed SP15 solar price.',
            on_click=open_valuation_with_price, args=(first, last, price),
        )
    overview, capture, context = st.tabs(['Market activity', 'Capture value', 'Prices & output'])
    with overview:
        delivery_hours = selected.index.tz_convert('UTC').tz_localize(None)
        chart = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=.07)
        for field, label, color in [('solar_mwh_export', 'Solar', '#D68C00'), ('wind_mwh_export', 'Wind', '#009E73')]:
            chart.add_trace(go.Scatter(x=delivery_hours, y=selected[field], name=label, line_color=color), row=1, col=1)
        chart.add_trace(
            go.Scatter(x=delivery_hours, y=selected.load_mw, name='Electricity demand', line_color='#8064A2'), row=2, col=1,
        )
        chart.add_trace(
            go.Scatter(x=delivery_hours, y=selected[hub], name=f'{hub} price', line_color='#0072B2'), row=3, col=1,
        )
        for row, label in enumerate(('Hourly energy (MWh)', 'Demand (MW)', 'Price ($/MWh)'), start=1):
            chart.update_yaxes(title_text=label, row=row, col=1)
        chart.add_hline(y=0, line_color='gray', row=3, col=1)
        chart.update_xaxes(title_text='UTC delivery hour', row=3, col=1)
        chart.update_layout(height=650, legend_orientation='h', hovermode='x unified', margin={'t': 40, 'b': 35})
        st.plotly_chart(chart, width='stretch')
        st.caption('Filters use Pacific dates. The chart uses UTC to keep repeated daylight-saving hours distinct.')
    with capture:
        frequency = st.radio('Calendar aggregation', ['daily', 'monthly'], horizontal=True)
        calendar = capture_table(selected, frequency)
        calendar = calendar.loc[calendar.hub.eq(hub) & calendar.technology.eq(technology)]
        signed = st.checkbox('Show signed-net sensitivity', help='Includes reported negative generation.')
        chart = go.Figure()
        fields = [
            ('export_capture_price', 'Generation-weighted price'),
            ('time_weighted_price', 'Flat market-price benchmark'),
        ]
        if signed:
            fields.append(('net_value_per_net_mwh', 'Signed-net sensitivity'))
        for field, label in fields:
            chart.add_scatter(x=calendar.period, y=calendar[field], mode='lines+markers', name=label, connectgaps=False)
        chart.update_layout(
            yaxis_title='$/MWh (signed series: $/net MWh)', xaxis_title='Pacific calendar period',
            legend_orientation='h', hovermode='x unified',
        )
        st.plotly_chart(chart, width='stretch')
        st.caption('Calendar periods need complete hourly coverage. The cards summarize the selected window.')
        with st.expander('See period values and download'):
            headings = {
                'period': 'Period', 'export_capture_price': 'Capture price ($/MWh)',
                'time_weighted_price': 'Flat price ($/MWh)', 'capture_discount_usd_per_mwh': 'Discount ($/MWh)',
                'available_hours': 'Usable hours', 'expected_hours': 'Expected hours', 'status': 'Coverage',
            }
            st.dataframe(calendar[list(headings)].rename(columns=headings), hide_index=True, width='stretch')
            st.download_button(
                'Download displayed period results', calendar.to_csv(index=False),
                file_name=f'{technology}_{hub}_{frequency}.csv', mime='text/csv',
            )
        with st.expander('Alternative calculations and percentage comparisons'):
            c1, c2, c3 = st.columns(3)
            c1.metric('Signed net value ($/net MWh)', formatted(result['net_value_per_net_mwh']))
            c2.metric('Capture ratio', formatted(result['capture_ratio'], 3))
            c3.metric('Capture discount (%)', formatted(result['capture_discount_pct']))
            st.caption('Ratios require a benchmark above $1/MWh. Signed valuation assumes imports settle at the hub price.')
    with context:
        exposure = negative_exposure(selected).loc[lambda frame: frame.hub.eq(hub) & frame.technology.eq(technology)].iloc[0]
        st.subheader('How much generation faced negative prices?')
        exports, hours = st.columns(2)
        exports.metric('Energy exported at negative prices', f"{exposure['export_share_at_negative_prices_pct']:.1f}%")
        hours.metric('Negative-price hours', f"{int(exposure['negative_price_hours']):,}")
        st.caption('Exposure uses all available matched hours. Check coverage before interpreting a partial period.')
        st.subheader('Does the price location matter?')
        monthly = tables['monthly_capture']
        comparison = monthly.loc[monthly.technology.eq(technology)]
        chart = go.Figure()
        for name, group in comparison.groupby('hub'):
            chart.add_scatter(x=group.period, y=group.export_capture_price, name=name, mode='lines+markers', connectgaps=False)
        chart.update_layout(yaxis_title='Capture price ($/MWh)', xaxis_title='2025 calendar month', legend_orientation='h')
        st.plotly_chart(chart, width='stretch')
        st.caption('These 2025 hub comparisons use the same generation weights across hubs and ignore the date filter.')
        with st.expander('Compare high-output days and detailed negative-price exposure'):
            groups = tables['high_output_days'].groupby('group').agg(
                days=('period', 'size'), mean_solar_capture=('export_capture_price', 'mean'),
                mean_price=('time_weighted_price', 'mean'), mean_load_mw=('mean_load_mw', 'mean'),
            )
            st.dataframe(groups, width='stretch')
            st.dataframe(exposure.astype(str).to_frame('Value'), width='stretch')
            st.caption('2025 SP15 comparison of top-quartile solar output days with other complete days.')
    with st.expander('Definitions, data coverage and source comparison'):
        st.markdown(
            'Capture price is sum(export MWh × price) / sum(export MWh). Export energy is positive reported '
            'MW × 5/60 hours, summed hourly. Prices retain their sign. The signed sensitivity uses net MWh '
            'and requires a positive, stable denominator.'
        )
        st.write(
            'This regional benchmark pairs CAISO-wide generation with hub prices. The pipeline treats fuel labels '
            'as interval starts. Two unidentified fall-back hours make November and full-year 2025 capture unavailable.'
        )
        st.dataframe(tables['lbl_reference'], hide_index=True, width='stretch')
        st.caption('Berkeley Lab uses different plant profiles, real-time nodal prices, curtailment treatment, and capacity value.')
        st.caption(f"Market analysis version {manifest['analysis_id']} · Local data cache")
