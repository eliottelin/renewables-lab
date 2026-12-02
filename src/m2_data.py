"""M2 supplementary load and hub-price data. Never modifies M1 source files."""

import io
import json
from pathlib import Path
import zipfile

import numpy as np
import pandas as pd
import requests

from src.caiso_pipeline import RawCache, TZ, OASIS_URL, expected_index, local_midnight, sha256

HUBS = {"TH_NP15_GEN-APND": "NP15", "TH_ZP26_GEN-APND": "ZP26"}
START, END = "2025-01-01", "2026-01-01"


def parse_demand(body: bytes, day: str) -> tuple[pd.Series, dict]:
    raw = pd.read_csv(io.BytesIO(body))
    if not {"Time", "Current demand"}.issubset(raw):
        raise ValueError("Demand CSV lacks Time / Current demand")
    keep = raw.Time.notna() & raw["Current demand"].notna()
    frame = raw.loc[keep, ["Time", "Current demand"]].copy()
    if len(frame) > 1 and frame.iloc[-1].Time == "00:00":
        frame = frame.iloc[:-1]
    wall = pd.DatetimeIndex(pd.to_datetime(day + " " + frame.Time, format="%Y-%m-%d %H:%M"))
    identified = wall.tz_localize(TZ, ambiguous="NaT", nonexistent="NaT").tz_convert("UTC")
    frame["utc"] = identified
    ambiguous = int(identified.isna().sum())
    frame = frame.loc[frame.utc.notna()]
    frame["Current demand"] = pd.to_numeric(frame["Current demand"], errors="raise")
    series = frame.set_index("utc")["Current demand"].sort_index()
    next_day = (pd.Timestamp(day) + pd.DateOffset(days=1)).strftime("%Y-%m-%d")
    if series.index.has_duplicates or not series.index.isin(expected_index(day, next_day, "5min")).all():
        raise ValueError("Duplicate or off-grid load readings")
    return series.where(np.isfinite(series)), {
        "day": day, "source_rows": len(raw), "empty_rows": int((~keep).sum()),
        "unidentified_time_rows": ambiguous, "retained_rows": len(series),
    }


def parse_other_hubs(body: bytes, start: str, end: str) -> pd.DataFrame:
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        names = archive.namelist()
        if any(name.endswith(".xml") for name in names):
            raise ValueError("OASIS error/no-data XML archive")
        frames = [pd.read_csv(archive.open(name)) for name in names if name.endswith(".csv")]
    if not frames:
        raise ValueError("No price CSV in archive")
    raw = pd.concat(frames, ignore_index=True)
    columns = {"NODE", "MARKET_RUN_ID", "LMP_TYPE", "MW", "INTERVALSTARTTIME_GMT", "INTERVALENDTIME_GMT"}
    if not columns.issubset(raw):
        raise ValueError("Missing OASIS price fields")
    if not raw.NODE.isin(HUBS).all() or not raw.MARKET_RUN_ID.eq("DAM").all():
        raise ValueError("Unexpected node or market")
    frame = raw.loc[raw.LMP_TYPE.eq("LMP")].copy()
    frame["utc"] = pd.to_datetime(frame.INTERVALSTARTTIME_GMT, utc=True)
    ends = pd.to_datetime(frame.INTERVALENDTIME_GMT, utc=True)
    if not (ends - frame.utc).eq(pd.Timedelta(hours=1)).all():
        raise ValueError("Non-hourly price intervals")
    if frame.duplicated(["utc", "NODE"]).any() or not frame.utc.isin(expected_index(start, end, "h")).all():
        raise ValueError("Duplicate or off-grid hub prices")
    frame["MW"] = pd.to_numeric(frame.MW, errors="raise")
    result = frame.pivot(index="utc", columns="NODE", values="MW")
    if not set(HUBS).issubset(result.columns):
        raise ValueError("Requested hub absent from response")
    return result.rename(columns=HUBS).rename_axis(columns=None)


def acquire_m2(root: Path, *, offline=False) -> dict:
    cache = RawCache(root / "data/raw/caiso", offline=offline)
    load_frames, price_frames, details, sources, errors = [], [], [], [], []
    days = pd.date_range(START, END, inclusive="left")
    for number, day in enumerate(days, 1):
        date = day.strftime("%Y-%m-%d")
        relative = f"demand/{date}.csv"
        try:
            body = cache.fetch(relative, f"https://www.caiso.com/outlook/history/{day:%Y%m%d}/demand.csv")
            series, detail = parse_demand(body, date)
            load_frames.append(series)
            details.append(detail)
            sources.append({"path": relative, "sha256": sha256(body)})
        except (requests.RequestException, ValueError, KeyError, RuntimeError, FileNotFoundError) as exc:
            errors.append({"source": "load", "date": date, "error": str(exc)})
        if number % 30 == 0 or number == len(days):
            print(f"Demand files: {number}/{len(days)}; errors: {len(errors)}", flush=True)
    cursor = pd.Timestamp(START)
    while cursor < pd.Timestamp(END):
        stop = min(cursor + pd.DateOffset(days=14), pd.Timestamp(END))
        first, last = cursor.strftime("%Y-%m-%d"), stop.strftime("%Y-%m-%d")
        relative = f"other_hubs/{first}_{last}_np15_zp26.zip"
        params = {"resultformat": 6, "queryname": "PRC_LMP", "version": 12, "market_run_id": "DAM",
                  "node": ",".join(HUBS),
                  "startdatetime": local_midnight(first).tz_convert("UTC").strftime("%Y%m%dT%H:%M-0000"),
                  "enddatetime": local_midnight(last).tz_convert("UTC").strftime("%Y%m%dT%H:%M-0000")}
        try:
            body = cache.fetch(relative, OASIS_URL, params)
            price_frames.append(parse_other_hubs(body, first, last))
            sources.append({"path": relative, "sha256": sha256(body)})
        except (requests.RequestException, ValueError, KeyError, RuntimeError, FileNotFoundError, zipfile.BadZipFile) as exc:
            errors.append({"source": "other hubs", "start": first, "end": last, "error": str(exc)})
        print(f"Hub-price window: {first} to {last}; errors: {len(errors)}", flush=True)
        cursor = stop
    hourly = pd.DataFrame(index=expected_index(START, END, "h"))
    fine_index = expected_index(START, END, "5min")
    fine = pd.concat(load_frames).reindex(fine_index) if load_frames else pd.Series(index=fine_index, dtype=float)
    if fine.index.has_duplicates:
        raise ValueError("Load timestamps overlap across files")
    hourly["load_observations"] = fine.resample("h").count()
    hourly["load_mw"] = fine.resample("h").mean().where(hourly.load_observations.eq(12))
    if price_frames:
        hourly = hourly.join(pd.concat(price_frames))
    for hub in ["NP15", "ZP26"]:
        if hub not in hourly:
            hourly[hub] = np.nan
        hourly[hub] = hourly[hub].where(np.isfinite(hourly[hub]))
    output = root / "data/processed/m2_2025"
    output.mkdir(parents=True, exist_ok=True)
    hourly.to_parquet(output / "inputs.parquet")
    identity = {"source_files": sources, "code_sha256": sha256(Path(__file__).read_bytes()),
                "start": START, "end": END, "timezone": TZ, "load_unit": "MW (mean of 12 five-minute averages)", "price_unit": "$/MWh"}
    manifest = {**identity, "dataset_id": sha256(json.dumps(identity, sort_keys=True).encode())[:16],
                "output_sha256": sha256((output / "inputs.parquet").read_bytes()), "source_errors": errors,
                "load_parse_details": details, "load_hours": int(hourly.load_mw.notna().sum()),
                "NP15_hours": int(hourly.NP15.notna().sum()), "ZP26_hours": int(hourly.ZP26.notna().sum()),
                "interval_convention": "provisional fuel-style interval starts; ambiguous load times quarantined",
                "publication_vintages": "not available"}
    (output / "inputs_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print("M2 inputs:", {k: manifest[k] for k in ["dataset_id", "load_hours", "NP15_hours", "ZP26_hours"]}, flush=True)
    return manifest
