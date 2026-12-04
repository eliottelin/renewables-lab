"""California planned PV capacity from dated EIA Electric Power Monthly issues."""

from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np
import pandas as pd
import requests

from src.caiso_pipeline import sha256

ARCHIVE_BASE = 'https://www.eia.gov/electricity/monthly/archive/'
PLANNED_SOLAR_MW = 'planned_solar_mw'


def read_planned_solar(body: bytes, edition: pd.Period, available: date) -> pd.DataFrame:
    """Extract monthly California photovoltaic nameplate MW from one Table 6.5."""
    table = pd.read_excel(BytesIO(body), header=1, engine='openpyxl').dropna(subset=['Plant ID'])
    dates = pd.Series(pd.PeriodIndex.from_fields(year=table.Year, month=table.Month, freq='M'), index=table.index)
    solar = table['Plant State'].eq('CA') & table['Energy Source Code'].eq('SUN') & table['Prime Mover Code'].eq('PV')
    rows = table.loc[solar]
    mw = pd.to_numeric(rows['Nameplate Capacity (MW)'], errors='raise')
    if rows.duplicated(['Plant ID', 'Generator ID']).any() or not np.isfinite(mw).all() or mw.lt(0).any():
        raise ValueError(f'Invalid or duplicate California PV capacity in the {edition} issue.')
    scheduled = mw.groupby(dates.loc[solar]).sum()
    last = pd.Period(ordinal=min(dates.max().ordinal, edition.ordinal + 24), freq='M')
    grid = pd.period_range(dates.min(), last, freq='M')
    return pd.DataFrame({'planned_month': grid, 'monthly_planned_mw': scheduled.reindex(grid, fill_value=0).to_numpy(float),
                         'edition_month': edition, 'available_date': pd.Timestamp(available)})


def planned_solar_as_of(planned: pd.DataFrame, issue_days: pd.DatetimeIndex, months: pd.PeriodIndex) -> pd.DataFrame:
    """Sum scheduled additions from the issue month to the month before delivery."""
    editions = planned[['edition_month', 'available_date']].drop_duplicates().sort_values('edition_month')
    schedules = {edition: frame.set_index('planned_month').monthly_planned_mw.sort_index()
                 for edition, frame in planned.groupby('edition_month')}
    rows = []
    for issue, target in zip(issue_days, months, strict=True):
        row = {PLANNED_SOLAR_MW: np.nan, 'planned_edition': None, 'planned_available_date': None}
        eligible = editions.loc[editions.available_date < issue.normalize()]
        if not eligible.empty:
            edition = eligible.iloc[-1]
            schedule = schedules[edition.edition_month]
            first, last = issue.to_period('M'), target - 1
            if schedule.index.min() <= first <= last <= schedule.index.max():
                row = {PLANNED_SOLAR_MW: float(schedule.loc[first:last].sum()),
                       'planned_edition': str(edition.edition_month),
                       'planned_available_date': edition.available_date.date().isoformat()}
        rows.append(row)
    return pd.DataFrame(rows)


def _cache_planned_table(session: requests.Session, path: Path, issue: pd.Period, offline: bool) -> tuple[bytes, dict]:
    url = ARCHIVE_BASE + issue.strftime('%B%Y').lower() + '.zip'
    sidecar = path.with_suffix('.xlsx.json')
    if path.is_file() and sidecar.is_file():
        body = path.read_bytes()
        audit = json.loads(sidecar.read_text())
        if audit['archive_url'] != url or audit['table_sha256'] != sha256(body):
            raise ValueError(f'EIA planned capacity source or checksum mismatch in the {issue} issue.')
        return body, audit
    if offline:
        raise FileNotFoundError(f'Missing cached EIA planned capacity table for {issue}.')

    response = session.get(url, timeout=(10, 45))
    response.raise_for_status()
    modified = parsedate_to_datetime(response.headers['Last-Modified']).astimezone(timezone.utc)
    with ZipFile(BytesIO(response.content)) as archive:
        member = archive.getinfo('Table_6_05.xlsx')
        body = archive.read(member)
    member_date = date(*member.date_time[:3])
    available = max(issue.end_time.date(), modified.date(), member_date)
    audit = {'edition_month': str(issue), 'available_date': str(available), 'archive_url': url,
             'archive_last_modified_utc': modified.isoformat(), 'member_date': str(member_date),
             'archive_sha256': sha256(response.content), 'table_sha256': sha256(body),
             'retrieved_at_utc': datetime.now(timezone.utc).isoformat()}
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as temporary:
        table = Path(temporary)/path.name
        metadata = Path(temporary)/sidecar.name
        table.write_bytes(body)
        metadata.write_text(json.dumps(audit, indent=2) + '\n')
        table.replace(path)
        metadata.replace(sidecar)
    return body, audit


def load_planned_solar(root: Path, first: str, last: str, *, offline: bool) -> tuple[pd.DataFrame, list[dict]]:
    folder = root/'data/raw/eia/electric_power_monthly'
    editions, audits = [], []
    with requests.Session() as session:
        for issue in pd.period_range(first, last, freq='M'):
            body, audit = _cache_planned_table(session, folder/f'{issue}.xlsx', issue, offline)
            editions.append(read_planned_solar(body, issue, date.fromisoformat(audit['available_date'])))
            audits.append(audit)
    return pd.concat(editions, ignore_index=True), audits
