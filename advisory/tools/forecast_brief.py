"""Read the selected solar capture-price models and their F5 evidence."""

import argparse
from datetime import date
import json
from pathlib import Path

import pandas as pd

from src.caiso_pipeline import sha256
from src.f5_results import FOLDER, LABELS, LIVE_MODEL, load_summary

ROOT = Path(__file__).resolve().parents[2]


def forecast_brief(
    root: Path, delivery_date: str | None = None, *, live: bool = False, model: str | None = None,
    technology: str = 'solar', training_days: int = 730,
) -> dict:
    if technology == 'wind':
        from src.wind_forecast import WIND_MODEL_NAMES, predict_wind_tomorrow, preferred_wind_model

        preferred = preferred_wind_model(root)
        selected = model or preferred
        result = {'benchmark': 'CAISO-wide exported wind energy weighted at SP15 day-ahead prices',
                  'preferred_model': preferred, 'selected_model': selected, 'model_label': WIND_MODEL_NAMES[selected]}
        if live:
            result['tomorrow'] = guided_forecasts(predict_wind_tomorrow(root, (selected,), training_days),
                                                  (selected,), training_days)
        elif delivery_date:
            from src.wind_forecast import saved_wind_forecasts

            result['replay'] = saved_wind_forecasts(root, delivery_date, selected)
        return result
    if technology != 'solar':
        raise ValueError('Choose solar or wind.')
    report = load_summary(root)
    comparison = sorted(report['comparison'], key=lambda row: row['rank'])
    leader = comparison[0]['model']
    rank = {row['model']: row['rank'] for row in comparison}
    mae = {row['model']: row['mae'] for row in report['periods']['jan_nov']['daily_scores']}

    def entry(model):
        return {'model': model, 'label': LABELS[model], 'replay_rank': rank[model], 'replay_mae_usd_per_mwh': mae[model]}

    def provenance(name):
        path = FOLDER / name
        digest = sha256((root / path).read_bytes())
        expected = report.get('outputs', {}).get(name)
        if expected is not None and digest != expected:
            raise ValueError(f'{path} checksum differs from the published scorecard')
        return {'file': str(path), 'sha256': digest}

    result = {
        'benchmark': 'CAISO-wide exported solar energy weighted at SP15 day-ahead prices',
        'evaluation': report['evaluation'],
        'weather_experiment_id': report['weather_experiment_id'],
        'first_replay_date': report['first_delivery_date'],
        'last_replay_date': report['last_delivery_date'],
        'live_default': entry(leader),
        'established_model': entry(LIVE_MODEL),
        'replay_leader': entry(leader),
        'sources': [provenance('summary.json')],
    }
    if delivery_date is not None:
        filename = 'daily_predictions.parquet'
        result['sources'].append(provenance(filename))
        models = list(dict.fromkeys([LIVE_MODEL, leader]))
        predictions = pd.read_parquet(root / FOLDER / filename, filters=[('delivery_date', '=', delivery_date)])
        selected = predictions.loc[predictions.model.isin(models)].set_index('model')
        if selected.index.has_duplicates or set(selected.index) != set(models):
            raise ValueError(f'{delivery_date} is not in the bundled replay with both selected models.')
        observed = selected.loc[LIVE_MODEL, 'actual']
        result['replay'] = {
            'delivery_date': delivery_date,
            'issued_at_pt': selected.loc[LIVE_MODEL, 'issued_at'],
            'feature_cutoff': selected.loc[LIVE_MODEL, 'feature_cutoff'],
            'actual_capture_price': float(observed) if pd.notna(observed) else None,
            'forecasts': [{**entry(model), 'capture_price': float(selected.loc[model, 'prediction'])} for model in models],
        }
    if live:
        from src.training_lab import predict_tomorrow

        model = model or leader
        requested = tuple(dict.fromkeys([model, LIVE_MODEL])) if model == leader else (model,)
        result['tomorrow'] = guided_forecasts(predict_tomorrow(root, requested, training_days),
                                              requested, training_days)
    return result


def guided_forecasts(result, models, training_days):
    delivery, cutoff, generated, forecasts = result
    return {'delivery_date': delivery.isoformat(), 'history_through': cutoff.isoformat(),
            'generated_at_utc': generated.isoformat(), 'training_window_days': training_days,
            'requested_models': list(models), 'forecasts': json.loads(forecasts.to_json(orient='records'))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--date', type=date.fromisoformat, help='Inspect a Pacific delivery date from the saved replay')
    mode.add_argument('--live', action='store_true', help='Fit tomorrow’s forecast using the Predict workflow')
    parser.add_argument('--technology', choices=['solar', 'wind'], default='solar')
    parser.add_argument('--model', help='Live model ID. Defaults to the technology’s replay leader.')
    parser.add_argument('--training-days', type=int, default=730, help='Calendar days of training history.')
    args = parser.parse_args()
    if args.model and not args.live:
        parser.error('--model applies to a live forecast.')
    if args.training_days < 120:
        parser.error('--training-days must be at least 120.')
    try:
        result = forecast_brief(ROOT, args.date.isoformat() if args.date else None, live=args.live,
                                model=args.model, technology=args.technology, training_days=args.training_days)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, KeyError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
