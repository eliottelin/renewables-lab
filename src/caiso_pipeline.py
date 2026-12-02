"""M1 acquisition, explicit timestamp parsing, and hourly alignment.

Raw bytes are cached unchanged. No capture prices or forecasting features here.
"""

from __future__ import annotations

import hashlib
import io
import json
import time
import zipfile
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pandas as pd
import requests

TZ = "America/Los_Angeles"
HUB = "TH_SP15_GEN-APND"
PIPELINE_VERSION = "m1-v2-export-and-signed"
OASIS_URL = "https://oasis.caiso.com/oasisapi/SingleZip"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def local_midnight(day: str) -> pd.Timestamp:
    """Calendar midnight, rather than a fixed 24 hours after the preceding day."""
    return pd.Timestamp(day).tz_localize(TZ)


def expected_index(start: str, end: str, freq: str) -> pd.DatetimeIndex:
    """UTC grid for a half-open range of Pacific calendar dates, including DST."""
    return pd.date_range(
        local_midnight(start).tz_convert("UTC"),
        local_midnight(end).tz_convert("UTC"),
        freq=freq, inclusive="left", name="interval_start_utc",
    )


class RawCache:
    """Bounded, paced HTTP requests with integrity-checked local caching."""

    def __init__(self, root: Path, *, offline=False, refresh=False):
        self.root = root
        self.offline = offline
        self.refresh = refresh
        self.session = requests.Session()
        self.last_request = {}

    def fetch(self, relative: str, url: str, params=None) -> bytes:
        path = self.root / relative
        metadata_path = path.with_suffix(path.suffix + ".json")
        if path.exists() and metadata_path.exists() and not self.refresh:
            body = path.read_bytes()
            metadata = json.loads(metadata_path.read_text())
            if metadata["sha256"] != sha256(body):
                raise ValueError(f"Cached file checksum mismatch: {path}")
            if metadata["request_url"] != url or metadata["params"] != (params or {}):
                raise ValueError(f"Cached request mismatch: {path}")
            return body
        if self.offline:
            raise FileNotFoundError(f"Not cached: {path}")

        host = "oasis" if "oasis.caiso.com" in url else "outlook"
        minimum_gap = 5.0 if host == "oasis" else 0.25
        for attempt in range(3):
            delay = self.last_request.get(host, 0) + minimum_gap - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            self.last_request[host] = time.monotonic()
            try:
                response = self.session.get(url, params=params, timeout=(10, 45))
                if response.status_code == 429 or response.status_code >= 500:
                    if attempt == 2:
                        response.raise_for_status()
                    retry_after = response.headers.get("Retry-After", "0")
                    try:
                        wait = max(5 * 2**attempt, float(retry_after))
                    except ValueError:
                        # Date-form Retry-After is deliberately not guessed.
                        raise RuntimeError("Non-numeric Retry-After; retry this run later")
                    if wait > 60:
                        raise RuntimeError(f"Server requests {wait}s delay; retry later")
                    time.sleep(wait)
                    continue
                response.raise_for_status()
                body = response.content
                if host == "oasis" and not zipfile.is_zipfile(io.BytesIO(body)):
                    raise ValueError("OASIS returned a non-ZIP response")
                if host == "outlook" and not body.lstrip(b"\xef\xbb\xbf").startswith(b"Time,"):
                    raise ValueError("Outlook response is not a fuel-source CSV")
                path.parent.mkdir(parents=True, exist_ok=True)
                # Atomic replacement avoids treating an interrupted write as a cache hit.
                temporary = path.with_suffix(path.suffix + ".part")
                temporary.write_bytes(body)
                temporary.replace(path)
                metadata = {
                    "request_url": url, "params": params or {}, "resolved_url": response.url,
                    "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
                    "status": response.status_code, "sha256": sha256(body), "bytes": len(body),
                    "etag": response.headers.get("ETag"),
                    "last_modified": response.headers.get("Last-Modified"),
                    "original_publication_vintage": "not available",
                }
                metadata_path.write_text(json.dumps(metadata, indent=2) + "\n")
                return body
            except (requests.ConnectionError, requests.Timeout):
                if attempt == 2:
                    raise
                time.sleep(5 * 2**attempt)
        raise RuntimeError("HTTP retries exhausted")


def parse_fuel(body: bytes, day: str) -> tuple[pd.DataFrame, dict]:
    """Use unambiguous wall times only; do not invent DST offsets or observations."""
    raw = pd.read_csv(io.BytesIO(body))
    required = {"Time", "Solar", "Wind"}
    if not required.issubset(raw.columns):
        raise ValueError(f"Missing fuel columns: {required - set(raw.columns)}")
    valid_time = raw["Time"].notna()
    nonempty = raw.drop(columns="Time").notna().any(axis=1)
    frame = raw.loc[valid_time & nonempty].copy()
    # Some source files have a trailing midnight sentinel for the following day.
    terminal_midnight = bool(len(frame) > 1 and frame.iloc[-1]["Time"] == "00:00")
    if terminal_midnight:
        frame = frame.iloc[:-1].copy()
    wall = pd.DatetimeIndex(pd.to_datetime(day + " " + frame["Time"], format="%Y-%m-%d %H:%M"))
    # Ambiguous fall-back labels and non-existent spring labels become NaT.
    localized = wall.tz_localize(TZ, ambiguous="NaT", nonexistent="NaT")
    ambiguous_count = int(localized.isna().sum())
    frame["interval_start_utc"] = localized.tz_convert("UTC")
    frame = frame.loc[frame["interval_start_utc"].notna()]
    for column in ["Solar", "Wind"]:
        frame[column] = pd.to_numeric(frame[column], errors="raise")
    if frame["interval_start_utc"].duplicated().any():
        raise ValueError(f"Duplicate unambiguous fuel timestamps on {day}")
    index = pd.DatetimeIndex(frame["interval_start_utc"])
    next_day = (pd.Timestamp(day) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    if not index.isin(expected_index(day, next_day, "5min")).all():
        raise ValueError(f"Off-grid/out-of-range fuel timestamps on {day}")
    result = frame.set_index("interval_start_utc")[["Solar", "Wind"]].sort_index()
    return result, {
        "day": day, "source_rows": len(raw), "retained_rows": len(result),
        "empty_or_missing_time_rows": int((~(valid_time & nonempty)).sum()),
        "ambiguous_or_nonexistent_rows": ambiguous_count,
        "terminal_midnight_removed": terminal_midnight,
    }


def parse_prices(body: bytes, start: str, end: str) -> pd.DataFrame:
    """Preserve OASIS UTC endpoints; reject duplicate component observations."""
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        names = archive.namelist()
        if any(name.lower().endswith(".xml") for name in names):
            message = archive.read(names[0]).decode(errors="replace")[:500]
            raise ValueError(f"OASIS error/no-data archive: {message}")
        csvs = [pd.read_csv(archive.open(name)) for name in names if name.lower().endswith(".csv")]
    if not csvs:
        raise ValueError("No CSV in OASIS archive")
    frame = pd.concat(csvs, ignore_index=True)
    required = {"INTERVALSTARTTIME_GMT", "INTERVALENDTIME_GMT", "NODE", "MARKET_RUN_ID", "LMP_TYPE", "MW"}
    if not required.issubset(frame.columns):
        raise ValueError(f"Missing price columns: {required - set(frame.columns)}")
    if not frame["NODE"].eq(HUB).all() or not frame["MARKET_RUN_ID"].eq("DAM").all():
        raise ValueError("Unexpected hub or market in price archive")
    frame["interval_start_utc"] = pd.to_datetime(frame["INTERVALSTARTTIME_GMT"], utc=True)
    ends = pd.to_datetime(frame["INTERVALENDTIME_GMT"], utc=True)
    if not (ends - frame["interval_start_utc"]).eq(pd.Timedelta(hours=1)).all():
        raise ValueError("Price interval is not exactly one hour")
    if not frame["interval_start_utc"].isin(expected_index(start, end, "h")).all():
        raise ValueError("Off-grid/out-of-range price timestamp")
    if frame.duplicated(["interval_start_utc", "LMP_TYPE"]).any():
        raise ValueError("Duplicate price component observations")
    # Raw OASIS confusingly calls this MW, but PRC_LMP values are prices in $/MWh.
    frame["MW"] = pd.to_numeric(frame["MW"], errors="raise")
    result = frame.pivot(index="interval_start_utc", columns="LMP_TYPE", values="MW")
    result = result.rename(columns={"LMP": "lmp_usd_per_mwh", "MCE": "energy_price", "MCC": "congestion_price", "MCL": "loss_price", "MGHG": "ghg_price"})
    if "lmp_usd_per_mwh" not in result:
        raise ValueError("No total LMP component in archive")
    return result.sort_index().rename_axis(columns=None)


def align_hourly(fuel: pd.DataFrame, prices: pd.DataFrame, start: str, end: str) -> pd.DataFrame:
    """Integrate 12 five-minute MW averages per hour, without filling missing energy."""
    fine_index = expected_index(start, end, "5min")
    if fuel.index.tz is None or prices.index.tz is None:
        raise ValueError("Inputs must have timezone-aware timestamps")
    if fuel.index.has_duplicates or prices.index.has_duplicates:
        raise ValueError("Duplicate timestamps cannot be aligned safely")
    if not fuel.index.isin(fine_index).all() or not prices.index.isin(expected_index(start, end, "h")).all():
        raise ValueError("Input timestamps outside the requested grid")
    fine = fuel.reindex(fine_index)
    result = pd.DataFrame(index=expected_index(start, end, "h"))
    result["interval_start_local"] = result.index.tz_convert(TZ)
    for source, label in [("Solar", "solar"), ("Wind", "wind")]:
        values = fine[source]
        values = values.where(np.isfinite(values))
        result[f"{label}_observations"] = values.resample("h").count()
        complete = result[f"{label}_observations"].eq(12)
        result[f"{label}_complete"] = complete
        result[f"{label}_negative_intervals"] = values.lt(0).resample("h").sum()
        # min_count=12 ensures an incomplete hour remains NaN, never a false zero.
        result[f"{label}_mwh_signed"] = (values / 12).resample("h").sum(min_count=12)
        # Split at the source interval, before hourly netting. Raw values stay signed.
        result[f"{label}_mwh_export"] = (values.clip(lower=0) / 12).resample("h").sum(min_count=12)
        result[f"{label}_mwh_import"] = (-values.clip(upper=0) / 12).resample("h").sum(min_count=12)
        result[f"{label}_mwh"] = result[f"{label}_mwh_export"]
        result[f"{label}_zero_output"] = result[f"{label}_mwh"].eq(0) & complete
    result = result.join(prices)
    result["price_available"] = np.isfinite(result["lmp_usd_per_mwh"])
    result.loc[~result["price_available"], "lmp_usd_per_mwh"] = np.nan
    result["negative_price"] = result["lmp_usd_per_mwh"].lt(0)
    # Diagnostic threshold, not an automatic exclusion or economic claim.
    result["price_outlier_review"] = result["lmp_usd_per_mwh"].abs().gt(1000)
    components = ["energy_price", "congestion_price", "loss_price"]
    if set(components).issubset(result):
        result["price_component_residual"] = result["lmp_usd_per_mwh"] - result[components].sum(axis=1, min_count=3)
    for label in ["solar", "wind"]:
        result[f"{label}_usable"] = result[f"{label}_mwh"].notna() & result["price_available"]
    return result


def run_pipeline(root: Path, start="2025-06-01", end="2025-07-01", *, offline=False, refresh=False) -> dict:
    if pd.Timestamp(start) >= pd.Timestamp(end):
        raise ValueError("End must be after start (end is exclusive)")
    cache = RawCache(root / "data/raw/caiso", offline=offline, refresh=refresh)
    fuel_frames, price_frames, fuel_details, errors, raw_files = [], [], [], [], []
    days = pd.date_range(start, end, freq="D", inclusive="left")
    for number, day in enumerate(days, 1):
        date = day.strftime("%Y-%m-%d")
        relative = f"fuel/{date}.csv"
        try:
            body = cache.fetch(relative, f"https://www.caiso.com/outlook/history/{day:%Y%m%d}/fuelsource.csv")
            frame, detail = parse_fuel(body, date)
            fuel_frames.append(frame)
            fuel_details.append(detail)
            raw_files.append({"path": relative, "sha256": sha256(body)})
        except (requests.RequestException, ValueError, RuntimeError, FileNotFoundError, KeyError) as exc:
            errors.append({"source": "fuel", "start": date, "error": str(exc)})
        if number % 10 == 0 or number == len(days):
            print(f"Fuel files processed: {number}/{len(days)}; errors: {len(errors)}", flush=True)

    # Smaller than OASIS's maximum date range; each request selects one node.
    cursor = pd.Timestamp(start)
    while cursor < pd.Timestamp(end):
        stop = min(cursor + pd.Timedelta(days=14), pd.Timestamp(end))
        first, last = cursor.strftime("%Y-%m-%d"), stop.strftime("%Y-%m-%d")
        relative = f"prices/{first}_{last}_sp15.zip"
        params = {
            "resultformat": 6, "queryname": "PRC_LMP", "version": 12,
            "market_run_id": "DAM", "node": HUB,
            "startdatetime": local_midnight(first).tz_convert("UTC").strftime("%Y%m%dT%H:%M-0000"),
            "enddatetime": local_midnight(last).tz_convert("UTC").strftime("%Y%m%dT%H:%M-0000"),
        }
        try:
            body = cache.fetch(relative, OASIS_URL, params)
            price_frames.append(parse_prices(body, first, last))
            raw_files.append({"path": relative, "sha256": sha256(body)})
        except (requests.RequestException, ValueError, RuntimeError, FileNotFoundError, KeyError, zipfile.BadZipFile) as exc:
            errors.append({"source": "prices", "start": first, "end": last, "error": str(exc)})
        print(f"Price window processed: {first} to {last}; errors: {len(errors)}", flush=True)
        cursor = stop

    empty_index = pd.DatetimeIndex([], tz="UTC", name="interval_start_utc")
    fuel = pd.concat(fuel_frames) if fuel_frames else pd.DataFrame(columns=["Solar", "Wind"], index=empty_index, dtype=float)
    prices = pd.concat(price_frames) if price_frames else pd.DataFrame(columns=["lmp_usd_per_mwh"], index=empty_index, dtype=float)
    hourly = align_hourly(fuel, prices, start, end)
    run_id = f"{start}_{end}"
    output = root / "data/processed" / run_id
    output.mkdir(parents=True, exist_ok=True)
    hourly.to_parquet(output / "hourly.parquet")
    incomplete = ~(hourly.solar_complete & hourly.wind_complete & hourly.price_available)
    review = incomplete | hourly.solar_negative_intervals.gt(0) | hourly.wind_negative_intervals.gt(0) | hourly.negative_price | hourly.price_outlier_review
    hourly.loc[review].to_csv(output / "review_hours.csv")
    monthly = hourly.groupby(hourly.interval_start_local.dt.strftime("%Y-%m")).agg(
        expected_hours=("price_available", "size"), price_hours=("price_available", "sum"),
        solar_complete_hours=("solar_complete", "sum"), wind_complete_hours=("wind_complete", "sum"),
        solar_usable_hours=("solar_usable", "sum"), wind_usable_hours=("wind_usable", "sum"),
    )
    summary = {
        "range_start_inclusive": start, "range_end_exclusive": end,
        "expected_hours": len(hourly), "source_errors": errors,
        "complete_solar_hours": int(hourly.solar_complete.sum()),
        "complete_wind_hours": int(hourly.wind_complete.sum()),
        "missing_price_hours": int((~hourly.price_available).sum()),
        "solar_negative_intervals": int(hourly.solar_negative_intervals.sum()),
        "wind_negative_intervals": int(hourly.wind_negative_intervals.sum()),
        "solar_usable_hours": int(hourly.solar_usable.sum()),
        "wind_usable_hours": int(hourly.wind_usable.sum()),
        "solar_zero_output_hours": int(hourly.solar_zero_output.sum()),
        "wind_zero_output_hours": int(hourly.wind_zero_output.sum()),
        "negative_price_hours": int(hourly.negative_price.sum()),
        "price_outlier_review_hours": int(hourly.price_outlier_review.sum()),
        "price_min": float(hourly.lmp_usd_per_mwh.min()) if hourly.price_available.any() else None,
        "price_max": float(hourly.lmp_usd_per_mwh.max()) if hourly.price_available.any() else None,
        "component_residual_max_abs": float(hourly.price_component_residual.abs().max()) if "price_component_residual" in hourly and hourly.price_component_residual.notna().any() else None,
        "fuel_days": fuel_details, "monthly_coverage": monthly.reset_index().to_dict("records"),
    }
    for column, label in [("Solar", "solar"), ("Wind", "wind")]:
        observed = fuel[column].where(np.isfinite(fuel[column])).dropna()
        summary[f"{label}_observed_intervals"] = len(observed)
        summary[f"{label}_negative_mwh_observed"] = float(observed[observed.lt(0)].sum() / 12) if len(observed) else None
        summary[f"{label}_positive_mwh_observed"] = float(observed[observed.gt(0)].sum() / 12) if len(observed) else None
        summary[f"{label}_negative_mw_min"] = float(observed.min()) if observed.lt(0).any() else None
        negative = observed[observed.lt(0)]
        summary[f"{label}_negative_intervals_by_local_hour"] = negative.groupby(negative.index.tz_convert(TZ).hour).size().to_dict()
    processing_hash = sha256(Path(__file__).read_bytes())
    software = {name: version(name) for name in ["pandas", "numpy", "requests", "pyarrow"]}
    identity = {"pipeline_version": PIPELINE_VERSION, "code_sha256": processing_hash, "software": software, "start": start, "end": end, "raw_files": raw_files}
    dataset_id = sha256(json.dumps(identity, sort_keys=True).encode())[:16]
    manifest = {**identity, "dataset_id": dataset_id, "created_at_utc": datetime.now(timezone.utc).isoformat(),
                "negative_generation_policy": "headline export=max(MW,0) per five-minute interval; import=max(-MW,0); signed retained for net-value sensitivity; prices remain signed",
                "timestamp_convention": "fuel Time treated as interval start; not independently source-certified",
                "hourly_parquet_sha256": sha256((output / "hourly.parquet").read_bytes()),
                "raw_metadata": "Each raw file has a .json sidecar with retrieval UTC, URL, SHA256, headers, bytes and missing-vintage notice."}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    reports = root / "reports"
    reports.mkdir(exist_ok=True)
    (reports / f"m1_{run_id}.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    lines = [
        f"# M1 data-quality report: {start} to {end} (exclusive)", "",
        f"Dataset ID: `{dataset_id}`. Expected hours: **{len(hourly)}**.", "",
        "Illustrative CAISO-wide generation / SP15 day-ahead benchmark; not project revenue.", "",
        "| Check | Result |", "|---|---:|",
    ]
    for key in ["complete_solar_hours", "complete_wind_hours", "missing_price_hours", "solar_negative_intervals", "wind_negative_intervals", "solar_negative_mwh_observed", "solar_positive_mwh_observed", "solar_negative_mw_min", "solar_usable_hours", "wind_usable_hours", "solar_zero_output_hours", "wind_zero_output_hours", "negative_price_hours", "price_outlier_review_hours", "price_min", "price_max", "component_residual_max_abs"]:
        lines.append(f"| {key} | {summary[key]} |")
    lines += ["", "## Monthly coverage", "", "```text", monthly.to_string(), "```", "",
              "## Limitations and review", "",
              "- Raw signed MW and signed MWh are preserved. Headline export weights sum max(MW,0)/12; import magnitudes sum max(-MW,0)/12. The split is a definition, not a correction of source values.",
              "- Export minus import equals signed energy. No negative-containing hour is discarded solely for its sign. Capture-price comparison is produced separately by scripts/compare_values.py.",
              "- Missing/nonfinite observations never become zero. Only 12 valid five-minute observations yield an hourly total.",
              "- Ambiguous fall-back source labels are quarantined; both candidate UTC hours remain unavailable. Empty spring placeholders are discarded.",
              "- Fuel timestamps follow an explicitly provisional interval-start interpretation; compare source boundary evidence before final analysis.",
              "- Prices above $1,000/MWh in absolute value are flagged for review, not removed. Negative prices are retained.",
              "- Current source definitions may differ from historical coverage. Original publication vintages are unavailable; these are not issuance-time forecasting features.",
              "- No generation field is added to a hybrid, battery, imports, or renewables aggregate. No project revenue, model, or capture-price result is calculated.",
              f"- Source/retrieval/parser errors: **{len(errors)}** (details below). Missing raw inputs remain represented as missing output.",
              "", "## Source errors", "", "```json", json.dumps(errors, indent=2), "```", "",
              "## Fuel parsing exceptions", "", "```json",
              json.dumps([d for d in fuel_details if d["ambiguous_or_nonexistent_rows"] or d["empty_or_missing_time_rows"] or d["terminal_midnight_removed"]], indent=2), "```", "",
              f"Hourly data and review rows: `data/processed/{run_id}/`. Raw provenance: `data/raw/caiso/`. Method: `docs/DATA_METHOD.md`."]
    (reports / f"m1_{run_id}.md").write_text("\n".join(lines) + "\n")
    print(f"Dataset {dataset_id}: {len(hourly)} hours; report reports/m1_{run_id}.md", flush=True)
    return summary
