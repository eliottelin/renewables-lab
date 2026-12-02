"""Static, portable review of the locked M3 experiment."""
import base64
import html
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd
from src.m3_artifacts import load_m3
from src.caiso_pipeline import sha256


def build_report(root):
    root=Path(root); tables,lock,c,manifest=load_m3(root)
    reports=root/'reports'; figures=reports/'figures/m3';figures.mkdir(parents=True,exist_ok=True)
    test=tables['predictions'].query("partition == 'test'")
    base,ml=lock['selected_baseline'],lock['selected_ml']
    audit=pd.read_csv(root/'data/processed/m3_2025_2026/all_features_and_outcomes.csv')
    context=[]
    for year in ['2025','2026']:
        group=audit.loc[audit.delivery_date.str.startswith(year)]
        context.append({'sample':year if year=='2025' else '2026 Q1',
                        'scored_days':int(group.actual.notna().sum()),
                        'mean_capture_usd_per_mwh':group.actual.mean(),
                        'mean_solar_export_mwh_per_day':group.actual_export_mwh.mean(),
                        'negative_capture_days':int(group.actual.lt(0).sum()),
                        'high_output_days':int(group.actual_export_mwh.ge(c['high_output_threshold_mwh']).sum())})
    context=pd.DataFrame(context)
    context.to_csv(reports/'m3_data_context.csv',index=False)
    charts=[]
    def save(name,title,description):
        plt.title(title);plt.tight_layout();path=figures/f'{name}.png';plt.savefig(path,dpi=150);plt.close()
        charts.append((path,title,description))
    wide=test.pivot(index='delivery_date',columns='model',values='prediction');wide.index=pd.to_datetime(wide.index)
    actual=test.groupby('delivery_date').actual.first();actual.index=pd.to_datetime(actual.index)
    plt.figure(figsize=(11,4));plt.plot(actual.index,actual,label='Actual',color='black',linewidth=1.4)
    for name in [base,ml]:plt.plot(wide.index,wide[name],label=name,alpha=.8)
    plt.ylabel('Daily capture price ($/MWh)');plt.legend();save('predictions','Held-out January–March 2026 forecasts','Closer to the black line is better. Negative capture prices are retained. These are historical next-day forecasts, not live forecasts.')
    scores=tables['scores']; test_scores=scores.query("partition == 'test'").sort_values('mae')
    plt.figure(figsize=(9,4));plt.barh(test_scores.model,test_scores.mae);plt.xlabel('MAE ($/MWh; lower is better)');save('model_comparison','All models on the same held-out dates','The highlighted comparison was chosen using 2025 validation, before new test acquisition; the best-looking test row is not a new selection rule.')
    months=tables['monthly_scores'];pivot=months.pivot(index=['partition','month'],columns='model',values='mae').sort_index(level='month')
    ax=pivot[[base,ml]].plot.bar(figsize=(11,4))
    ax.set_xticklabels([month+(' test' if partition=='test' else '') for partition,month in pivot.index],rotation=50,ha='right')
    ax.set_xlabel('Pacific delivery month');ax.axvline(8.5,color='black',linestyle='--',alpha=.4)
    plt.ylabel('MAE ($/MWh)');save('monthly_errors','Chronological monthly errors','Nine 2025 validation folds followed by three 2026 test months. Variation across months limits claims of repeatability.')
    regimes=tables['error_slices'].query("partition == 'test'");regimes=regimes[regimes.model.isin([base,ml])]
    regimes.pivot(index='regime',columns='model',values='mae').plot.barh(figsize=(10,5));plt.xlabel('MAE ($/MWh)');save('regime_errors','Test errors by observed regime','Regimes are retrospective diagnostics, not forecast inputs. Consult error_slices.csv for counts; slices overlap and have unequal sizes.')
    importance=tables['forest_importance'].sort_values('mae_increase_mean')
    plt.figure(figsize=(9,4));plt.barh(importance.feature,importance.mae_increase_mean,xerr=importance.mae_increase_std);plt.xlabel('Increase in validation MAE after shuffle ($/MWh)');save('forest_importance','Random-forest validation permutation importance','September 2025 snapshot only. Bars measure model reliance, not causal effects. Correlated calendar encodings and shuffled combinations constrain interpretation.')
    coef=tables['ridge_coefficients'].sort_values('standardized_coefficient')
    plt.figure(figsize=(9,4));plt.barh(coef.feature,coef.standardized_coefficient);plt.xlabel('Coefficient per training-standard-deviation ($/MWh)');save('ridge_coefficients','Ridge validation snapshot coefficients','Ridge shrinks coefficients to discourage an overly flexible fit. Sine/cosine pairs encode seasonality; a coefficient is not a causal price effect.')
    day='2026-01-15'; scenario=test.loc[test.delivery_date.eq(day)].set_index('model')
    actual_value=float(scenario.loc[ml,'actual']);bp=float(scenario.loc[base,'prediction']);mp=float(scenario.loc[ml,'prediction'])
    verdict='met the predeclared improvement criteria' if c['material_repeatable_improvement_established'] else 'did not establish material, repeatable improvement'
    memo=f'''# M3 — Does ML improve tomorrow's solar capture-price forecast?

The locked {ml} model **{verdict}** against the validation-selected {base} baseline. On {c['test_scored_days']} scored delivery days in January–March 2026, baseline MAE was **${c['baseline_test_mae']:.2f}/MWh** and ML MAE **${c['ml_test_mae']:.2f}/MWh**: {c['mae_improvement_pct']:.1f}% error reduction (a negative number means worse). ML won {c['validation_month_wins']} of nine validation months. The paired seven-day block-bootstrap 95% interval for average error reduction was **[{c['ci95_low']:.2f}, {c['ci95_high']:.2f}] $/MWh**. It is not a daily prediction interval.

The latest-eligible-value baseline had lower test MAE (${float(test_scores.set_index('model').loc['last_available','mae']):.2f}/MWh) than the forest; it was not the validation-selected comparator. We report it without switching the locked comparison after seeing test results. Forest March MAE was $11.86/MWh versus $6.08 for trailing-seven, and its quarter bias was −$5.01/MWh. Average improvement therefore hides important failures.

The target is sum(export MWh × SP15 day-ahead price)/sum(export MWh) for one Pacific delivery day. Five-minute MW is integrated using 5/60 hours; negative prices stay signed. Forecasts issue at 08:00 Pacific on D−1. Training labels end at D−3; known calendar features are the only ML inputs. We compared four historical/seasonal baselines, ridge and random forest, with daily expanding-window fits. Choices were locked using April–December 2025 validation before retrieving new 2026 test data. Earlier test outcomes enter later fits only after the same delay.

## How to read the results

Start with held-out MAE: the average absolute miss in $/MWh. RMSE penalizes occasional large misses more heavily; signed bias is prediction minus actual. Compare the fixed baseline and ML champion, then inspect monthly and regime errors with their sample counts. A good-looking line or a single successful day does not demonstrate an improvement.

## Realistic historical scenario

On January 14, 2026 at 08:00 Pacific, an analyst preparing a next-day solar market-value briefing would have seen a January 15 estimate of **${mp:.2f}/MWh** from ML versus **${bp:.2f}/MWh** from the baseline, using training labels no later than January 12. The subsequently observed benchmark was **${actual_value:.2f}/MWh**. Absolute misses were ${abs(mp-actual_value):.2f}/MWh and ${abs(bp-actual_value):.2f}/MWh respectively. This preselected example illustrates reading a forecast, not evidence of profitability. For an assumed 1,000 MWh, each $1/MWh forecast miss corresponds arithmetically to $1,000 in benchmark value; plant shape, node, contracts and settlement can differ.

## Limits

Only one training-year seasonal cycle and one held-out quarter are available. Archived target readiness and revisions are unverified: this is not a certified point-in-time backtest. Lagged price/load/output candidates were audited and excluded for that reason. Negative-price and high-output error slices are diagnostic associations, not causal findings. Calendar-only inputs cannot anticipate tomorrow's cloud cover or grid conditions. The benchmark combines system solar with a hub price, not actual plant revenue. No daily prediction intervals or live forecast are provided. XGBoost was deliberately deferred. M4 has not begun.

The test has 23 negative-capture days and 35 days with any negative hourly price. No test day exceeded the pre-test high-output threshold ({c['high_output_threshold_mwh']:,.0f} MWh/day), so that test slice has **n=0** and no estimable error. Validation has 91 such days. Mean exported solar energy is 131,551 MWh/day in the winter/early-spring test versus 156,868 in full-year 2025; mean target is $11.43 versus $15.06/MWh. This is a sample/season shift, not evidence of a causal change or year-over-year trend. See `reports/m3_data_context.csv`.

Experiment: `{manifest['experiment_id']}`. Protocol and references: [M3_PROTOCOL](../docs/M3_PROTOCOL.md).
'''
    (reports/'M3_FINDINGS.md').write_text(memo)
    content='<html><head><meta charset="utf-8"><title>M3 forecast review</title><style>body{font:16px system-ui;max-width:1100px;margin:40px auto;padding:20px;line-height:1.6}img{max-width:100%}pre{white-space:pre-wrap}table{border-collapse:collapse}td,th{padding:8px;border:1px solid #ddd}</style></head><body><h1>M3 solar forecasting experiment</h1><pre>'+html.escape(memo)+'</pre>'
    content+='<h2>Held-out scores</h2>'+test_scores.to_html(index=False,float_format=lambda x:f'{x:.3f}')
    content+='<h2>Sample context (unequal seasonal windows)</h2>'+context.to_html(index=False,float_format=lambda x:f'{x:.2f}')
    for path,title,description in charts:
        content+=f'<h2>{html.escape(title)}</h2><p>{html.escape(description)}</p><img alt="{html.escape(title)}" src="data:image/png;base64,{base64.b64encode(path.read_bytes()).decode()}">'
    content+='</body></html>';(reports/'m3_review.html').write_text(content)
    outputs=[reports/'M3_FINDINGS.md',reports/'m3_review.html',reports/'m3_data_context.csv']+[x[0] for x in charts]
    (reports/'m3_build_manifest.json').write_text(json.dumps({'experiment_id':manifest['experiment_id'],'outputs':{str(p.relative_to(root)):sha256(p.read_bytes()) for p in outputs}},indent=2)+'\n')
    print('M3 report: reports/m3_review.html; memo: reports/M3_FINDINGS.md',flush=True)
