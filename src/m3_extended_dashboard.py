"""Understandable forecast results; reads saved artifacts without fitting models."""
from pathlib import Path
from datetime import date
import plotly.graph_objects as go
import streamlit as st
from src.m3_extended_artifacts import load_extended


def model_labels(lock):
    labels={'last_available':'Latest available value','weekly_persistence':'Same day last week',
            'trailing_7':'Recent seven-value average','weekday_seasonal':'Same-weekday average',
            'ewm_7':'Recent weighted average','latest_weekly_blend':'Simple forecast (recent + weekly)',
            'ensemble':'Ensemble (exploratory)'}
    family={'ridge':'Ridge','elastic':'Elastic net','forest':'Random forest','hist':'Histogram boosting',
            'xgb':'XGBoost','residual_xgb':'XGBoost baseline correction','svr':'Support-vector regression'}
    for name in lock['family_representatives']:
        labels[name]=family[lock['configs'][name]['family']]+(' (preselected)' if name==lock['selected_archived'] else ' (exploratory)')
    labels[lock['selected_calendar']]='Calendar-only model'
    return labels


def comparison_figure(frame,models,labels,error=False):
    fig=go.Figure()
    if not error:
        actual=frame.groupby('delivery_date').actual.first()
        fig.add_scatter(x=actual.index,y=actual,name='Observed capture price',line={'color':'#9C6ADE','width':2.5})
    for name in models:
        group=frame.loc[frame.model.eq(name)].sort_values('delivery_date')
        values=(group.prediction-group.actual).abs().expanding().mean() if error else group.prediction
        label=labels.get(name,name)
        color='#0072B2' if label.startswith('XGBoost (') else '#CC79A7' if label.startswith('Ridge') else '#888888' if label.startswith('Simple forecast') else None
        line={'color':color,'width':2}
        if label.startswith('Simple forecast'):line['dash']='dash'
        fig.add_scatter(x=group.delivery_date,y=values,name=label,line=line,connectgaps=False)
    fig.update_layout(xaxis_title='Pacific delivery date',yaxis_title='Average absolute error ($/MWh)' if error else 'Solar capture price ($/MWh)',
                      hovermode='x unified',legend={'orientation':'h','y':1.15,'itemclick':False,'itemdoubleclick':False},margin={'t':70,'b':35},height=430)
    fig.update_xaxes(type='date')
    if not error:fig.add_hline(y=0,line_color='#cccccc',line_width=1)
    return fig


def render_previous(root):
    st.subheader('Forecast comparison')
    st.caption('Solar · SP15 hub benchmark · April–September 2026 · 183 historical test days')
    folder=Path(root)/'data/processed/m3_extended_v1'
    if not (folder/'experiment_manifest.json').exists():
        st.info('Build the expanded study first: python scripts/build_m3_extended.py --offline');return
    try:tables,lock,c,manifest=load_extended(root)
    except (ValueError,OSError,KeyError) as exc:
        st.error(f'Forecast files could not be verified: {exc}');return
    labels=model_labels(lock);base,champ=lock['selected_baseline'],lock['selected_archived']
    xgb=next(name for name in lock['family_representatives'] if lock['configs'][name]['family']=='xgb')
    scores=tables['scores'].query("partition == 'test'").set_index('model')
    a,b,d=st.columns(3)
    help_text='Average absolute error across all 183 test days, in dollars per MWh. Lower is better. This is an error measure, not a forecast for tomorrow.'
    a.metric('Simple forecast error ($/MWh)',f"{scores.loc[base,'mae']:.2f}",help=help_text+' Uses a fixed blend of recent and weekly values.')
    b.metric('Ridge error ($/MWh)',f"{scores.loc[champ,'mae']:.2f}",help=help_text+' This was the model selected before the test.')
    d.metric('XGBoost error ($/MWh)',f"{scores.loc[xgb,'mae']:.2f}",help=help_text+' Promising exploratory result; not the preselected overall winner.')
    gain=100*(scores.loc[base,'mae']-scores.loc[xgb,'mae'])/scores.loc[base,'mae']
    test=tables['predictions'].query("partition == 'test'")
    left,right=st.columns([1,2])
    periods={'All test dates':None,**{date(2026,month,1).strftime('%B %Y'):f'2026-{month:02d}' for month in range(4,10)}}
    period=left.selectbox('Forecast dates',list(periods),key='m3_extended_period',help='Changes the chart and download. The three summary cards always cover all 183 test days.')
    ids=[name for name in test.model.unique() if name not in [base,xgb]]
    with right.expander('Other models'):
        chosen=st.multiselect('Additional models',[labels[name] for name in ids],default=[],key='m3_extra_lines')
    reverse={value:key for key,value in labels.items()}
    models=[base,xgb]+[reverse[name] for name in chosen]
    shown=test if periods[period] is None else test.loc[test.delivery_date.str.startswith(periods[period])]
    st.plotly_chart(comparison_figure(shown,models,labels),width='stretch',key='expanded_forecast_chart_v2')
    st.caption('Observed: purple · XGBoost: blue · Simple forecast: dashed. Lower error is better.')
    with st.expander('See how forecast error builds over time'):
        st.plotly_chart(comparison_figure(shown,models,labels,error=True),width='stretch',key='expanded_error_chart')
        st.caption('Each point is average absolute error so far in the displayed period. Lower is better. Choosing a month restarts the average at that month; it does not retrain models.')
    with st.expander('Compare all models and download the numbers'):
        display=tables['scores'].query("partition == 'test'").sort_values('mae').copy();display['model']=display.model.map(labels)
        st.dataframe(display[['model','mae','rmse','bias','n']].rename(columns={'model':'Forecast','mae':'Average error ($/MWh)','rmse':'Large-miss error / RMSE ($/MWh)','bias':'Average over/underestimate ($/MWh)','n':'Days'}),hide_index=True,width='stretch')
        st.caption('MAE measures average miss size. RMSE gives large misses more weight. Positive bias means forecasts were too high on average. This table always covers the full test; rankings do not change which model was selected beforehand.')
        st.download_button('Download forecasts for the displayed period',shown.to_csv(index=False),file_name='m3_expanded_forecasts.csv',mime='text/csv')
    with st.expander('Did more history help?'):
        st.write('For the same ridge settings, two years of history helped more than one year during development. Using every older observation was slightly worse than two years. More data did not automatically produce a reliable test advantage.')
        st.dataframe(tables['history_feature_comparison'].rename(columns={'history_window':'History window (calendar days)','feature_track':'Inputs','mae':'Development average error ($/MWh)'}),hide_index=True,width='stretch')
    with st.expander('Where did forecasts struggle?'):
        relevant=models or [base,champ,xgb]
        st.write('Compare months and conditions with their sample counts. Averages can hide periods when a model performs poorly.')
        for name in ['monthly_scores','error_slices']:
            table=tables[name];table=table.loc[table.partition.eq('test')&table.model.isin(relevant)].copy();table['model']=table.model.map(labels)
            st.dataframe(table.rename(columns={'model':'Forecast','n':'Days','mae':'Average error ($/MWh)','regime':'Condition'}),hide_index=True,width='stretch',height=240)
        st.caption('Conditions overlap and are defined from observed outcomes only for diagnosis. They are not tomorrow’s actual conditions fed into a forecast.')
        signs=tables['negative_sign_scores'];signs=signs.loc[signs.model.isin(relevant)].copy();signs['model']=signs.model.map(labels)
        st.dataframe(signs,hide_index=True,width='stretch',height=200)
        st.caption('Negative recall: how many genuinely negative days were caught. Precision: how many predicted-negative days were actually negative. These differ from price accuracy.')
    with st.expander('How the test works and what remains uncertain'):
        st.write('Each forecast is issued at 08:00 Pacific the day before delivery, using actual-based history only through three days before delivery (D−3). Models refit daily with settings locked before the test data were downloaded. Past actuals are assumed ready by that cutoff; original publication/revision records were not recovered.')
        st.write(f"Primary comparison: ridge versus the simple forecast. Average error-reduction 95% interval: [{c['ci95_low']:.2f}, {c['ci95_high']:.2f}] $/MWh; ridge won {c['test_month_wins']}/6 test months. XGBoost's exploratory interval is [−0.67, 2.30] $/MWh and also includes zero. These intervals describe average comparative error, not tomorrow's price range.")
        st.write('Next-day weather and official solar/load forecasts were excluded when their original issuance times could not be verified. Source price checks include the separate GHG component from May 2026. This combines system solar with a hub price and does not estimate a specific plant’s revenue.')
        st.dataframe(tables['feature_audit'],hide_index=True,width='stretch',height=220)
        st.caption(f"Experiment {manifest['experiment_id']}. Detailed methods: docs/M3_EXTENDED_PROTOCOL.md. Full report: reports/m3_extended_review.html.")


def render_weather(root):
    from src.weather_artifacts import load_study,LABELS
    import pandas as pd
    from plotly.subplots import make_subplots
    try:tables,lock,c,m=load_study(root)
    except (OSError,ValueError,KeyError) as exc:st.error(f'Updated study files could not be verified: {exc}');return
    st.subheader('Saved forecast results')
    base=lock['selected_baseline']
    predictions = tables['predictions']
    test = predictions.query("partition == 'test'")
    options = {
        'All test dates': 'Oct–Nov 2026 (final test)',
        'October 2026': 'October 2026',
        'November 2026': 'November 2026',
        'All evaluated dates': 'Jul 2025–Nov 2026 (includes model development)',
        'Custom dates': 'Custom dates',
    }
    period = st.selectbox(
        'Saved forecast period', list(options), format_func=options.__getitem__, key='weather_forecast_period',
        help='Use Oct–Nov to see how the models did on later dates set aside for testing. The longer range also includes dates used to develop the models.',
    )
    requested = (period, ())
    if period == 'Custom dates':
        first = date.fromisoformat(predictions.delivery_date.min())
        last = date.fromisoformat(predictions.delivery_date.max())
        dates = st.date_input('Chart dates', value=(date(2026, 10, 1), last),
                              min_value=first, max_value=last, key='weather_chart_dates')
        requested = (period, tuple(date.isoformat() for date in dates))
    complete = period != 'Custom dates' or len(requested[1]) == 2
    if st.button('Apply dates', key='apply_saved_forecast_dates', disabled=not complete):
        st.session_state['saved_forecast_selection'] = requested
    applied, dates = st.session_state.get('saved_forecast_selection', ('All test dates', ()))
    if (applied, dates) != requested:
        st.caption('Press Apply dates to update the chart and scores.')
    if applied == 'Custom dates':
        shown = predictions.loc[predictions.delivery_date.between(*dates)]
    elif applied == 'All evaluated dates':
        shown = predictions
    elif applied == 'All test dates':
        shown = test
    else:
        month = '2026-10' if applied == 'October 2026' else '2026-11'
        shown = test.loc[test.delivery_date.str.startswith(month)]
    scored=shown.loc[shown.actual.notna()].copy()
    errors=scored.assign(error=(scored.prediction-scored.actual).abs()).groupby('model').error.mean()
    count=scored.delivery_date.nunique()
    coverage = 'Includes dates used during model development' if shown.partition.eq('development').any() else 'Dates set aside for the final test'
    st.caption(f'{count} observed days · {coverage}')
    a,b,d=st.columns(3)
    for card,name,label in [(a,base,'Updated simple error ($/MWh)'),(b,'daily_xgb_weather','Weather XGBoost error ($/MWh)'),(d,'hourly_xgb','Hourly XGBoost error ($/MWh)')]:
        error=errors.get(name,float('nan'));card.metric(label,f'{error:.2f}' if pd.notna(error) else 'Unavailable',help='Mean absolute forecast error on the displayed observed dates. Lower is better.')
    line_options=['Observed','Simple forecast',LABELS['daily_xgb_weather'],LABELS['hourly_xgb']]
    selected=st.multiselect('Lines on chart',line_options,default=line_options,key='weather_forecast_lines')
    fig=go.Figure();actual=shown.groupby('delivery_date').actual.first()
    if 'Observed' in selected:
        fig.add_scatter(x=actual.index,y=actual,name='Observed',line={'color':'#9C6ADE','width':2.5},connectgaps=False)
    for name,color,dash in [(base,'#888888','dash'),('daily_xgb_weather','#0072B2','solid'),('hourly_xgb','#D55E00','solid')]:
        label='Simple forecast' if name==base else LABELS[name]
        if label not in selected:continue
        group=shown.loc[shown.model.eq(name)];fig.add_scatter(x=group.delivery_date,y=group.prediction,name=label,line={'color':color,'dash':dash},connectgaps=False)
    fig.update_layout(height=430,hovermode='x unified',yaxis_title='Capture price ($/MWh)',xaxis_title='Pacific delivery date',legend={'orientation':'h','y':1.15,'itemclick':'toggle','itemdoubleclick':'toggleothers'},margin={'t':65,'b':30})
    if not selected:fig.add_annotation(text='Select a line above to view forecasts.',showarrow=False,xref='paper',yref='paper',x=.5,y=.5)
    st.plotly_chart(fig,width='stretch',key='weather_forecast_chart_v1')
    with st.expander('Saved test scores and conclusion'):
        status='Provisional evidence criteria met.' if c['criteria_met'] else 'A dependable improvement was not established.'
        st.write(f"{status} Preselected {LABELS[c['selected_model']]}: {c['mae_reduction_pct']:.1f}% lower average error; 95% error-reduction interval [{c['ci95_low']:.2f}, {c['ci95_high']:.2f}] $/MWh. Two fresh months limit generalization.")
        display=tables['scores'].query("partition == 'test'").sort_values('mae').copy();display['model']=display.model.map(LABELS)
        st.dataframe(display[['model','n','mae','rmse','bias']].rename(columns={'model':'Model','n':'Days','mae':'Average miss ($/MWh)','rmse':'RMSE ($/MWh)','bias':'Bias ($/MWh)'}),hide_index=True,width='stretch')
        st.download_button('Download updated forecasts',shown.to_csv(index=False),file_name='weather_hourly_forecasts.csv',mime='text/csv')
    with st.expander('Hourly price and solar forecasts'):
        day=st.selectbox('Hourly example day',sorted(test.delivery_date.unique()),index=14,key='weather_hourly_day')
        component=tables['components'].loc[lambda f:f.delivery_date.eq(day)&f.model.eq('hourly_xgb')]
        times=pd.to_datetime(component.interval_start_utc,utc=True)
        chart=make_subplots(rows=2,cols=1,shared_xaxes=True,vertical_spacing=.12)
        for row,observed,predicted,label in [(1,'actual_price','predicted_price','Price ($/MWh)'),(2,'actual_solar_mwh','predicted_solar_mwh','Solar (MWh/hour)')]:
            chart.add_trace(go.Scatter(x=times,y=component[observed],name='Observed '+label,line={'color':'#9C6ADE'}),row=row,col=1)
            chart.add_trace(go.Scatter(x=times,y=component[predicted],name='Forecast '+label,line={'color':'#0072B2'}),row=row,col=1)
            chart.update_yaxes(title_text=label,row=row,col=1)
        chart.update_xaxes(title_text='UTC delivery hour',row=2,col=1);chart.update_layout(height=460,legend_orientation='h',hovermode='x unified')
        st.plotly_chart(chart,width='stretch',key='weather_hourly_components')
        st.caption('Forecast prices are weighted by forecast solar output. Observed generation is used only for evaluation.')
    with st.expander('Methods and data'):
        st.write('Original HRRR weather runs published before issuance; weekly model refits; actual-based history through D−3. Three regional weather proxies, not a plant-specific forecast. October–November was acquired only after choices were locked.')
        st.write(f"Complete weather share: {100*c['weather_mean_share']:.1f}%. Missing actual targets stay missing. Source weather publication is checked; actual price/generation revision vintages remain unverified. Study {m['experiment_id']}.")
        st.caption('Full results: reports/m3_weather_review.html · Protocol: docs/M3_WEATHER_PROTOCOL.md')


def render(root):
    if (Path(root)/'data/processed/m3_weather_v1/experiment_manifest.json').exists():
        render_weather(root)
        with st.expander('Archived experiments'):
            if st.checkbox('Load archived results',key='load_archived_results'):
                render_previous(root)
                from src.dashboard_runtime import ui_module
                with st.expander('Earlier experiment — January–March 2026'):
                    ui_module('src.m3_dashboard').render(root)
    else:render_previous(root)
