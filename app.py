"""Renewables learning dashboard: forecast results, on-demand replay and market history."""
from datetime import date,timedelta
from decimal import Decimal
import json
from pathlib import Path
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st
import src.dashboard_runtime as dashboard_runtime
from importlib import reload
from hashlib import sha256 as source_digest
runtime_digest=source_digest(Path(dashboard_runtime.__file__).read_bytes()).hexdigest()
if getattr(dashboard_runtime,'_source_digest',None)!=runtime_digest:
    dashboard_runtime=reload(dashboard_runtime)
    setattr(dashboard_runtime, '_source_digest', runtime_digest)
ui_module=dashboard_runtime.ui_module
from src.caiso_pipeline import expected_index,sha256
from src.market_value import period_values
from src.m2_analysis import load_built,add_benchmark,capture_table,negative_exposure

ROOT=Path(__file__).resolve().parent
st.set_page_config(page_title='Renewables Lab',layout='wide')
st.title('Renewables Lab')
st.caption('CAISO market analysis and project economics')


@st.cache_data(show_spinner=False)
def cached_bundle(fingerprint):
    return load_built(ROOT)


@st.cache_data(show_spinner=False)
def all_market_history(stamp, _hourly):
    from src.dashboard_data import market_history
    return market_history(ROOT, _hourly)


def render_market_page():
    market_error=None
    try:
        folder=ROOT/'data/processed/m2_2025';metadata=json.loads((folder/'analysis_manifest.json').read_text())
        fingerprint=(sha256((folder/'analysis_manifest.json').read_bytes()),tuple((name,(folder/name).stat().st_mtime_ns,(folder/name).stat().st_size) for name in metadata['output_sha256']))
        hourly,tables,manifest=cached_bundle(fingerprint)
    except (OSError,ValueError,KeyError) as exc:market_error=str(exc)

    if not market_error:
        try:
            from src.dashboard_data import source_paths
            source_stamp=tuple((str(p),p.stat().st_mtime_ns) for p in source_paths(ROOT))
            hourly=all_market_history((fingerprint,source_stamp), hourly)
        except (OSError,ValueError,KeyError) as exc:market_error=str(exc)
    market_first=hourly.index.min().tz_convert('America/Los_Angeles').date() if not market_error else date(2025,1,1)
    market_last=hourly.index.max().tz_convert('America/Los_Angeles').date() if not market_error else date(2025,12,31)

    st.sidebar.header('Market history filters')
    st.sidebar.caption(f'Explore the market only · {market_first:%b %Y}–{market_last:%b %Y}')
    technology=st.sidebar.selectbox('Technology',['solar','wind'],format_func=str.title,key='market_technology',persist_state='session')
    hub=st.sidebar.selectbox('Price hub',['SP15','NP15','ZP26'],help='A regional price benchmark. Changing the hub keeps the same CAISO-wide generation weights.',key='market_hub',persist_state='session')
    periods={}
    for month_start in pd.date_range(pd.Timestamp(market_first).replace(day=1),pd.Timestamp(market_last),freq='MS'):
        start=month_start.date();end=(month_start+pd.DateOffset(months=1)).date()
        periods[start.strftime('%B %Y')]=(max(start,market_first),min(end-timedelta(days=1),market_last))
    periods['All available']=(market_first,market_last)
    periods['Full year 2025']=(date(2025,1,1),date(2025,12,31));periods['Custom dates']=None


    def apply_date_preset():
        chosen=periods[st.session_state['date_preset']]
        if chosen is not None:st.session_state['delivery_start'],st.session_state['delivery_end']=chosen


    def use_custom_dates():st.session_state['date_preset']='Custom dates'


    st.session_state.setdefault('date_preset','June 2025')
    st.session_state.setdefault('delivery_start',date(2025,6,1));st.session_state.setdefault('delivery_end',date(2025,6,30))
    st.sidebar.selectbox('Date range',list(periods),key='date_preset',on_change=apply_date_preset,persist_state='session')
    with st.sidebar.expander('Edit start and end dates'):
        first=st.date_input('Start date (Pacific)',min_value=market_first,max_value=market_last,key='delivery_start',on_change=use_custom_dates,persist_state='session')
        last=st.date_input('End date (Pacific)',min_value=market_first,max_value=market_last,key='delivery_end',on_change=use_custom_dates,persist_state='session')
        st.caption('Changes update market history immediately. Forecast controls are in Try a model.')

    render_market(market_error, first, last, hourly if not market_error else None,
                  tables if not market_error else None, manifest if not market_error else None,
                  technology, hub)



def formatted(value,digits=2):return f'{value:,.{digits}f}' if pd.notna(value) else 'Unavailable'


def open_valuation_with_price(first: date, last: date, price: Decimal) -> None:
    from src.finance.cases import Sp15SolarPrice

    st.session_state.valuation_price_handoff = Sp15SolarPrice(first, last, price)
    st.session_state.dashboard_view = 'Project valuation'


def render_market(market_error, first, last, hourly, tables, manifest, technology, hub):
    st.subheader('What did generation earn at market prices?')
    if market_error:
        st.error(f'Market files could not be verified: {market_error}');st.code('.venv/bin/python scripts/build_m2.py');return
    if first>last:
        st.info('The end date must be on or after the start date. Correct it in the sidebar; forecasting views remain available.');return
    end=last+timedelta(days=1);selected=hourly.reindex(expected_index(first.isoformat(),end.isoformat(),'h'))
    scenario=selected.copy();scenario['lmp_usd_per_mwh']=selected[hub]
    result=add_benchmark(period_values(scenario,technology,len(scenario)),selected[hub],np.ones(len(scenario)))
    if hub!='SP15' and (first<date(2025,1,1) or last>date(2025,12,31)):st.caption('NP15/ZP26 are cached for 2025 only; outside that period their prices remain unavailable.')
    if selected.load_mw.isna().all():st.caption('Demand data is unavailable for this period; generation and SP15 prices remain usable.')
    st.caption(f'{technology.title()} · {hub} prices · {first:%b %d, %Y}–{last:%b %d, %Y} · Pacific delivery dates')
    columns=st.columns(4)
    columns[0].metric('Export capture price ($/MWh)',formatted(result['export_capture_price']),help='The price averaged using exported generation as weights. It answers: what price did this generation profile capture?')
    columns[1].metric('Time-weighted price ($/MWh)',formatted(result['time_weighted_price']),help='The flat market-price benchmark: each hour has the same weight, regardless of generation.')
    columns[2].metric('Capture discount ($/MWh)',formatted(result['capture_discount_usd_per_mwh']),help='Flat benchmark minus capture price. Positive means generation captured less than the flat benchmark; negative means a premium.')
    columns[3].metric('Generation/price hours',f"{result['available_hours']:,}/{result['expected_hours']:,}",help='Usable hourly observations divided by expected hours. Missing measurements are never treated as zero.')
    if result['status']!='ok':st.warning('Capture price is unavailable for this window because complete usable generation/price coverage and positive exports are required. Missing measurements are not zero.')
    elif pd.notna(result['capture_discount_usd_per_mwh']):
        difference=result['capture_discount_usd_per_mwh'];direction='below' if difference>=0 else 'above'
        st.caption(f"{technology.title()} captured ${abs(difference):.2f}/MWh {direction} the flat benchmark.")
    if technology == 'solar' and hub == 'SP15' and result['status'] == 'ok':
        price = Decimal(str(result['export_capture_price'])).quantize(Decimal('.01'))
        st.button(
            'Use capture price in valuation', key='use_market_capture_in_valuation', icon=':material/arrow_forward:',
            help='Prefill the year-one merchant capture price with this observed SP15 solar price.',
            on_click=open_valuation_with_price, args=(first, last, price),
        )
    overview,capture,context=st.tabs(['Market activity','Capture value','Prices & output'])
    with overview:
        x=selected.index.tz_convert('UTC').tz_localize(None)
        chart=make_subplots(rows=3,cols=1,shared_xaxes=True,vertical_spacing=.07)
        for field,label,color in [('solar_mwh_export','Solar','#D68C00'),('wind_mwh_export','Wind','#009E73')]:
            chart.add_trace(go.Scatter(x=x,y=selected[field],name=label,line_color=color),row=1,col=1)
        chart.add_trace(go.Scatter(x=x,y=selected.load_mw,name='Electricity demand',line_color='#8064A2'),row=2,col=1)
        chart.add_trace(go.Scatter(x=x,y=selected[hub],name=f'{hub} price',line_color='#0072B2'),row=3,col=1)
        for row,label in [(1,'Hourly energy (MWh)'),(2,'Demand (MW)'),(3,'Price ($/MWh)')]:chart.update_yaxes(title_text=label,row=row,col=1)
        chart.add_hline(y=0,line_color='gray',row=3,col=1);chart.update_xaxes(title_text='UTC delivery hour',row=3,col=1)
        chart.update_layout(height=650,legend_orientation='h',hovermode='x unified',margin={'t':40,'b':35})
        st.plotly_chart(chart,width='stretch')
        st.caption('Compare generation timing with prices. Dates are selected in Pacific time; the hourly chart uses UTC to keep repeated daylight-saving hours distinct. MW is a rate; MWh is energy over an hour. Associations do not establish causation.')
    with capture:
        frequency=st.radio('Calendar aggregation',['daily','monthly'],horizontal=True)
        calendar=capture_table(selected,frequency);calendar=calendar.loc[calendar.hub.eq(hub)&calendar.technology.eq(technology)]
        signed=st.checkbox('Show signed-net sensitivity',value=False,help='Also includes reported negative generation. This alternative can differ from the headline export-only calculation.')
        chart=go.Figure()
        fields=[('export_capture_price','Generation-weighted price'),('time_weighted_price','Flat market-price benchmark')]
        if signed:fields.append(('net_value_per_net_mwh','Signed-net sensitivity'))
        for field,label in fields:chart.add_scatter(x=calendar.period,y=calendar[field],mode='lines+markers',name=label,connectgaps=False)
        chart.update_layout(yaxis_title='$/MWh (signed series: $/net MWh)',xaxis_title='Pacific calendar period',legend_orientation='h',hovermode='x unified')
        st.plotly_chart(chart,width='stretch')
        st.caption('The whole selected window appears in the cards above. Calendar periods require full coverage; a partial month or missing-hour month is unavailable.')
        with st.expander('See period values and download'):
            cols=['period','export_capture_price','time_weighted_price','capture_discount_usd_per_mwh','available_hours','expected_hours','status']
            st.dataframe(calendar[cols].rename(columns={'period':'Period','export_capture_price':'Capture price ($/MWh)','time_weighted_price':'Flat price ($/MWh)','capture_discount_usd_per_mwh':'Discount ($/MWh)','available_hours':'Usable hours','expected_hours':'Expected hours','status':'Coverage'}),hide_index=True,width='stretch')
            st.download_button('Download displayed period results',calendar.to_csv(index=False),file_name=f'{technology}_{hub}_{frequency}.csv',mime='text/csv')
        with st.expander('Alternative calculations and percentage comparisons'):
            c1,c2,c3=st.columns(3)
            c1.metric('Signed net value ($/net MWh)',formatted(result['net_value_per_net_mwh']))
            c2.metric('Capture ratio',formatted(result['capture_ratio'],3));c3.metric('Capture discount (%)',formatted(result['capture_discount_pct']))
            st.caption('Ratios require a benchmark above $1/MWh to avoid misleading near-zero/negative percentages. Signed valuation applies hub prices to imports as an assumption, not actual station-service settlement.')
    with context:
        exposure=negative_exposure(selected).loc[lambda f:f.hub.eq(hub)&f.technology.eq(technology)].iloc[0]
        st.subheader('How much generation faced negative prices?')
        a,b=st.columns(2)
        a.metric('Energy exported at negative prices',f"{exposure['export_share_at_negative_prices_pct']:.1f}%",help='Share of observed export MWh occurring when the chosen hub price was negative. Uses matched observed hours.')
        b.metric('Negative-price hours',f"{int(exposure['negative_price_hours']):,}")
        st.caption('Negative market prices are retained in all calculations. Exposure uses available matched observations, so inspect coverage before interpreting a full period.')
        st.subheader('Does the price location matter?')
        comparison=tables['monthly_capture'].loc[tables['monthly_capture'].technology.eq(technology)];chart=go.Figure()
        for name,group in comparison.groupby('hub'):chart.add_scatter(x=group.period,y=group.export_capture_price,name=name,mode='lines+markers',connectgaps=False)
        chart.update_layout(yaxis_title='Capture price ($/MWh)',xaxis_title='2025 calendar month',legend_orientation='h')
        st.plotly_chart(chart,width='stretch');st.caption('Full-year context, independent of the date range. The same generation weights at different hubs isolate benchmark choice; these are not plant-specific prices.')
        with st.expander('Compare high-output days and detailed negative-price exposure'):
            groups=tables['high_output_days'].groupby('group').agg(days=('period','size'),mean_solar_capture=('export_capture_price','mean'),mean_price=('time_weighted_price','mean'),mean_load_mw=('mean_load_mw','mean'))
            st.dataframe(groups,width='stretch');st.dataframe(exposure.astype(str).to_frame('Value'),width='stretch')
            st.caption('Annual SP15 solar days: top-quartile output versus other complete days. These are descriptive associations, not forecast features or causal effects. The zero-price-floor diagnostic illustrates deleting negative prices; actual prices stay unchanged.')
    with st.expander('Definitions, data coverage and source comparison'):
        st.markdown('**Capture price:** sum(export MWh × price) / sum(export MWh). **Headline export energy:** positive reported aggregate MW × 5/60 hours, summed hourly. Negative prices remain signed. **Signed sensitivity:** net energy in numerator and denominator, with guards against a nonpositive or nearly cancelling denominator.')
        st.write('Generation is CAISO-wide while prices represent a hub: this is an illustrative benchmark, not actual plant revenue. Fuel interval labels are provisionally treated as interval starts. Two 2025 fall-back hours are unidentified, so November and full-year captures are unavailable. Missing observations are not zero.')
        st.dataframe(tables['lbl_reference'],hide_index=True,width='stretch')
        st.caption('Berkeley Lab uses different plant profiles, real-time nodal prices, curtailment treatment and capacity value. Compare energy separately from total value; this is context, not exact validation. See docs/M2_SOURCE_COMPARISON.md.')
        st.caption(f"Market analysis version {manifest['analysis_id']}. Cached local data; no downloads occur from dashboard interaction.")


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
            ui_module('src.m3_extended_dashboard').render(ROOT)
if market.open:
    with market:
        render_market_page()

if battery.open:
    with battery:
        ui_module('src.battery_dashboard').render(ROOT)

if valuation.open:
    with valuation:
        ui_module('src.valuation_dashboard').render()
