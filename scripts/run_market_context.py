"""Reproduce the F3 next-day and next-year market-context comparisons."""

import argparse
from datetime import date
import json
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.eia_outlook import load_outlook_vintages
from src.forecasting import paired_bootstrap, score_table
from src.forecasting_market_context import DAILY_CONTROL, DAILY_GROUPS, daily_context_predictions, monthly_outlook_predictions
from src.forecasting_weather import TEST
from src.market_context_inputs import load_outage_features
from src.next_year_forecast import monthly_history
from src.planned_solar import load_planned_solar
from src.weather_artifacts import RUN, load_study


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--offline', action='store_true', help='Replay locally cached source releases.')
    parser.add_argument('--planned-additions', action='store_true', help='Test planned California PV capacity in the monthly comparison.')
    parser.add_argument('--output', type=Path, help='Override the output directory for this comparison.')
    args = parser.parse_args()
    output = args.output or ROOT/'data/processed'/('f3_planned_additions' if args.planned_additions else 'f3_market_context')
    as_of = date(2026, 12, 3)
    _, _, _, weather = load_study(ROOT)
    daily = pd.read_parquet(ROOT/'data/processed'/RUN/'all_daily.parquet')
    outlook = load_outlook_vintages(ROOT, date(2022, 9, 1), as_of, offline=args.offline)
    outages, receipts = load_outage_features(ROOT, date(2024, 12, 30), date(2026, 11, 29), offline=args.offline)
    days = daily_context_predictions(daily, outages, outlook)
    planned = None
    planned_audits = []
    if args.planned_additions:
        planned, planned_audits = load_planned_solar(ROOT, '2022-09', '2025-08', offline=args.offline)
    months = monthly_outlook_predictions(monthly_history(ROOT), outlook, as_of, planned=planned)
    daily_scores = score_table(days)
    monthly_scores = score_table(months) if not months.empty else pd.DataFrame()
    report = {
        'as_of': as_of.isoformat(), 'evaluation': 'retrospective; periods already used by prior experiments',
        'previous_weather_experiment_id': weather['experiment_id'],
        'outage_archive': receipts, 'eia_releases': outlook[['release_date', 'source_url', 'source_sha256']]
        .drop_duplicates().assign(release_date=lambda frame: frame.release_date.dt.strftime('%Y-%m-%d')).to_dict('records'),
        'daily_scores': daily_scores.to_dict('records'),
        'daily_oct_nov_scores': score_table(days.loc[days.delivery_date.between(*TEST, inclusive='left')]).to_dict('records'),
        'daily_scores_by_month': score_table(days.assign(month=days.delivery_date.str[:7]), ('month', 'model')).to_dict('records'),
        'negative_hour_day_scores': score_table(days.loc[days.actual_has_negative_prices.astype(bool)]).to_dict('records'),
        'paired_daily_improvements': {name: paired_bootstrap(days, DAILY_CONTROL, name) for name in DAILY_GROUPS if name != DAILY_CONTROL},
        'monthly_scores': monthly_scores.to_dict('records'),
        'monthly_scores_by_issue': [] if months.empty else score_table(months, ('issue_month', 'model')).to_dict('records'),
        'monthly_distinct_targets': 0 if months.empty else int(months.delivery_date.nunique()),
        'monthly_issues': [] if months.empty else sorted(months.issue_month.unique()),
    }
    if args.planned_additions:
        report['planned_solar_editions'] = planned_audits
    output.mkdir(parents=True, exist_ok=True)
    days.to_csv(output/'daily_predictions.csv', index=False)
    months.to_csv(output/'monthly_predictions.csv', index=False)
    (output/'summary.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(daily_scores.to_string(index=False))
    print(monthly_scores.to_string(index=False))
    print(f'Results: {output}')


if __name__ == '__main__':
    main()
