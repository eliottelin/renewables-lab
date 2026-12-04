"""Calibrate signed next-day price ranges from earlier forecast errors."""

from math import ceil

import numpy as np
import pandas as pd

from src.forecasting import issuance_and_cutoff

NOMINAL_LEVELS = (.8, .9)
ROLLING_DAYS = 90


def capture_ranges(predictions: pd.DataFrame, models: tuple[str, str]) -> pd.DataFrame:
    """Apply frozen and rolling error ranges on a shared set of scored dates."""
    rows = predictions.loc[predictions.model.isin(models)].copy()
    rows['delivery_date'] = pd.to_datetime(rows.delivery_date)
    points = rows.pivot(index='delivery_date', columns='model', values='prediction').reindex(columns=list(models))
    actual = rows.groupby('delivery_date').actual.first()
    test_days = sorted(rows.loc[rows.partition.eq('test'), 'delivery_date'].unique())
    if not test_days:
        raise ValueError('The saved forecasts contain no evaluation period.')
    _, first_cutoff = issuance_and_cutoff(test_days[0])
    errors = points.sub(actual, axis=0).abs().replace([np.inf, -np.inf], np.nan).dropna()
    frozen = errors.loc[:first_cutoff]
    output = []
    for day in test_days:
        if day not in errors.index:
            continue
        issue, cutoff = issuance_and_cutoff(day)
        banks = {'Fixed': frozen, 'Rolling 90': errors.loc[:cutoff].tail(ROLLING_DAYS)}
        observed = float(actual.at[day])
        for method, sample in banks.items():
            for nominal in NOMINAL_LEVELS:
                n = len(sample)
                rank = ceil((n + 1) * nominal)
                if rank > n:
                    raise ValueError(f'{method} has too few eligible errors for a {nominal:.0%} range.')
                for model in models:
                    radius = float(np.sort(sample[model].to_numpy(float))[rank - 1])
                    point = float(points.at[day, model])
                    lower, upper = point - radius, point + radius
                    miss = max(lower - observed, observed - upper, 0)
                    output.append({
                        'delivery_date': f'{day:%Y-%m-%d}',
                        'issued_at': issue.isoformat(), 'calibration_cutoff': cutoff.strftime('%Y-%m-%d'),
                        'last_calibration_date': sample.index[-1].strftime('%Y-%m-%d'), 'calibration_days': n,
                        'model': model, 'method': method, 'nominal': nominal, 'prediction': point, 'actual': observed,
                        'lower': lower, 'upper': upper, 'width': 2 * radius, 'covered': miss == 0,
                        'missed_below': observed < lower, 'missed_above': observed > upper,
                        'interval_score': 2 * radius + 2 * miss / (1 - nominal),
                    })
    if not output:
        raise ValueError('No complete next-day price observations to score.')
    return pd.DataFrame(output)


def summarize_ranges(ranges: pd.DataFrame, group: tuple[str, ...] = ('model', 'method', 'nominal')) -> pd.DataFrame:
    return (ranges.groupby(list(group), sort=True).agg(
        days=('covered', 'size'), coverage=('covered', 'mean'), mean_width=('width', 'mean'),
        mean_interval_score=('interval_score', 'mean'), misses_below=('missed_below', 'sum'),
        misses_above=('missed_above', 'sum'),
    ).reset_index())
