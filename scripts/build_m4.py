"""Build the Phase 1 commercial scenarios and executive briefing."""

import argparse
from dataclasses import asdict
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.m4_scenarios import energy_value

FACTORS = (Decimal('.20'), Decimal('.25'), Decimal('.30'))
PRICE_KEYS = ('april_capture', 'june_capture', 'june_flat')


def read_evidence():
    """Derive exhibits from the checksummed historical studies."""
    from src.forecasting_extended import checked_hourly
    from src.m2_analysis import load_built
    from src.weather_artifacts import load_study

    _, tables, market = load_built(ROOT)
    monthly = tables['monthly_capture'].query("hub == 'SP15' and technology == 'solar'").set_index('period')
    april, june = monthly.loc['2025-04'], monthly.loc['2025-06']
    if april.status != 'ok' or june.status != 'ok':
        raise ValueError('The selected scenario anchor months must have complete coverage.')
    predictions, lock, conclusions, models = load_study(ROOT)
    scores = predictions['scores'].query("partition == 'test'").set_index('model')
    monthly_scores = predictions['monthly_scores'].query("partition == 'test'").set_index(['month', 'model'])
    primary = lock['selected_model']
    simple = lock['selected_baseline']
    source, hourly_manifest = checked_hourly(ROOT, '2026-10-01', '2026-12-01')
    source.index = source.index.tz_convert('America/Los_Angeles')
    sample = source.loc['2026-11-30', ['lmp_usd_per_mwh', 'solar_mwh_export']]
    if len(sample) != 24 or sample.isna().any().any() or sample.solar_mwh_export.sum() <= 0:
        raise ValueError('The illustrative day requires 24 usable observations and positive exports.')
    return {
        'market_id': market['analysis_id'],
        'target_dataset_id': hourly_manifest['dataset_id'],
        'model_experiment_id': models['experiment_id'],
        'prices': {
            'april_capture': f'{april.export_capture_price:.2f}',
            'june_capture': f'{june.export_capture_price:.2f}',
            'june_flat': f'{june.time_weighted_price:.2f}',
        },
        'day': '2026-11-30',
        'day_flat': float(sample.lmp_usd_per_mwh.mean()),
        'day_capture': float((sample.lmp_usd_per_mwh * sample.solar_mwh_export).sum() / sample.solar_mwh_export.sum()),
        'hours': [
            {'hour_pt': timestamp.hour, 'lmp_usd_per_mwh': float(row.lmp_usd_per_mwh),
             'solar_export_mwh': float(row.solar_mwh_export)}
            for timestamp, row in sample.iterrows()
        ],
        'mae': {key: float(scores.loc[model, 'mae']) for key, model in (
            ('simple', simple), ('past_xgb', 'daily_xgb_control'),
            ('weather_xgb', primary), ('hourly_xgb', 'hourly_xgb'))},
        'month_mae': {month: {
            'simple': float(monthly_scores.loc[(month, simple), 'mae']),
            'weather_xgb': float(monthly_scores.loc[(month, primary), 'mae']),
        } for month in ('2026-10', '2026-11')},
        'scored_days': conclusions['scored_days'],
        'calendar_days': conclusions['calendar_days'],
        'mae_reduction_pct': conclusions['mae_reduction_pct'],
        'paired_ci': [conclusions['ci95_low'], conclusions['ci95_high']],
    }


def write_report(output: Path, evidence: dict, capacity: Decimal):
    import csv
    from src.m4_briefing import build_deck

    output.mkdir(parents=True, exist_ok=True)
    (output / 'evidence.json').write_text(json.dumps(evidence, indent=2, allow_nan=False) + '\n')
    rows = {}
    with (output / 'scenario_values.csv').open('w', newline='') as stream:
        fields = ['price_assumption', 'capacity_mw_ac', 'net_capacity_factor', 'price_usd_mwh',
                  'annual_export_mwh', 'gross_energy_value_usd']
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for factor in FACTORS:
            rows[factor] = {}
            for key in PRICE_KEYS:
                result = energy_value(capacity, factor, Decimal(evidence['prices'][key]))
                rows[factor][key] = result
                writer.writerow({'price_assumption': key, **asdict(result)})
    with (output / 'hourly_example.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=['hour_pt', 'lmp_usd_per_mwh', 'solar_export_mwh'])
        writer.writeheader()
        writer.writerows(evidence['hours'])
    build_deck(output, evidence, rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'reports/m4')
    parser.add_argument('--capacity-mw', default='100', help='Illustrative AC capacity in MW')
    parser.add_argument('--evidence', type=Path, help='Use a supplied M4 evidence snapshot instead of the local caches')
    args = parser.parse_args()
    try:
        capacity = Decimal(args.capacity_mw)
        energy_value(capacity, Decimal('.25'), Decimal(0))
    except (InvalidOperation, ValueError) as exc:
        parser.error(str(exc))
    evidence = json.loads(args.evidence.read_text()) if args.evidence else read_evidence()
    write_report(args.output_dir, evidence, capacity)
    print(f"M4 briefing built in {args.output_dir}")
    print(f"Market analysis {evidence['market_id']} | weather experiment {evidence['model_experiment_id']}")


if __name__ == '__main__':
    main()
