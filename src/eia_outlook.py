"""Read and select original EIA Short-Term Energy Outlook releases by date."""

from datetime import date, datetime, timezone
from io import BytesIO, StringIO
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from typing import cast
from urllib.parse import urljoin

import pandas as pd
import requests

from src.caiso_pipeline import sha256

ARCHIVE = 'https://www.eia.gov/outlooks/steo/outlook.php'
OUTLOOK_SERIES = {
    '5btab': {'NGHHMCF': 'henry_hub_gas'},
    '7btab': {'ELTCP_PAC': 'pacific_electricity_sales_twh'},
    '7d(2)tab': {'HVEPGEN_CA': 'california_hydro_twh', 'HVEPGEN_NW': 'nw_hydro_twh'},
}
OUTLOOK_FEATURES = tuple(name for series in OUTLOOK_SERIES.values() for name in series.values())
MONTHS = {month: i for i, month in enumerate('Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(), 1)}


def read_outlook(body: bytes, release: date) -> pd.DataFrame:
    """Extract monthly cells by EIA series code, excluding quarter/year columns."""
    result = []
    with pd.ExcelFile(BytesIO(body), engine='openpyxl') as workbook:
        edition = cast(pd.DataFrame, workbook.parse('Dates', header=None, nrows=1)).iat[0, 3]
        if pd.Period(edition, freq='M') != pd.Period(release, freq='M'):
            raise ValueError(f'EIA workbook edition {edition!r} does not match the release {release}.')
        for sheet, series in OUTLOOK_SERIES.items():
            table = cast(pd.DataFrame, workbook.parse(sheet, header=None))
            year = 0
            month_columns = {}
            for column, month in enumerate(table.iloc[3]):
                header = table.iat[2, column]
                if pd.notna(header) and str(header).split('.')[0].isdigit():
                    year = int(header)
                if month in MONTHS and year:
                    target = pd.Period(year=year, month=MONTHS[month], freq='M')
                    if target in month_columns:
                        raise ValueError(f'Duplicate EIA target month {target} in {sheet}.')
                    month_columns[target] = column
            for code, name in series.items():
                rows = table.loc[table[0].eq(code)]
                if len(rows) != 1 or not month_columns:
                    raise ValueError(f'Unavailable or ambiguous EIA series {code} in {sheet} on {release}.')
                values = rows.iloc[0, list(month_columns.values())]
                result.append(pd.Series(pd.to_numeric(values, errors='coerce').to_numpy(), index=pd.PeriodIndex(list(month_columns)), name=name))
    frame = pd.concat(result, axis=1).rename_axis('target_month').reset_index()
    return frame.assign(release_date=pd.Timestamp(release))


def outlook_as_of(vintages: pd.DataFrame, issue_days: pd.DatetimeIndex, months: pd.PeriodIndex) -> pd.DataFrame:
    """Choose the latest edition released before the issue date for each target month."""
    requests_by_day = pd.DataFrame({'issue_day': pd.Series(issue_days).dt.normalize().astype('datetime64[ns]'),
                                    'target_month': months, 'row': range(len(months))})
    releases = vintages.assign(release_date=vintages.release_date.astype('datetime64[ns]'))
    result = pd.merge_asof(
        requests_by_day.sort_values('issue_day'), releases.sort_values('release_date'),
        left_on='issue_day', right_on='release_date', by='target_month', allow_exact_matches=False,
    )
    return result.sort_values('row').drop(columns='row').reset_index(drop=True)


def cache_file(session: requests.Session, path: Path, url: str, offline: bool, refresh: bool = False) -> bytes:
    sidecar = path.with_suffix(path.suffix + '.json')
    if path.exists() and sidecar.exists() and not refresh:
        data = path.read_bytes()
        meta = json.loads(sidecar.read_text())
        if meta['sha256'] != sha256(data) or meta['source_url'] != url:
            raise ValueError(f'EIA cached source metadata mismatch for {path.name}.')
        return data
    if offline:
        raise FileNotFoundError(f'Missing cached EIA file {path}.')
    response = session.get(url, timeout=(10, 45))
    response.raise_for_status()
    path.parent.mkdir(parents=True, exist_ok=True)
    data = response.content
    metadata = {'source_url': url, 'sha256': sha256(data), 'retrieved_at_utc': datetime.now(timezone.utc).isoformat()}
    with TemporaryDirectory(dir=path.parent) as temporary:
        staged = Path(temporary) / path.name
        staged.write_bytes(data)
        staged.replace(path)
        staged_meta = Path(temporary) / sidecar.name
        staged_meta.write_text(json.dumps(metadata, indent=2) + '\n')
        staged_meta.replace(sidecar)
    return data


def load_outlook_vintages(root: Path, first: date, last: date, *, offline: bool) -> pd.DataFrame:
    folder = root / 'data/raw/eia/steo'
    snapshots = []
    with requests.Session() as session:
        catalog = cache_file(session, folder/'archive.html', ARCHIVE, offline, refresh=not offline)
        for table in pd.read_html(StringIO(catalog.decode('utf-8')), match='Excel Data File', extract_links='body'):
            for row in table.itertuples(index=False, name=None):
                release_label, _ = row[1]
                _, workbook_link = row[3]
                if not release_label or not workbook_link:
                    continue
                release = datetime.strptime(release_label, '%m/%d/%Y').date()
                url = urljoin(ARCHIVE, workbook_link)
                if not first <= release <= last or not re.fullmatch(r'https://www\.eia\.gov/outlooks/steo/archives/[a-z]{3}\d{2}_base\.xlsx', url):
                    continue
                body = cache_file(session, folder/f'{release}.xlsx', url, offline)
                snapshots.append(read_outlook(body, release).assign(source_url=url, source_sha256=sha256(body)))
    if not snapshots:
        raise ValueError(f'No EIA outlook releases available between {first} and {last}.')
    vintages = pd.concat(snapshots, ignore_index=True)
    if vintages.duplicated(['release_date', 'target_month']).any():
        raise ValueError('Duplicate vintage/target month in the EIA archive.')
    return vintages
