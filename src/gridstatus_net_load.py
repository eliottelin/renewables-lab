"""Replay complete Grid Status forecast responses at the Pacific issue cutoff."""

from datetime import date, timedelta
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.caiso_pipeline import TZ, expected_index, sha256
from src.forecasting import issuance_and_cutoff
from src.forecasting_net_load import NET_LOAD_FEATURES

DEMAND = 'caiso_load_forecast_2_day'
RENEWABLES = 'caiso_renewables_forecast_dam'
START = 'interval_start_utc'
PUBLISHED = 'publish_time_utc'
SCOPES = {
    DEMAND: ('tac_area_name', 'CA ISO-TAC', {'load_forecast': 'demand_forecast_mw'}, 'demand_published_at_utc'),
    RENEWABLES: ('location', 'CAISO', {'solar': 'solar_forecast_mw', 'wind': 'wind_forecast_mw'},
                 'renewables_published_at_utc'),
}


def _read_responses(path: Path) -> dict[str, pd.DataFrame]:
    rows: dict[str, list[dict]] = {name: [] for name in SCOPES}
    with path.open() as handle:
        for line in handle:
            if not line.strip():
                continue
            batch = json.loads(line)
            name = batch['args']['dataset_id']
            if name not in rows:
                continue
            result = batch['result']
            data = result.get('structuredContent')
            if result.get('isError') or data is None:
                raise ValueError(f'An archive request for {name} failed.')
            if data['truncated'] or data['returned_count'] != len(data['rows']):
                raise ValueError(f'A response for {name} was truncated. Re-export with a smaller time range.')
            rows[name].extend(data['rows'])

    frames = {}
    for name, (scope, area, values, _) in SCOPES.items():
        columns = [START, 'interval_end_utc', PUBLISHED, scope, *values]
        frame = pd.DataFrame(rows[name], columns=pd.Index(columns))
        if not frame[scope].eq(area).all():
            raise ValueError(f'Expected only {area} rows from {name}.')
        for column in (START, 'interval_end_utc', PUBLISHED):
            if not frame[column].astype(str).str.endswith(('Z', '+00:00')).all():
                raise ValueError(f'{name} needs explicit UTC timestamps in {column}.')
            frame[column] = pd.to_datetime(frame[column], format='ISO8601', utc=True)
        if not (frame.interval_end_utc - frame[START]).eq(timedelta(hours=1)).all():
            raise ValueError(f'{name} has a nonhourly delivery interval.')
        for column in values:
            frame[column] = pd.to_numeric(frame[column], errors='raise')
        numeric = frame[list(values)].to_numpy(dtype=float)
        if not np.isfinite(numeric).all() or (numeric < 0).any():
            raise ValueError(f'{name} contains missing, nonfinite or negative forecast MW.')
        frame['day'] = frame[START].dt.tz_convert(TZ).dt.strftime('%Y-%m-%d')
        frames[name] = frame.rename(columns=values)
    return frames


def _as_of(frame: pd.DataFrame, index: pd.DatetimeIndex, cutoff, label: str) -> pd.DataFrame:
    eligible = frame.loc[frame[PUBLISHED].le(cutoff)].drop(columns='day')
    newest = eligible.groupby(START)[PUBLISHED].transform('max')
    selected = eligible.loc[eligible[PUBLISHED].eq(newest)].drop_duplicates()
    if selected[START].duplicated().any():
        raise ValueError(f'Conflicting versions with identical publication times for {label}.')
    return selected.set_index(START).rename(columns={PUBLISHED: label}).reindex(index)


def load_versioned_forecasts(path: Path) -> tuple[pd.DataFrame, dict]:
    """Take latest eligible 2DA load and total solar/wind on full UTC grids."""
    frames = _read_responses(path)
    by_day = {name: {str(day): group for day, group in frame.groupby('day')} for name, frame in frames.items()}
    names = ('demand_forecast_mw', 'solar_forecast_mw', 'wind_forecast_mw')
    days = sorted(set(by_day[DEMAND]) | set(by_day[RENEWABLES]))
    results = []
    usable = []
    omitted = []
    for key in days:
        day = date.fromisoformat(key)
        cutoff, _ = issuance_and_cutoff(day)
        index = expected_index(day.isoformat(), (day + timedelta(days=1)).isoformat(), 'h')
        chosen = []
        for name, (_, _, values, published) in SCOPES.items():
            series = by_day[name].get(key, frames[name].iloc[:0])
            selected = _as_of(series, index, cutoff, published)
            chosen.append(selected[[*values.values(), published]])
        hourly = pd.concat(chosen, axis=1).assign(delivery_date=key)
        if hourly[list(names)].isna().any().any():
            omitted.append(key)
            continue
        hourly['net_load_forecast_mw'] = hourly[names[0]] - hourly[names[1]] - hourly[names[2]]
        hourly['cutoff_utc'] = cutoff.tz_convert('UTC')
        results.append(hourly)
        usable.append(key)
    combined = pd.concat(results) if results else pd.DataFrame(
        columns=pd.Index(['delivery_date', 'solar_forecast_mw', 'net_load_forecast_mw']),
    )
    return combined, {'archive_sha256': sha256(path.read_bytes()),
                      'delivery_dates_with_archive_rows': len(days),
                      'usable_delivery_dates': usable, 'incomplete_delivery_dates': omitted,
                      'availability_basis': 'Grid Status publish_time_utc; CAISO original-release equivalence pending'}


def load_versioned_features(path: Path) -> tuple[pd.DataFrame, dict]:
    hourly, coverage = load_versioned_forecasts(path)
    rows = []
    for day, frame in hourly.groupby('delivery_date'):
        solar = frame.solar_forecast_mw.to_numpy(dtype=float)
        net = frame.net_load_forecast_mw.to_numpy(dtype=float)
        if solar.sum() > 0:
            rows.append((pd.Timestamp(str(day)), net.mean(), net.min(), np.average(net, weights=solar), path.name))
    features = pd.DataFrame(rows, columns=pd.Index(['delivery_date', *NET_LOAD_FEATURES, 'audit_file']))
    return features.set_index('delivery_date'), {**coverage, 'forecast_days_with_features': len(features)}
