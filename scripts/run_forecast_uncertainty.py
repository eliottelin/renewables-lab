"""Reproduce the F4 price-range and solar-only storage experiments."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.battery import Battery
from src.forecast_uncertainty import capture_ranges, summarize_ranges
from src.solar_storage_scenarios import HINDSIGHT, INDEPENDENT, PAIRED, PLANT_MW, POINT, replay_solar_storage
from src.weather_artifacts import RUN, load_study


def plot_results(path: Path, intervals: pd.DataFrame, storage: pd.DataFrame, model: str) -> None:
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(10, 7), layout='constrained')
    selected = intervals.loc[intervals.model.eq(model) & intervals.method.eq('Rolling 90')].copy()
    selected['delivery_date'] = pd.to_datetime(selected.delivery_date)
    for level, color in ((.9, '#cde7e7'), (.8, '#87cbc7')):
        frame = selected.loc[selected.nominal.eq(level)].set_index('delivery_date').asfreq('D')
        top.fill_between(frame.index, frame.lower, frame.upper, color=color, label=f'{level:.0%} range')
    top.plot(frame.index, frame.actual, color='#172b4d', linewidth=1.5, label='Observed capture price')
    top.axhline(0, color='#82929b', linewidth=.8, linestyle=':')
    top.set(title='Next-day solar capture price · October–November 2026', ylabel='SP15 capture price ($/MWh)')
    top.legend(loc='upper right', ncols=2, frameon=False)

    primary = storage.loc[storage.plant_mw.eq(PLANT_MW)]
    daily = primary.pivot(index='delivery_date', columns='strategy', values='energy_margin_usd').cumsum()
    scenario_lines = ((PAIRED, 'Both scenario policies', '#ba4c2a', '-'),) if daily[PAIRED].equals(daily[INDEPENDENT]) else (
        (INDEPENDENT, INDEPENDENT, '#167b83', '--'), (PAIRED, PAIRED, '#ba4c2a', '-'),
    )
    for method, label, color, style in ((POINT, POINT, '#657185', '-'), *scenario_lines,
                                        (HINDSIGHT, HINDSIGHT, '#223a52', ':')):
        bottom.plot(pd.to_datetime(daily.index), daily[method], color=color, linestyle=style, linewidth=1.7, label=label)
    bottom.set(title='Cumulative storage value · 100 MW solar plant', ylabel='After wear ($)')
    bottom.legend(loc='upper left', ncols=2, frameon=False)
    for axis in (top, bottom):
        axis.xaxis.set_major_formatter(mdates.DateFormatter('%b %d'))
        axis.spines[['top', 'right']].set_visible(False)
        axis.grid(axis='y', alpha=.18)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT/'data/processed/f4_uncertainty')
    args = parser.parse_args()
    tables, lock, _, manifest = load_study(ROOT)
    model, baseline = lock['selected_model'], lock['selected_baseline']
    intervals = capture_ranges(tables['predictions'], (model, baseline))
    coverage = summarize_ranges(intervals)
    by_month = summarize_ranges(intervals.assign(month=intervals.delivery_date.str[:7]), ('month', 'model', 'method', 'nominal'))

    development = pd.read_parquet(ROOT/'data/processed'/RUN/'validation_components.parquet')
    test = tables['components']
    battery = Battery(20, 80, .85, 1, 5)
    runs = {
        plant_mw: replay_solar_storage(development.loc[development.model.eq('hourly_xgb')],
                                      test.loc[test.model.eq('hourly_xgb')], battery, plant_mw=plant_mw)
        for plant_mw in (PLANT_MW, 25.)
    }
    hourly = pd.concat([frame for frame, _ in runs.values()], ignore_index=True)
    daily = hourly.groupby(['plant_mw', 'delivery_date', 'strategy'], sort=True).agg(
        energy_margin_usd=('energy_margin_usd', 'sum'), site_value_usd=('site_value_usd', 'sum'),
        charge_mwh=('charge_mwh', 'sum'), discharge_mwh=('discharge_mwh', 'sum'),
        charge_start=('charge_start', 'first'), discharge_start=('discharge_start', 'first'),
        last_residual_date=('last_residual_date', 'first'), calibration_cutoff=('calibration_cutoff', 'first'),
        peak_stored_mwh=('stored_mwh', 'max'),
    ).reset_index()
    storage = daily.groupby(['plant_mw', 'strategy'], sort=True).agg(
        days=('energy_margin_usd', 'size'), total_battery_margin_usd=('energy_margin_usd', 'sum'),
        mean_daily_battery_margin_usd=('energy_margin_usd', 'mean'), total_site_value_usd=('site_value_usd', 'sum'),
        negative_margin_days=('energy_margin_usd', lambda values: int(values.lt(0).sum())),
        days_battery_full=('peak_stored_mwh', lambda values: int(values.ge(battery.energy_mwh - 1e-7).sum())),
    ).reset_index()
    comparisons = []
    for plant_mw, case in daily.groupby('plant_mw'):
        choices = case.loc[case.strategy.isin((PAIRED, INDEPENDENT))].pivot(
            index='delivery_date', columns='strategy', values=['charge_start', 'discharge_start']).fillna(-1)
        different = choices[('charge_start', PAIRED)].ne(choices[('charge_start', INDEPENDENT)]) | choices[('discharge_start', PAIRED)].ne(choices[('discharge_start', INDEPENDENT)])
        values = case.pivot(index='delivery_date', columns='strategy', values='energy_margin_usd')
        comparisons.append({'plant_mw': plant_mw, 'days_pairing_changed_windows': int(different.sum()),
                            'paired_minus_independent_usd': float((values[PAIRED] - values[INDEPENDENT]).sum()),
                            'paired_minus_point_usd': float((values[PAIRED] - values[POINT]).sum())})
    report = {
        'evaluation': 'retrospective; reused weather experiment evaluation dates',
        'weather_experiment_id': manifest['experiment_id'], 'daily_model': model, 'baseline': baseline,
        'interval_scores': coverage.to_dict('records'), 'interval_scores_by_month': by_month.to_dict('records'),
        'battery': asdict(battery), 'storage_scores': storage.to_dict('records'), 'storage_comparison': comparisons,
        'storage_diagnostics': {str(plant_mw): diagnostics for plant_mw, (_, diagnostics) in runs.items()},
    }
    args.output.mkdir(parents=True, exist_ok=True)
    intervals.to_csv(args.output/'capture_intervals.csv', index=False)
    daily.to_csv(args.output/'storage_daily.csv', index=False)
    hourly.to_csv(args.output/'storage_hourly.csv', index=False)
    (args.output/'summary.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    plot_results(args.output/'forecast_uncertainty.png', intervals, daily, model)
    print(coverage.to_string(index=False))
    print(storage.to_string(index=False))
    print(pd.DataFrame(comparisons).to_string(index=False))
    print(f'Results: {args.output}')


if __name__ == '__main__':
    main()
