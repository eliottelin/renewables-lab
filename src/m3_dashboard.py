"""Historical forecast evaluation view; reads saved artifacts only."""
from pathlib import Path
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from src.m3_artifacts import load_m3


def render(root):
    folder=Path(root)/'data/processed/m3_2025_2026'
    st.subheader('Solar next-day forecasting experiment')
    st.caption('SP15 solar only. Historical January–March 2026 test; independent of the 2025 market sidebar. No live forecasts or model fitting occur here.')
    if not (folder/'experiment_manifest.json').exists():
        st.info('Build forecast artifacts with: python scripts/build_m3.py --offline');return
    try:tables,lock,c,manifest=load_m3(root)
    except (ValueError,OSError,KeyError) as exc:
        st.error(f'Forecast artifacts failed validation: {exc}');return
    base,ml=lock['selected_baseline'],lock['selected_ml']
    st.write(f'2025 validation selected **{ml}** and the **{base}** baseline before test retrieval. Four baselines, ridge, and random forest were compared.')
    a,b,d=st.columns(3)
    a.metric('Baseline test MAE ($/MWh)',f"{c['baseline_test_mae']:.2f}")
    b.metric('ML test MAE ($/MWh)',f"{c['ml_test_mae']:.2f}")
    d.metric('ML test MAE reduction',f"{c['mae_improvement_pct']:.1f}%")
    verdict='Met the predeclared improvement criteria.' if c['material_repeatable_improvement_established'] else 'Material, repeatable ML improvement was not established.'
    st.info(verdict+f" Paired mean-error reduction 95% interval: [{c['ci95_low']:.2f}, {c['ci95_high']:.2f}] $/MWh; {c['validation_month_wins']}/9 validation months won. This interval is not uncertainty around an individual daily prediction.")
    st.caption('MAE is average absolute forecast error; lower is better. RMSE penalizes large misses more strongly. Bias is prediction minus actual. Summary cards always cover the full test quarter.')
    st.caption('The latest-eligible-value baseline scored $9.45/MWh MAE, below the selected forest. March forest MAE was $11.86 versus $6.08 for trailing-seven; do not read the quarter average as consistent superiority.')
    test=tables['predictions'].query("partition == 'test'")
    month=st.selectbox('Forecast test period',['Full test quarter','2026-01','2026-02','2026-03'],key='m3_test_period')
    shown=test if month=='Full test quarter' else test.loc[test.delivery_date.str.startswith(month)]
    actual=shown.groupby('delivery_date').actual.first()
    chart=go.Figure();chart.add_scatter(x=actual.index,y=actual,name='Actual capture price',line={'color':'black'})
    for name in [base,ml]:
        group=shown.loc[shown.model.eq(name)];chart.add_scatter(x=group.delivery_date,y=group.prediction,name=name)
    chart.update_layout(yaxis_title='Daily export capture price ($/MWh)',xaxis_title='Pacific delivery date')
    st.plotly_chart(chart,width='stretch')
    st.dataframe(tables['scores'].query("partition == 'test'"),hide_index=True,width='stretch')
    st.caption('Table and summary cards use all test days; the period selector changes the line chart and forecast download only. Settings remain frozen; daily refits can use earlier test labels after the D−3 delay.')
    st.download_button('Download shown forecasts',shown.to_csv(index=False),file_name='m3_forecasts.csv',mime='text/csv')
    example=test.loc[test.delivery_date.eq('2026-01-15')].set_index('model')
    st.markdown(f"**Example briefing:** Issued January 14, 2026 at 08:00 Pacific for January 15, with labels through January 12: ML **${example.loc[ml,'prediction']:.2f}/MWh**, baseline **${example.loc[base,'prediction']:.2f}/MWh**, subsequently observed **${example.loc[ml,'actual']:.2f}/MWh**. This is an aggregate hub benchmark, not a plant revenue forecast.")
    with st.expander('Monthly errors, regimes and feature interpretation'):
        st.dataframe(tables['monthly_scores'],hide_index=True,width='stretch')
        st.dataframe(tables['error_slices'],hide_index=True,width='stretch')
        st.caption('Regimes overlap and use actual outcomes only to diagnose errors. Check n before comparing slices; high output uses a pre-test threshold.')
        st.caption(f"No test days reached the pre-test high-output threshold ({c['high_output_threshold_mwh']:,.0f} MWh/day): n=0, so that slice has no test MAE. The winter/early-spring test does not cover summer conditions.")
        st.dataframe(tables['ridge_coefficients'],hide_index=True,width='stretch')
        st.dataframe(tables['forest_importance'],hide_index=True,width='stretch')
        st.caption('Validation-only September snapshot: standardized ridge coefficients and forest permutation MAE changes measure model behavior, not causation. Correlated calendar features complicate interpretation.')
    with st.expander('Forecast timing, availability audit and limits'):
        st.dataframe(tables['feature_audit'],hide_index=True,width='stretch')
        st.write('Forecast issuance: 08:00 Pacific on D−1. Eligible training labels: D−3 or earlier. Only known calendar fields enter ML. Archived label publication/revision vintages are unavailable; the delay is an assumption, so this is not a certified point-in-time experiment. One training-year cycle and one held-out quarter limit generalization. Negative prices remain signed. Missing actual targets are never zero-filled. No daily prediction interval is supplied.')
        st.caption(f"Experiment {manifest['experiment_id']}; see docs/M3_PROTOCOL.md, docs/M3_DELIVERABLES.md and reports/m3_review.html.")
