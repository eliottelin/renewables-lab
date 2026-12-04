import json
from datetime import date, timedelta

import pandas as pd
import pytest

from src.caiso_pipeline import expected_index
from src.gridstatus_net_load import DEMAND, RENEWABLES, load_versioned_forecasts


def batch(dataset, rows, *, truncated=False):
    return {'args': {'dataset_id': dataset}, 'result': {
        'isError': False, 'structuredContent': {'rows': rows, 'returned_count': len(rows), 'truncated': truncated},
    }}


def versioned_day(day):
    grid = expected_index(day.isoformat(), (day + timedelta(days=1)).isoformat(), 'h')
    base = [{'interval_start_utc': hour.isoformat(),
             'interval_end_utc': (hour + pd.DateOffset(hours=1)).isoformat()} for hour in grid]
    load = [dict(row, tac_area_name='CA ISO-TAC', load_forecast=100,
                 publish_time_utc='2026-10-30T16:10:00Z') for row in base]
    renewables = [
        dict(row, location='CAISO', solar=80, wind=30, publish_time_utc=stamp)
        for row in base for stamp in ('2026-10-30T14:00:00Z', '2026-10-31T15:00:00Z')
    ]
    renewables += [dict(row, location='CAISO', solar=600, wind=20, publish_time_utc='2026-10-31T15:01:00Z')
                   for row in base]
    return grid, load, renewables


def save(path, *batches):
    path.write_text(''.join(json.dumps(item) + '\n' for item in batches))


def test_latest_version_by_cutoff_uses_all_real_hours_and_preserves_signed_net_load(tmp_path):
    day = date(2026, 11, 1)
    grid, load, renewables = versioned_day(day)
    path = tmp_path / 'forecasts.jsonl'
    save(path, batch(DEMAND, load), batch(RENEWABLES, renewables))
    hourly, coverage = load_versioned_forecasts(path)
    assert hourly.index.equals(grid)
    assert len(hourly) == 25
    assert hourly['renewables_published_at_utc'].eq(pd.Timestamp('2026-10-31T15:00Z')).all()
    assert hourly.net_load_forecast_mw.eq(-10).all()
    assert coverage['usable_delivery_dates'] == [day.isoformat()]


def test_rejects_truncated_and_ambiguous_archive_rows(tmp_path):
    _, load, renewable = versioned_day(date(2026, 11, 1))
    path = tmp_path / 'forecasts.jsonl'
    save(path, batch(DEMAND, load, truncated=True), batch(RENEWABLES, renewable))
    with pytest.raises(ValueError, match='truncated'):
        load_versioned_forecasts(path)
    save(path, batch(DEMAND, load), batch(RENEWABLES, renewable + [dict(renewable[1], solar=99)]))
    with pytest.raises(ValueError, match='Conflicting'):
        load_versioned_forecasts(path)
