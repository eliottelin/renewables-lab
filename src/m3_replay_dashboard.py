"""Interactive historical refitting, only after an explicit button press."""
import json
from pathlib import Path
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from src.m3_extended_artifacts import load_extended
from src.m3_extended_dashboard import model_labels


def render_previous(root):
    st.subheader('Fit a model and replay one forecast')
    
    st.caption('Historical replay · choose a day, fit, then reveal the result.')
    if not (Path(root)/'data/processed/m3_extended_v1/experiment_manifest.json').exists():
        st.info('Build the expanded M3 study before running a replay.');return
    try:_,lock,_,manifest=load_extended(root)
    except (ValueError,OSError,KeyError) as exc:st.error(f'Replay files could not be verified: {exc}');return
    labels=model_labels(lock)
    choices=list(dict.fromkeys(lock['family_representatives']+[lock['selected_calendar'],'ensemble']))
    xgb=next(name for name in choices if name!='ensemble' and lock['configs'][name]['family']=='xgb')
    reverse={labels[name]:name for name in choices}
    with st.form('historical_model_replay'):
        selected=st.selectbox('Replay model',[labels[name] for name in choices],index=choices.index(xgb),help='Uses the saved settings from the experiment. Changing the model here does not change the official comparison.')
        day=st.select_slider('Replay delivery date (Pacific)',options=pd.date_range('2026-04-01','2026-09-30').strftime('%Y-%m-%d').tolist(),value='2026-06-15',help='The model will only receive actual-based inputs through D−3 for this chosen day.')
        submitted=st.form_submit_button('Run historical forecast',type='primary')

    if submitted:
        try:
            with st.spinner('Preparing eligible history, fitting the model and predicting…'):
                from src.dashboard_runtime import ui_module
                result=ui_module('src.m3_replay').run_replay(root,day,reverse[selected])
            st.session_state['m3_replay_result']=result
            st.session_state['m3_replay_reveal']=False
        except Exception as exc:
            st.session_state.pop('m3_replay_result',None)
            st.error(f'Replay could not run: {exc}. Model fitting needs requirements-ml.txt and the cached source datasets.');return
    result=st.session_state.get('m3_replay_result')
    if not result:return
    if result.get('experiment_id')!=manifest['experiment_id']:
        st.info('The saved experiment changed; run a new replay.');return
    st.divider()
    st.markdown(f"**Last completed run: {labels[result['model']]} · {result['delivery_date']}**")
    st.caption(f"Issued {result['issued_at']} · actual-based inputs through {result['training_cutoff']} · saved experiment reproduced")
    a,b,d=st.columns(3)
    a.metric('Replay model forecast ($/MWh)',f"{result['prediction']:.2f}")
    b.metric('Replay simple forecast ($/MWh)',f"{result['baseline_prediction']:.2f}")
    d.metric('Eligible training targets',f"{result['n_train']:,}",help='For an ensemble, this is the smallest member training sample. Each member uses its saved history window.')
    reveal=st.checkbox('Reveal the observed capture price',key='m3_replay_reveal')
    chart=go.Figure();chart.add_scatter(x=result['history_dates'],y=result['history_values'],name='Eligible history (last 90 observations)',line={'color':'#888888'})
    for value,label,color,symbol in [(result['prediction'],'Model forecast','#0072B2','diamond'),(result['baseline_prediction'],'Simple forecast','#CC79A7','square')]:
        chart.add_scatter(x=[result['delivery_date']],y=[value],name=label,mode='markers',marker={'size':12,'color':color,'symbol':symbol})
    if reveal:
        st.metric('Observed replay price ($/MWh)',f"{result['actual']:.2f}")
        model_error=abs(result['prediction']-result['actual']);base_error=abs(result['baseline_prediction']-result['actual'])
        st.write(f"Absolute miss on this day: model **${model_error:.2f}/MWh**; simple forecast **${base_error:.2f}/MWh**. One day does not establish which method is better overall.")
        chart.add_scatter(x=[result['delivery_date']],y=[result['actual']],name='Observed result (revealed)',mode='markers',marker={'size':13,'color':'#263238','symbol':'star'})
    chart.update_layout(xaxis_title='Pacific delivery date',yaxis_title='Solar capture price ($/MWh)',height=400,hovermode='x unified',legend={'orientation':'h','y':1.2},margin={'t':80})
    st.plotly_chart(chart,width='stretch',key='replay_history_chart')

    with st.expander('What happened when I clicked Run?'):
        st.write('1. Verified the saved experiment and source datasets.\n2. Removed actual outcomes after the cutoff before building features.\n3. Fit missing-value handling, scaling and the model on eligible history.\n4. Predicted the chosen day and checked it against the saved prediction.')
        st.dataframe(pd.DataFrame(result['members']),hide_index=True,width='stretch')
        st.caption('Archived D−3 readiness is still an assumption. This demonstration does not recover original publication vintages or change the model-selection outcome.')


def render_weather(root):
    from src.weather_artifacts import load_study,LABELS
    try:_,lock,_,manifest=load_study(root)
    except (OSError,ValueError,KeyError) as exc:st.error(f'Replay files could not be verified: {exc}');return
    st.subheader('Replay a forecast')
    st.caption('Weather + hourly models · October–November 2026 · historical replay')
    choices=['daily_xgb_weather','hourly_xgb','daily_ridge_weather','hourly_ridge','daily_xgb_control','daily_ridge_control','blend_xgb']
    reverse={LABELS[name]:name for name in choices}
    with st.form('weather_replay'):
        name=st.selectbox('Model',[LABELS[name] for name in choices])
        day=st.select_slider('Delivery date',options=pd.date_range('2026-10-01','2026-11-30').strftime('%Y-%m-%d').tolist(),value='2026-10-15')
        run=st.form_submit_button('Run forecast',type='primary')
    if run:
        try:
            with st.spinner('Fitting…'):
                from src.dashboard_runtime import ui_module
                result=ui_module('src.m3_replay').run_weather_replay(root,day,reverse[name])
            st.session_state['weather_replay_result']=result;st.session_state['weather_replay_reveal']=False
        except Exception as exc:st.error(f'Replay failed: {exc}');return
    result=st.session_state.get('weather_replay_result')
    if not result or result.get('experiment_id')!=manifest['experiment_id']:return
    st.markdown(f"**{LABELS[result['model']]} · {result['delivery_date']}**")
    a,b,d=st.columns(3)
    a.metric('Forecast ($/MWh)',f"{result['prediction']:.2f}");b.metric('Simple forecast ($/MWh)',f"{result['baseline_prediction']:.2f}")
    d.metric(f"Training {result['training_unit']}",f"{result['n_train']:,}")
    reveal=st.checkbox('Reveal observed price',key='weather_replay_reveal')
    fig=go.Figure();fig.add_scatter(x=result['history_dates'],y=result['history_values'],name='Known history',line={'color':'#888888'})
    fig.add_scatter(x=[result['delivery_date']],y=[result['prediction']],name='Forecast',mode='markers',marker={'color':'#0072B2','size':12,'symbol':'diamond'})
    if reveal and pd.notna(result['actual']):
        st.metric('Observed price ($/MWh)',f"{result['actual']:.2f}")
        fig.add_scatter(x=[result['delivery_date']],y=[result['actual']],name='Observed',mode='markers',marker={'color':'#263238','size':12,'symbol':'star'})
    elif reveal:st.caption('The observed daily target is unavailable because source coverage is incomplete.')
    fig.update_layout(height=380,yaxis_title='Capture price ($/MWh)',xaxis_title='Pacific delivery date',legend_orientation='h')
    st.plotly_chart(fig,width='stretch',key='weather_replay_chart')
    with st.expander('Run details'):
        st.write(f"Issued {result['issued_at']}. Fit labels through {result['training_cutoff']}; lag inputs through {result['feature_cutoff']}. Weather source publication checked. Weekly refit reproduced the saved prediction.")
        st.dataframe(pd.DataFrame(result['members']),hide_index=True,width='stretch')
        st.caption('This is historical replay, not a live tomorrow forecast. Actual label revision vintages remain unverified.')


def render_live(root):
    st.subheader('Tomorrow’s forecast')
    try:
        from src.live_forecast import get_live_forecast
        with st.spinner('Checking tomorrow’s inputs…'):
            result=get_live_forecast(root)
    except Exception as exc:
        st.warning(f'Live forecast unavailable: {exc}')
        return
    if result['status']!='ready':
        st.caption(f"{result['delivery_date']} · {result['message']}")
        return
    st.caption(f"{result['delivery_date']} · Pacific delivery day · experimental")
    a,b=st.columns(2)
    label='Tomorrow Weather XGBoost ($/MWh)' if result['weather_available'] else 'Tomorrow XGBoost: past values ($/MWh)'
    a.metric(label,f"{result['prediction']:.2f}")
    b.metric('Tomorrow simple forecast ($/MWh)',f"{result['baseline_prediction']:.2f}")
    if not result['weather_available']:st.caption('Weather feed unavailable · using the evaluated model with past values only. Weather is checked again after 15 minutes.')
    completed=pd.Timestamp(result['completed_at_utc']).tz_convert('America/Los_Angeles')
    st.caption(f"Saved {completed:%b %d, %H:%M %Z} · actual history through {result['actuals_through']}")
    with st.expander('Live forecast details'):
        st.write('Checks automatically on page load. Saves one forecast per delivery date after 08:00 Pacific; failures retry after 15 minutes on the next page load. The app must be opened or running to generate a forecast.')
        st.write('Uses fixed XGBoost settings, refitted daily on eligible history. When eligible weather is missing, explicitly uses the previously evaluated past-values XGBoost model instead; its test error did not beat the simple forecast. Weather uses the original 12 UTC run with publication checked against 08:00 Pacific. This forecast is issued when generated, not backdated to 08:00. Actual-price/generation vintages remain unverified; D−3 history is an assumption. Historical evaluation used weekly refits, so its error is context rather than a validated live accuracy guarantee.')
        st.caption('Illustrative system-solar/SP15 capture price; not plant revenue. Inputs and forecast are saved under data/processed/live_forecasts/.')
        st.download_button('Download tomorrow forecast',json.dumps(result,indent=2),file_name=f"forecast_{result['delivery_date']}.json",mime='application/json')


def render(root):
    from src.dashboard_runtime import ui_module
    guided = ui_module('src.training_lab_dashboard')
    guided.render(root)
    if (st.session_state.get('forecast_path') == guided.PREDICT
            and st.session_state.get('forecast_horizon') in (guided.NEXT_YEAR, guided.PROJECT_YEARS)):
        return
    if st.session_state.get('guided_technology') == 'Wind':
        return
    with st.expander('Saved experiment replay'):
        if st.checkbox('Load saved replays',key='load_saved_replays'):
            render_weather(root)
            with st.expander('Earlier replay — April–September'):render_previous(root)
