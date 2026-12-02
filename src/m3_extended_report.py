"""Research review and validation-only interpretations of the finite M3 extension."""
import base64
import html
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from src.caiso_pipeline import sha256
from src.m3_extended_artifacts import load_extended


def interpretations(root,lock):
    """Fixed pre-test development snapshot, no final-test outcomes for interpretation."""
    from src.forecasting_extended import estimator,matrix,ARCHIVED
    folder=root/'data/processed/m3_extended_v1'
    frame=pd.read_csv(folder/'development_features.csv',index_col='delivery_date',parse_dates=True)
    snapshot=frame.loc[(frame.index>='2026-01-01')&(frame.index<'2026-04-01')&frame.actual.notna()]
    cutoff=pd.Timestamp('2025-12-29');members=lock['ensemble_members'] if lock['selected_archived']=='ensemble' else [lock['selected_archived']]
    models=[]
    with threadpool_limits(limits=1):
        for name in members:
            config=lock['configs'][name];train=frame.loc[(frame.index<=cutoff)&frame.actual.notna()]
            if config['window'] is not None:train=train.loc[train.index>=cutoff-pd.DateOffset(days=config['window']-1)]
            if config['family']=='residual_xgb':train=train.loc[train.baseline_trailing_7.notna()]
            y=train.actual.to_numpy()
            if config['family']=='residual_xgb':y=y-train.baseline_trailing_7.to_numpy()
            models.append((config,estimator(config).fit(matrix(train,'archived'),y)))
        def predict(x):
            outputs=[]
            for config,model in models:
                value=model.predict(x)
                if config['family']=='residual_xgb':value=value+x[:,ARCHIVED.index('baseline_trailing_7')]
                outputs.append(value)
            return np.mean(outputs,axis=0)
        x=matrix(snapshot,'archived');y=snapshot.actual.to_numpy();original=np.abs(predict(x)-y).mean()
        rng=np.random.default_rng(2025);rows=[]
        for index,name in enumerate(ARCHIVED):
            errors=[]
            for repeat in range(10):
                changed=x.copy();changed[:,index]=changed[rng.permutation(len(changed)),index]
                errors.append(float(np.abs(predict(changed)-y).mean()-original))
            rows.append({'feature':name,'validation_mae_increase_mean':np.mean(errors),'validation_mae_increase_std':np.std(errors),'repeats':10})
    return pd.DataFrame(rows).sort_values('validation_mae_increase_mean',ascending=False)


def build_report(root):
    root=Path(root);tables,lock,c,manifest=load_extended(root)
    reports=root/'reports';folder=reports/'figures/m3_extended';folder.mkdir(parents=True,exist_ok=True)
    base,champ,calendar=lock['selected_baseline'],lock['selected_archived'],lock['selected_calendar']
    source=pd.read_parquet(root/'data/processed/2026-04-01_2026-10-01/hourly.parquet')
    # The locked target uses reported total LMP, never a reconstruction from components.
    component_residual=source.lmp_usd_per_mwh-source[['energy_price','congestion_price','loss_price','ghg_price']].sum(axis=1,min_count=4)
    if component_residual.isna().any() or component_residual.abs().max()>.001:
        raise ValueError('Reported test LMP does not reconcile to all four price components')
    component_rows=[]
    for month,group in source.groupby(source.index.tz_convert('America/Los_Angeles').strftime('%Y-%m')):
        component_rows.append({'month':month,'hours':len(group),'ghg_mean_usd_per_mwh':group.ghg_price.mean(),
            'legacy_three_component_max_abs':group.price_component_residual.abs().max(),
            'four_component_max_abs':component_residual.reindex(group.index).abs().max()})
    component_table=pd.DataFrame(component_rows)
    component_table.to_csv(reports/'m3_extended_price_components.csv',index=False)
    test=tables['predictions'].query("partition == 'test'")
    scores=tables['scores'].query("partition == 'test'").sort_values('mae')
    named=scores.set_index('model')
    from src.forecasting import paired_bootstrap
    comparisons=[]
    for name in lock['family_representatives']+['ensemble',calendar]:
        paired=paired_bootstrap(test,base,name)
        monthly=tables['monthly_scores'].query("partition == 'test'").pivot(index='month',columns='model',values='mae')
        comparisons.append({'model':name,'preselected_overall':name==champ,
            'test_mae':float(named.loc[name,'mae']),
            'mae_reduction_pct':100*(float(named.loc[base,'mae'])-float(named.loc[name,'mae']))/float(named.loc[base,'mae']),
            'test_month_wins':int((monthly[name]<monthly[base]).sum()),**paired,
            'status':'primary locked comparison' if name==champ else 'exploratory; unadjusted interval; multiple comparisons'})
    comparisons=pd.DataFrame(comparisons)
    comparisons.to_csv(reports/'m3_extended_family_comparisons.csv',index=False)
    xgb=next(name for name in lock['family_representatives'] if lock['configs'][name]['family']=='xgb')
    xgb_result=comparisons.set_index('model').loc[xgb]
    legend_names={base:'Simple forecast',champ:'Ridge (preselected)',xgb:'XGBoost (exploratory)',calendar:'Calendar-only control'}
    plots=[]
    def save(name,title,note):
        plt.title(title);plt.tight_layout();path=folder/f'{name}.png';plt.savefig(path,dpi=150);plt.close();plots.append((path,title,note))
    actual=test.groupby('delivery_date').actual.first();actual.index=pd.to_datetime(actual.index)
    plt.figure(figsize=(12,4));plt.plot(actual.index,actual,color='black',label='Actual',linewidth=1.3)
    for name in [base,champ,xgb]:
        group=test.loc[test.model.eq(name)];plt.plot(pd.to_datetime(group.delivery_date),group.prediction,label=legend_names.get(name,name),alpha=.75)
    plt.legend();plt.ylabel('Daily export capture ($/MWh)');save('predictions','Fresh April–September 2026 test','Historical forecasts issued 08:00 Pacific D−1. Settings locked before test acquisition; daily fits use archived labels/features through D−3 only.')
    plt.figure(figsize=(10,6));plt.barh(scores.model,scores.mae,color=['#ec8b35' if name==champ else '#286c91' for name in scores.model]);plt.xlabel('MAE ($/MWh; lower is better)');save('models','All locked model representatives and baselines','The selected archived-history champion is orange. Other test rankings are descriptive, not permission to choose a replacement winner after seeing the test.')
    months=tables['monthly_scores'];selected=months.loc[months.model.isin([base,champ,calendar,xgb])]
    pivot=selected.pivot(index='month',columns='model',values='mae').sort_index().rename(columns=legend_names)
    ax=pivot.plot(figsize=(12,4),marker='o');ax.axvline(14.5,color='black',ls='--',alpha=.4);plt.ylabel('MAE ($/MWh)');plt.xticks(range(len(pivot)),pivot.index,rotation=55,ha='right');save('monthly','Monthly errors: development then fresh test','January 2025–March 2026 development, April–September 2026 test. Consistency matters alongside average error.')
    control=tables['history_feature_comparison'];fig,ax=plt.subplots(figsize=(9,4))
    for track,group in control.groupby('feature_track'):
        vals=group.set_index('history_window').reindex(['365','730','all'])
        ax.plot(['365 days','730 days','All available'],vals.mae,marker='o',label=track)
    ax.set_ylabel('Development MAE ($/MWh)');ax.legend();save('history_features','Controlled history and feature comparison','Same ridge alpha=100, same development forecast dates. These are rolling calendar-history windows, not numbers of independent samples; all-available history grows over time. Does more history actually help?')
    regimes=tables['error_slices'].query("partition == 'test'");regimes=regimes.loc[regimes.model.isin([base,champ])]
    regimes.pivot(index='regime',columns='model',values='mae').plot.barh(figsize=(10,5));plt.xlabel('MAE ($/MWh)');save('regimes','Errors across observed test regimes','Diagnostic outcomes never enter forecasts as future features. Slices overlap; consult counts in regime_coverage.csv and error_slices.csv.')
    importance=interpretations(root,lock);importance.to_csv(reports/'m3_extended_feature_importance.csv',index=False)
    top=importance.head(12).sort_values('validation_mae_increase_mean')
    plt.figure(figsize=(10,5));plt.barh(top.feature,top.validation_mae_increase_mean,xerr=top.validation_mae_increase_std);plt.xlabel('Validation MAE increase after shuffle ($/MWh)');save('importance','Selected model reliance: development snapshot only','Fit through December 29, 2025; evaluate January–March 2026, 10 shuffles. Importance is not causal. Correlated lags/baseline-derived features can share/substitute information; shuffled combinations may be unnatural.')
    day='2026-06-15';example=test.loc[test.delivery_date.eq(day)].set_index('model')
    cp=float(example.loc[champ,'prediction']);bp=float(example.loc[base,'prediction']);actual_value=float(example.loc[champ,'actual'])
    verdict='met the predeclared conditional evidence criteria' if c['criteria_met'] else 'did not meet the predeclared evidence criteria'
    controls=control.set_index('model')
    memo=f'''# M3 extended — more history, more methods, a fresh test

The validation-selected **{champ}** {verdict}. Across {c['test_scored_days']} observed April–September 2026 delivery days, its MAE was **${c['champion_test_mae']:.2f}/MWh**, versus **${c['baseline_test_mae']:.2f}/MWh** for the validation-selected **{base}** baseline: **{c['mae_reduction_pct']:.2f}% error reduction**. Paired seven-day block-bootstrap 95% interval for mean error reduction: **[{c['ci95_low']:.2f}, {c['ci95_high']:.2f}] $/MWh**. The model won {c['validation_month_wins']}/15 development months and {c['test_month_wins']}/6 test months. This is conditional archived-data forecasting evidence, not operational certification.

**XGBoost is promising but unconfirmed:** its locked family representative had the lowest test MAE, **${xgb_result['test_mae']:.2f}/MWh**, or **{xgb_result['mae_reduction_pct']:.1f}%** below the selected baseline. Its exploratory, unadjusted 95% error-reduction interval **[{xgb_result['ci95_low']:.2f}, {xgb_result['ci95_high']:.2f}] $/MWh** still spans zero. It was not the overall validation winner, and examining multiple test-family rankings creates selection risk. We report every family's comparison in `reports/m3_extended_family_comparisons.csv`; no test-selected replacement champion or reliable superiority claim follows. Ridge's RMSE fell from ${named.loc[base,'rmse']:.2f} to ${named.loc[champ,'rmse']:.2f}/MWh despite its MAE tie, so the error metric matters; we do not change the primary metric after testing.

## What changed and why

Original M3 supplied ML only calendar fields. This finite extension compares that control with past capture prices, rolling statistics, delayed flat prices/output and historical baseline estimates under the **same D−3 archived-readiness assumption used by the baselines**. It tests 31 fixed candidates: six baselines, ridge, elastic net, random forest, histogram boosting, XGBoost, support-vector regression and residual XGBoost; one fixed ensemble combines three validation-selected distinct families. Solar capture remains a daily export-weighted SP15 benchmark, with negative prices retained.

New public history runs October 2023–December 2024, joined to existing January 2025–March 2026. The 913-day development grid has 906 usable targets, including 454 scored validation dates. Seven source-incomplete days are not imputed. January 2023 prices were outside accessible retention; late-2023 prices were verified. Choices were locked before first fresh April–September test acquisition. Original M3 remains preserved; its January–March 2026 test is now explicitly development data here.

## Did more training data help?

With identical ridge alpha=100 and the same development dates, calendar-only MAE was ${controls.loc['calendar_ridge_w365','mae']:.2f} using 365 days, ${controls.loc['calendar_ridge_w730','mae']:.2f} using 730 days, and ${controls.loc['calendar_ridge_wall','mae']:.2f} using all available history. With conditional archived features, the corresponding MAEs were ${controls.loc['ridge_a100_w365','mae']:.2f}, ${controls.loc['ridge_a100_w730','mae']:.2f}, and ${controls.loc['ridge_a100_wall','mae']:.2f}/MWh. More observations are not automatically better under changing market conditions. These comparisons support only the shown model, windows and dates; overlapping daily targets are not independent experiments.

## How to read accuracy

MAE is the average absolute miss in $/MWh; RMSE emphasizes large misses; bias is prediction minus actual. A capture forecast does not have a single universal “accuracy percentage,” especially around zero/negative prices. Percentage **error reduction** compares MAE with a specified baseline. The negative-sign table separately measures whether capture is below zero and reports precision, recall and actual negative-day counts; class imbalance can make overall sign accuracy misleading. The bootstrap interval concerns average comparative error, not tomorrow's price range.

Start with the locked champion versus the locked baseline, then inspect monthly errors, large misses and regime counts. The calendar-only selected control scored ${named.loc[calendar,'mae']:.2f}/MWh MAE on the fresh test. Other family test rankings are descriptive; changing the selected winner now would require another untouched test period. A result here does not establish an advantage in other markets, years or issuance times.

## Realistic scenario: June 15, 2026

On June 14 at 08:00 Pacific, an analyst preparing a next-day solar market-value briefing would have obtained **${cp:.2f}/MWh** from the selected model versus **${bp:.2f}/MWh** from the baseline, with actual-based information through June 12. Subsequently observed capture was **${actual_value:.2f}/MWh**; absolute misses were ${abs(cp-actual_value):.2f} and ${abs(bp-actual_value):.2f}/MWh. This fixed example illustrates interpretation rather than selecting a showcase day. For an assumed 1,000 MWh, a $1/MWh miss corresponds arithmetically to $1,000 of benchmark value; it is not a real plant settlement forecast.

## What established methods suggest next

Electricity-price research benchmarks include penalized autoregression (LEAR) and neural networks. Boosted trees, kernels and combinations are other testable methods; our daily capture adaptation is not an exact hourly LEAR reproduction. Weather-driven hourly price and generation forecasts can be combined into a capture estimate, but a ratio of predicted components is not generally the expected true capture ratio; dependence and uncertainty matter. Historical official solar forecast probes lacked original issuance/revision timestamps, so those next-day features were excluded. Realized weather/reanalysis was not substituted for a forecast.

See [protocol and research sources](../docs/M3_EXTENDED_PROTOCOL.md) for the literature and exact finite search. Large neural-network searches and probabilistic forecasts remain options, not fitted successes. The validation-only feature interpretation describes model reliance and is not causal.

## Limits and conclusion

Archived source publication/revision vintages remain missing. Calendar-only inputs are known beforehand, while archived-history skill is conditional on D−3 readiness. Historical fuel labels retain a provisional interval-start interpretation; incomplete coverage, aggregate generation/hub-price mismatch and changing solar/storage penetration limit inference. This is a historical educational benchmark, not a live trading or project-revenue model. We do not continue testing until a model wins. M4 remains pending.

Post-acquisition source checks found a price-formation change within the test. CAISO's [May 2026 EDAM performance report, pp. 30–33](https://www.caiso.com/documents/monthly-extended-day-ahead-market-edam-performance-report-for-may-2026.pdf) explains the separate positive California GHG component from May 1. The legacy three-component residual therefore rises to $35.65/MWh; including the already-preserved GHG field reconciles every fresh-test hour within $0.001/MWh. The target always uses reported total LMP, so no target correction or test-driven model change was made. This is relevant regime context, not a causal explanation of model errors. See `reports/m3_extended_price_components.csv`.

Experiment `{manifest['experiment_id']}`; selection lock `{lock['lock_sha256'][:16]}`. The portable HTML review embeds six figures; machine-readable tables and hashes are under `data/processed/m3_extended_v1/`.
'''
    (reports/'M3_EXTENDED_FINDINGS.md').write_text(memo)
    content='<html><head><meta charset="utf-8"><title>M3 expanded forecasting</title><style>body{font:16px system-ui;line-height:1.6;max-width:1150px;margin:40px auto;padding:20px}pre{white-space:pre-wrap}img{max-width:100%}table{border-collapse:collapse}td,th{padding:7px;border:1px solid #ddd}</style></head><body><h1>Expanded M3 forecast review</h1><pre>'+html.escape(memo)+'</pre>'
    content+='<h2>Fresh test scores</h2>'+scores.to_html(index=False,float_format=lambda x:f'{x:.3f}')
    content+='<h2>Primary and exploratory family comparisons</h2>'+comparisons.to_html(index=False,float_format=lambda x:f'{x:.3f}')
    content+='<h2>Negative-capture sign diagnostics</h2>'+tables['negative_sign_scores'].to_html(index=False,float_format=lambda x:f'{x:.3f}')
    content+='<h2>Regime coverage</h2>'+tables['regime_coverage'].to_html(index=False)
    content+='<h2>Total LMP reconciliation including GHG</h2>'+component_table.to_html(index=False,float_format=lambda x:f'{x:.5f}')
    for path,title,note in plots:content+=f'<h2>{html.escape(title)}</h2><p>{html.escape(note)}</p><img alt="{html.escape(title)}" src="data:image/png;base64,{base64.b64encode(path.read_bytes()).decode()}">'
    (reports/'m3_extended_review.html').write_text(content+'</body></html>')
    outputs=[reports/'M3_EXTENDED_FINDINGS.md',reports/'m3_extended_review.html',reports/'m3_extended_feature_importance.csv',reports/'m3_extended_price_components.csv',reports/'m3_extended_family_comparisons.csv']+[row[0] for row in plots]
    (reports/'m3_extended_build_manifest.json').write_text(json.dumps({'experiment_id':manifest['experiment_id'],'outputs':{str(p.relative_to(root)):sha256(p.read_bytes()) for p in outputs}},indent=2)+'\n')
    print('Expanded review: reports/m3_extended_review.html; reports/M3_EXTENDED_FINDINGS.md',flush=True)
