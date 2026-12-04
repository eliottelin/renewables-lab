"""Publication-dated CAISO generation outage schedules for the SP15 forecast."""

from datetime import date, timedelta
import json
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from src.caiso_pipeline import RawCache, expected_index, local_midnight, sha256
from src.net_load_inputs import read_forecast_zip

OUTAGE_COLUMN = 'sp15_thermal_outage_mw'
OUTAGE_REPORT_AGE_DAYS = 15
OUTAGE_URL = 'https://oasis.caiso.com/oasisapi/GroupZip'


def outage_snapshot(body: bytes, report: date) -> pd.DataFrame:
    """Keep complete hourly days of SP15 thermal outages from one report edition."""
    raw = read_forecast_zip(body)
    if not raw.REPORT_DATE.eq(report.isoformat()).all():
        raise ValueError(f'CAISO outage report date does not match {report}.')
    rows = raw.loc[raw.TRADING_HUB.eq('SP15') & raw.FUEL_CATEGORY.eq('Thermal')
                   & raw.XML_DATA_ITEM.eq('OUTAGE MW')].copy()
    rows['start'] = pd.to_datetime(rows.INTERVALSTARTTIME_GMT, utc=True)
    rows['end'] = pd.to_datetime(rows.INTERVALENDTIME_GMT, utc=True)
    rows['MW'] = pd.to_numeric(rows.MW, errors='raise')
    rows['delivery_date'] = pd.to_datetime(rows.OUTAGE_DATE)
    summaries = []
    for day, group in rows.groupby('delivery_date'):
        delivery = day.date()
        if not report <= delivery <= report + timedelta(days=29):
            raise ValueError(f'Invalid outage delivery date {delivery} for report {report}.')
        expected = expected_index(str(delivery), str(delivery + timedelta(days=1)), 'h')
        group = group.sort_values('start')
        values = group.MW.to_numpy(float)
        if (pd.DatetimeIndex(group.start).equals(expected) and (group.end - group.start).eq(timedelta(hours=1)).all()
                and np.isfinite(values).all() and (values >= 0).all()):
            summaries.append({'delivery_date': day, 'outage_report_date': str(report), OUTAGE_COLUMN: float(values.mean())})
    return pd.DataFrame(summaries, columns=pd.Index(['delivery_date', 'outage_report_date', OUTAGE_COLUMN]))


def select_outage_features(snapshots: pd.DataFrame) -> pd.DataFrame:
    """Use only report dates before the issue day because the source is date-only."""
    age = (snapshots.delivery_date - pd.to_datetime(snapshots.outage_report_date)).dt.days
    return (snapshots.loc[age.between(2, OUTAGE_REPORT_AGE_DAYS)]
            .sort_values(['delivery_date', 'outage_report_date'])
            .drop_duplicates('delivery_date', keep='last').set_index('delivery_date'))


def load_outage_features(root: Path, first: date, last: date, *, offline: bool) -> tuple[pd.DataFrame, dict]:
    folder = root/'data/raw/caiso/outage_schedules'
    cache = RawCache(folder, offline=offline)
    errors = {}
    snapshots = []
    report_files = {}
    for report in pd.date_range(first, last, freq='14D'):
        day = str(report.date())
        name = f'{day}.zip'
        params = {'groupid': 'AGGR_OUTAGE_SCH_GRP', 'resultformat': 6, 'version': 1,
                  'startdatetime': local_midnight(day).tz_convert('UTC').strftime('%Y%m%dT%H:%M-0000')}
        try:
            body = cache.fetch(name, OUTAGE_URL, params)
        except (FileNotFoundError, requests.RequestException, RuntimeError) as exc:
            errors[day] = str(exc)
            continue
        try:
            snapshot = outage_snapshot(body, report.date())
        except ValueError as exc:
            errors[day] = str(exc)
            continue
        metadata = json.loads((folder/f'{name}.json').read_text())
        report_files[day] = {'sha256': sha256(body), 'source_url': metadata['resolved_url']}
        snapshots.append(snapshot)
    if not snapshots:
        raise ValueError(f'No usable CAISO outage reports. First issues: {list(errors.items())[:3]}')
    return select_outage_features(pd.concat(snapshots, ignore_index=True)), {'reports': report_files, 'unavailable': errors}
