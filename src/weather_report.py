"""Concise report for the three requested M3 improvements."""
import base64,html,json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from src.caiso_pipeline import sha256
from src.weather_artifacts import load_study,LABELS


def build_report(root):
    root=Path(root);tables,lock,c,m=load_study(root);reports=root/'reports';figures=reports/'figures/m3_weather';figures.mkdir(parents=True,exist_ok=True)
    base,champ=lock['selected_baseline'],lock['selected_model'];test=tables['predictions'].query("partition == 'test'");scores=tables['scores'].query("partition == 'test'").sort_values('mae');named=scores.set_index('model')
    plots=[]
    def save(name,title,note):
        plt.title(title);plt.tight_layout();path=figures/f'{name}.png';plt.savefig(path,dpi=150);plt.close();plots.append((path,title,note))
    actual=test.groupby('delivery_date').actual.first();actual.index=pd.to_datetime(actual.index)
    plt.figure(figsize=(12,4));plt.plot(actual.index,actual,color='black',label='Observed',lw=2)
    for name in [base,'daily_xgb_weather','hourly_xgb']:
        group=test.loc[test.model.eq(name)];plt.plot(pd.to_datetime(group.delivery_date),group.prediction,label='Simple forecast' if name==base else LABELS[name],alpha=.8)
    plt.legend();plt.ylabel('Capture price ($/MWh)');save('forecasts','Fresh October–November 2026 test','XGBoost daily and hourly routes remain visible. No actual generation is used to weight predicted prices. Missing actual targets remain gaps.')
    plt.figure(figsize=(10,6));plt.barh([LABELS.get(x,x) for x in scores.model],scores.mae);plt.xlabel('MAE ($/MWh; lower is better)');save('errors','All predefined candidates and baselines','Primary conclusion uses the model/baseline chosen on development data. Other test rankings are descriptive, not new selection.')
    day='2026-10-15';component=tables['components'].loc[lambda f:f.delivery_date.eq(day)&f.model.eq('hourly_xgb')]
    time=pd.to_datetime(component.interval_start_utc,utc=True).dt.tz_convert('America/Los_Angeles').dt.tz_localize(None)
    fig,axes=plt.subplots(2,1,figsize=(11,6),sharex=True)
    for ax,actual_col,pred_col,unit in [(axes[0],'actual_price','predicted_price','Price ($/MWh)'),(axes[1],'actual_solar_mwh','predicted_solar_mwh','Solar energy (MWh/hour)')]:
        ax.plot(time,component[actual_col],label='Observed',color='black');ax.plot(time,component[pred_col],label='Forecast',color='#0072B2');ax.set_ylabel(unit);ax.legend()
    axes[1].set_xlabel('Pacific delivery hour');save('hourly_example','Hourly component example: October 15, 2026','A fixed illustration chosen before new-test acquisition. Predicted solar, not observed solar, weights the forecast prices.')
    table=scores[['model','n','mae','rmse','bias']].copy();table['model']=table.model.map(LABELS)
    month=tables['monthly_scores'].query("partition == 'test'")
    main=month.loc[month.model.isin([base,champ])].copy();main['model']=main.model.map(LABELS)
    daily_gain=100*(named.loc['daily_xgb_control','mae']-named.loc['daily_xgb_weather','mae'])/named.loc['daily_xgb_control','mae']
    hourly_gain=100*(named.loc['daily_xgb_weather','mae']-named.loc['hourly_xgb','mae'])/named.loc['daily_xgb_weather','mae']
    hourly_comparison=f'{abs(hourly_gain):.1f}% '+('lower' if hourly_gain>=0 else 'higher')
    example=test.loc[test.delivery_date.eq(day)].set_index('model')
    result='met the predefined provisional evidence criteria' if c['criteria_met'] else 'did not establish a dependable advantage'
    memo=f'''# M3: weather inputs, hourly forecasts, fresh test

**{LABELS[champ]} {result}.** On {c['scored_days']} observed October–November 2026 days, its average absolute error was **${c['model_mae']:.2f}/MWh**, versus **${c['baseline_mae']:.2f}/MWh** for the development-selected simple forecast ({LABELS[base]}): **{c['mae_reduction_pct']:.1f}% error reduction**. Paired seven-day block-bootstrap 95% interval for average error reduction: **[{c['ci95_low']:.2f}, {c['ci95_high']:.2f}] $/MWh**. It won {c['test_month_wins']}/2 fresh months. Two months are limited confirmation even if criteria pass.

## The three improvements

1. **Better inputs:** Original NOAA HRRR forecasts for sunlight and temperature at three fixed California proxy locations. Required source objects were published no later than 08:00 Pacific D−1, verified against source Last-Modified timestamps. Missing/late weather is excluded and imputed from training data only. Mean complete-weather share on test hours: {100*c['weather_mean_share']:.1f}%. This is weather-proxy coverage, not verified actual-generation publication vintages. Official load/solar forecast files without original timestamps remain excluded.
2. **Hourly route:** Separate regressors predict hourly SP15 total prices and exported solar MWh. Forecast capture uses predicted energy weights; actual next-day generation never enters the calculation. Negative predicted prices are retained. Predicted exported solar is nonnegative; a nonpositive predicted daily energy denominator invokes the named baseline with an explicit fallback flag.
3. **Fresh evaluation:** Choices were frozen before new October–November target/weather acquisition. Earlier inspected periods are development data. Seven fixed learners, six baselines, weekly refits, common observed scoring dates; no search until a model wins.

## Did these changes help?

Daily XGBoost without new weather: **${named.loc['daily_xgb_control','mae']:.2f}/MWh MAE**. With weather: **${named.loc['daily_xgb_weather','mae']:.2f}**, a {daily_gain:.1f}% change in average error (negative means worse). Hourly price/solar XGBoost: **${named.loc['hourly_xgb','mae']:.2f}**, {hourly_comparison} than the daily weather route. The hourly route also changes target granularity and feature representation; this is a route comparison, not a pure causal effect of aggregation. All routes share the same period and eligible input rules. These descriptive comparisons do not replace the primary preselected comparison.

A forecast is not “correct” or “wrong” by one universal percentage. MAE measures the average miss; RMSE weights large misses more; bias is prediction minus observed. Lower is better for MAE/RMSE. The bootstrap interval concerns comparative average error, not tomorrow's possible price range.

## Fixed example: October 15

Issued October 14 at 08:00 Pacific: daily weather XGBoost **${example.loc['daily_xgb_weather','prediction']:.2f}/MWh**, hourly XGBoost **${example.loc['hourly_xgb','prediction']:.2f}**, simple forecast **${example.loc[base,'prediction']:.2f}**; later observed **${example.loc[base,'actual']:.2f}**. The hourly figure shows the two forecast components. A single good/bad day does not establish overall superiority.

## Limits and provenance

Raw five-minute generation remains signed; headline exported energy is integrated from positive aggregate output using MW × 5/60 hours. Targets retain negative LMPs. Source/fall-back gaps are not filled as actuals. The price target is reported total LMP, including the separate GHG component in the post-May market. This system-generation/hub-price combination is a benchmark, not a specific plant's revenue.

Actual-based history uses the original D−3 readiness/revision assumption. NOAA weather publication times are checked, but this does not recover original actual-price/fuel vintages. Proxy weather is not capacity-weighted solar weather or a true load forecast. The component ratio is an engineering estimate, not generally the conditional expectation of a random ratio. Weekly refits and a two-month test limit inference. Model selection used development MAE only; test-family rankings are descriptive.

Protocol and source references: [M3_WEATHER_PROTOCOL](../docs/M3_WEATHER_PROTOCOL.md). Source [NOAA HRRR archive](https://rapidrefresh.noaa.gov/hrrr/); no NOAA endorsement implied. Locked {lock['locked_at_utc']}; experiment `{m['experiment_id']}`. All previous M3 studies remain unchanged. M4 remains pending.
'''
    (reports/'M3_WEATHER_FINDINGS.md').write_text(memo)
    content='<html><head><meta charset="utf-8"><title>Updated M3 test</title><style>body{font:16px system-ui;max-width:1100px;margin:40px auto;padding:20px;line-height:1.6}pre{white-space:pre-wrap}img{max-width:100%}td,th{padding:7px;border:1px solid #ddd}table{border-collapse:collapse}</style></head><body><h1>Updated M3 forecast study</h1><pre>'+html.escape(memo)+'</pre>'+table.to_html(index=False,float_format=lambda x:f'{x:.3f}')+main.to_html(index=False,float_format=lambda x:f'{x:.3f}')
    for path,title,note in plots:content+=f'<h2>{html.escape(title)}</h2><p>{html.escape(note)}</p><img alt="{html.escape(title)}" src="data:image/png;base64,{base64.b64encode(path.read_bytes()).decode()}">'
    (reports/'m3_weather_review.html').write_text(content+'</body></html>')
    outputs=[reports/'M3_WEATHER_FINDINGS.md',reports/'m3_weather_review.html']+[row[0] for row in plots]
    (reports/'m3_weather_build_manifest.json').write_text(json.dumps({'experiment_id':m['experiment_id'],'outputs':{str(p.relative_to(root)):sha256(p.read_bytes()) for p in outputs}},indent=2)+'\n')
    print('Updated study report: reports/m3_weather_review.html',flush=True)
