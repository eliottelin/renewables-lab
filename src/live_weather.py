"""Read a live HRRR run from Zarr or the equivalent native NOAA archive."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from threading import RLock

import pandas as pd
import requests

from src.caiso_pipeline import expected_index, sha256
from src.forecasting import issuance_and_cutoff
from src.weather_inputs import WeatherCache, day_weather, grid_points, published_before

NOAA = 'https://noaa-hrrr-bdp-pds.s3.amazonaws.com'
TIMEOUT = (5, 20)
# Native field, level, and corresponding ecCodes identifier.
FIELDS = {
    'temp': ('TMP', '2 m above ground', '2t', 'K', -60, 65),
    'ghi': ('DSWRF', 'surface', 'sdswrf', 'W m**-2', 0, 1500),
}
SOURCE = 'NOAA HRRR (native GRIB2)'
# The Zarr study's (y, x) cells on the 1799-column native CONUS grid.
GRID_CELLS = {'Kern': (489, 254), 'Mojave': (454, 274), 'Imperial': (375, 337)}
GRID_SIGNATURE = '78367561440d7c7b608b8532a02e4780'
_LOCK = RLock()


def indexed_fields(index, run, lead):
    """Select instantaneous messages and their exact inclusive byte ranges."""
    entries = [line.split(':') for line in index.splitlines() if line.strip()]
    locations = {}
    for position, entry in enumerate(entries[:-1]):
        if len(entry) < 6 or entry[2] != run.strftime('d=%Y%m%d%H') or entry[5] != f'{lead} hour fcst':
            continue
        for name, (field, level, *_rest) in FIELDS.items():
            if entry[3:5] != [field, level]:
                continue
            start, stop = int(entry[1]), int(entries[position + 1][1])
            if name in locations or not 0 <= start < stop <= start + 12 * 1024**2:
                raise ValueError(f'Unexpected native HRRR byte range for {field}.')
            locations[name] = (start, stop - 1)
    if set(locations) != set(FIELDS):
        raise ValueError('Native HRRR index is missing the required instantaneous fields.')
    return locations


def check_publication(response, cutoff):
    modified = response.headers.get('Last-Modified')
    if not published_before({'source_last_modified': modified}, cutoff):
        raise ValueError(f'Native HRRR publication is unverified or after the cutoff for {response.url.rsplit("/", 1)[-1]}.')
    return modified


def fetch_hour(run, cutoff, valid):
    lead = int((valid - run).total_seconds() // 3600)
    if not 1 <= lead <= 48:
        raise ValueError('The 12 UTC run must cover the full delivery day.')
    url = f'{NOAA}/hrrr.{run:%Y%m%d}/conus/hrrr.t12z.wrfsfcf{lead:02d}.grib2'
    with requests.Session() as session:
        index = session.get(url + '.idx', timeout=TIMEOUT)
        index.raise_for_status()
        modified = check_publication(index, cutoff)
        records = [{'url': index.url, 'sha256': sha256(index.content), 'source_last_modified': modified}]
        messages = {}
        for field, (start, end) in indexed_fields(index.text, run, lead).items():
            with session.get(url, headers={'Range': f'bytes={start}-{end}'}, timeout=TIMEOUT, stream=True) as response:
                response.raise_for_status()
                byte_range = response.headers.get('Content-Range', '')
                if response.status_code != 206 or not re.fullmatch(rf'bytes {start}-{end}/[0-9]+', byte_range):
                    raise ValueError('Native HRRR response did not match the requested byte range.')
                modified = check_publication(response, cutoff)
                body = response.content
                if len(body) != end - start + 1 or not (body.startswith(b'GRIB') and body.endswith(b'7777')):
                    raise ValueError('Native HRRR GRIB message was incomplete.')
                messages[field] = body
                records.append({
                    'url': url, 'range': byte_range, 'field': field,
                    'sha256': sha256(body), 'source_last_modified': modified,
                })
    return messages, records


def decode_hour(messages, run, valid):
    import eccodes as codes

    data = {}
    for field, body in messages.items():
        _, _, short_name, unit, low, high = FIELDS[field]
        message = codes.codes_new_from_message(body)
        try:
            expected = {
                'shortName': short_name, 'units': unit, 'stepType': 'instant',
                'dataDate': int(run.strftime('%Y%m%d')), 'dataTime': 1200,
                'validityDate': int(valid.strftime('%Y%m%d')), 'validityTime': valid.hour * 100,
                'Ni': 1799, 'Nj': 1059, 'md5Section3': GRID_SIGNATURE,
            }
            if any(codes.codes_get(message, key) != value for key, value in expected.items()):
                raise ValueError(f'Native HRRR metadata did not match the trained inputs for {field}.')
            indexes = [y * 1799 + x for y, x in GRID_CELLS.values()]
            values = codes.codes_get_double_elements(message, 'values', indexes)
            for point, raw in zip(GRID_CELLS, values, strict=True):
                value = float(raw)
                if field == 'temp':
                    value -= 273.15
                if not low <= value <= high:
                    raise ValueError(f'Native HRRR value was invalid for {point} {field}.')
                data[f'{field}_{point}'] = value
        finally:
            codes.codes_release(message)
    return data


def native_weather(root, day):
    """Acquire the same 12 UTC run, using the native file's publication time."""
    from eccodes import GribInternalError

    day = pd.Timestamp(day)
    if not isinstance(day, pd.Timestamp) or day.tz is not None or day != day.normalize():
        raise ValueError('Choose a Pacific delivery date.')
    cutoff, _ = issuance_and_cutoff(day)
    run = (day - pd.DateOffset(days=1)).tz_localize('UTC') + pd.DateOffset(hours=12)
    following = day + pd.DateOffset(days=1)
    index = expected_index(f'{day:%Y-%m-%d}', f'{following:%Y-%m-%d}', 'h')
    valid_times = index + pd.DateOffset(hours=1)
    folder = Path(root) / 'data/processed/live_hrrr_grib'
    cache = folder / f'{day:%Y-%m-%d}.parquet'
    metadata = cache.with_suffix('.json')
    with _LOCK:
        if cache.exists() and metadata.exists():
            record = json.loads(metadata.read_text())
            if sha256(cache.read_bytes()) == record.get('parquet_sha256') and all(
                published_before(file, cutoff) for file in record['files']
            ):
                return pd.read_parquet(cache), record
        records = []
        rows = []
        try:
            with ThreadPoolExecutor(max_workers=8) as pool:
                for valid, (messages, files) in zip(
                    valid_times, pool.map(lambda valid: fetch_hour(run, cutoff, valid), valid_times)
                ):
                    rows.append(decode_hour(messages, run, valid))
                    records.extend(files)
        except (requests.RequestException, GribInternalError) as exc:
            raise ValueError(f'Native HRRR feed could not supply a complete run. {exc}') from exc
        frame = pd.DataFrame(rows, index=index)
        frame['weather_available'] = 1.0
        frame['delivery_date'] = f'{day:%Y-%m-%d}'
        frame['forecast_run_utc'] = run.isoformat()
        frame['issued_at'] = cutoff.isoformat()
        record = {
            'source': SOURCE, 'delivery_date': f'{day:%Y-%m-%d}', 'run_utc': run.isoformat(),
            'issued_at': cutoff.isoformat(), 'available_hours': len(frame), 'expected_hours': len(index),
            'files': records, 'errors': [],
        }
        folder.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=folder, suffix='.parquet', delete=False) as temporary:
            temporary_path = Path(temporary.name)
        try:
            frame.to_parquet(temporary_path)
            record['parquet_sha256'] = sha256(temporary_path.read_bytes())
            temporary_path.replace(cache)
            with NamedTemporaryFile(mode='w', dir=folder, suffix='.json', delete=False) as temporary:
                json.dump(record, temporary, indent=2)
            Path(temporary.name).replace(metadata)
        finally:
            temporary_path.unlink(missing_ok=True)
        return frame, record


def weather_for_day(root, day):
    """Prefer the study's Zarr format, then try the same run in GRIB2."""
    frame = None
    grid_files = []
    try:
        points, grid_files = grid_points(WeatherCache(root))
        frame, record = day_weather(root, day, points)
        record = {**record, 'source': 'NOAA HRRR (University of Utah Zarr)'}
        if frame.weather_available.eq(1).all():
            return frame, record, grid_files
        errors = record['errors']
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        errors = [{'reason': str(exc)}]
        record = {'delivery_date': f'{day:%Y-%m-%d}', 'errors': errors}
    try:
        native, record_native = native_weather(root, day)
        return native, {**record_native, 'zarr_errors': errors}, []
    except (OSError, ValueError, KeyError, RuntimeError, ImportError) as exc:
        return frame, {**record, 'errors': [*errors, {'source': SOURCE, 'reason': str(exc)}]}, grid_files
