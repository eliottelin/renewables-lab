"""Build matched wind/solar forecast and battery sensitivity reports from local caches."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd

from src.battery import Battery, simulate, summarize
from src.m2_analysis import load_built
from src.forecasting import paired_bootstrap
from src.wind_forecast import FINAL_START, FINAL_END, load_hours, walk_forward


def build(root=ROOT):
    root = Path(root)
    output = root / 'reports/wind_bess'
    output.mkdir(parents=True, exist_ok=True)
    hourly = load_hours(root)
    dates = pd.date_range(FINAL_START, FINAL_END)
    results = pd.concat([walk_forward(hourly, tech, dates) for tech in ('solar', 'wind')])
    observed = results.pivot(index='delivery_date', columns='technology', values='actual')
    common = observed.dropna().index
    results['scored'] = results.delivery_date.isin(common)
    results.to_csv(output / 'capture_predictions.csv', index=False)
    model_names = ['Simple forecast', 'XGBoost: past values', 'Ridge: past values']
    scores = []
    paired = []
    scored = results.loc[results.scored].copy()
    for tech, group in scored.groupby('technology'):
        for model in model_names:
            error = group[model] - group.actual
            scores.append({'technology': tech, 'model': model, 'days': len(group),
                           'mae_usd_mwh': error.abs().mean(), 'rmse_usd_mwh': error.pow(2).mean()**.5,
                           'bias_usd_mwh': error.mean()})
        long = group.melt(id_vars=['delivery_date', 'actual'], value_vars=model_names,
                          var_name='model', value_name='prediction')
        for model in model_names[1:]:
            paired.append({'technology': tech, 'model': model,
                           **paired_bootstrap(long, 'Simple forecast', model)})
    scores = pd.DataFrame(scores)
    scores.to_csv(output / 'capture_scores.csv', index=False)
    pd.DataFrame(paired).to_csv(output / 'capture_paired_intervals.csv', index=False)
    scored['month'] = scored.delivery_date.dt.strftime('%Y-%m')
    for model in model_names:
        scored[model] = (scored[model]-scored.actual).abs()
    scored.groupby(['technology', 'month'])[model_names].mean().to_csv(output / 'monthly_mae.csv')
    _, tables, _ = load_built(root)
    seasonal = tables['seasonal_capture'].query("hub == 'SP15'")
    seasonal[['period', 'technology', 'export_capture_price', 'time_weighted_price', 'status']].to_csv(
        output / 'seasonal_capture_2025.csv', index=False)

    scenarios = {
        'Reference': (.85, 5, 1),
        'Lower efficiency': (.70, 5, 1),
        'Higher efficiency': (.95, 5, 1),
        'No wear': (.85, 0, 1),
        'Higher wear': (.85, 15, 1),
        'Narrower spread': (.85, 5, .5),
        'Wider spread': (.85, 5, 1.5),
    }
    tables = []
    for name, (efficiency, wear, spread) in scenarios.items():
        battery = Battery(20, 80, efficiency, 1, wear)
        plan, skipped = simulate(hourly.lmp_usd_per_mwh, '2025-06-01', 7, battery, spread)
        if name == 'Reference':
            plan.to_csv(output / 'battery_hourly_example.csv', index=False)
        tables.append(summarize(plan).reset_index().assign(
            scenario=name, scored_days=7-len(skipped), round_trip_efficiency=efficiency,
            wear_usd_per_mwh=wear, price_spread_multiplier=spread))
    sensitivity = pd.concat(tables, ignore_index=True)
    sensitivity.to_csv(output / 'battery_sensitivities.csv', index=False)
    print(scores.round(2).to_string(index=False))
    print(sensitivity.pivot(index='scenario', columns='strategy', values='energy_margin_usd').round(0).to_string())


if __name__ == '__main__':
    build()
