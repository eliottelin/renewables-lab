"""Capture and audit CAISO forecast inputs against the next-day issuance cutoff."""

from datetime import date, datetime, timedelta, timezone
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

import numpy as np
import pandas as pd
import requests

from src.caiso_pipeline import OASIS_URL, RawCache, expected_index, local_midnight, sha256
from src.forecasting import issuance_and_cutoff

DEMAND_ITEMS = {"2DA": "SYS_FCST_2DA_MW", "DAM": "SYS_FCST_DA_MW"}
HUBS = ("NP15", "SP15", "ZP26")
DEMAND_AREA = "CA ISO-TAC"


def read_forecast_zip(body: bytes) -> pd.DataFrame:
    with ZipFile(BytesIO(body)) as archive:
        names = archive.namelist()
        csvs = [name for name in names if name.lower().endswith(".csv")]
        if len(csvs) != 1 or any(name.lower().endswith(".xml") for name in names):
            raise ValueError("OASIS did not return a single forecast CSV.")
        return pd.read_csv(archive.open(csvs[0]))


def hour_values(frame: pd.DataFrame, index: pd.DatetimeIndex) -> pd.DataFrame:
    starts = pd.to_datetime(frame["INTERVALSTARTTIME_GMT"], utc=True)
    ends = pd.to_datetime(frame["INTERVALENDTIME_GMT"], utc=True)
    values = pd.to_numeric(frame["MW"], errors="raise")
    if frame.empty or not starts.isin(index).all() or not (ends - starts).eq(pd.Timedelta(hours=1)).all():
        raise ValueError("Forecast rows must cover valid one-hour Pacific delivery intervals.")
    if not np.isfinite(values).all() or values.lt(0).any():
        raise ValueError("Demand, wind and solar forecasts must be finite, nonnegative MW.")
    return frame.assign(interval_start_utc=starts, MW=values)


def hourly_net_load(demand_zip: bytes, renewables_zip: bytes, day: date, demand_market: str) -> pd.DataFrame:
    """Build a CAISO-scope net-load proxy from two reports on the same UTC grid."""
    index = expected_index(day.isoformat(), (day + timedelta(days=1)).isoformat(), "h")
    load = read_forecast_zip(demand_zip)
    demand = load.loc[
        load.TAC_AREA_NAME.eq(DEMAND_AREA) & load.MARKET_RUN_ID.eq(demand_market)
        & load.XML_DATA_ITEM.eq(DEMAND_ITEMS[demand_market])
    ]
    demand = hour_values(demand, index).set_index("interval_start_utc", verify_integrity=True).MW

    clean = read_forecast_zip(renewables_zip)
    renewables = clean.loc[
        clean.MARKET_RUN_ID.eq("DAM") & clean.XML_DATA_ITEM.eq("RENEW_FCST_DA_MW")
        & clean.TRADING_HUB.isin(HUBS) & clean.RENEWABLE_TYPE.isin(("Solar", "Wind"))
    ]
    by_hub = hour_values(renewables, index).pivot(
        index="interval_start_utc", columns=["RENEWABLE_TYPE", "TRADING_HUB"], values="MW",
    )
    required = pd.MultiIndex.from_product([("Solar", "Wind"), HUBS], names=by_hub.columns.names)
    by_hub = by_hub.reindex(index=index, columns=required)
    demand = demand.reindex(index)
    if demand.isna().any() or by_hub.isna().to_numpy().any():
        raise ValueError("Demand and both renewable forecasts need every hour in the three CAISO hubs.")
    solar = by_hub["Solar"].sum(axis=1)
    wind = by_hub["Wind"].sum(axis=1)
    return pd.DataFrame({
        "demand_forecast_mw": demand, "solar_forecast_mw": solar, "wind_forecast_mw": wind,
        "net_load_forecast_mw": demand - solar - wind,
    }, index=index)


def cutoff_status(day: date, sources: list[dict]) -> str:
    """A receipt before cutoff proves availability. A later archive download cannot."""
    cutoff, _ = issuance_and_cutoff(day)
    if len(sources) != 2:
        return "unverified_at_cutoff"
    for source in sources:
        recorded = source.get("retrieved_at_utc")
        if not isinstance(recorded, str):
            return "unverified_at_cutoff"
        try:
            receipt = pd.Timestamp(recorded)
        except ValueError:
            return "unverified_at_cutoff"
        if receipt.tzinfo is None or receipt > cutoff:
            return "unverified_at_cutoff"
    return "eligible"


def audit_capture(root: Path, cache: RawCache, day: date, demand_market: str, capture: str) -> dict:
    subpath = Path("net_load") / day.isoformat() / demand_market / capture
    output = root / "data/processed/net_load_audit" / day.isoformat() / demand_market / capture
    tomorrow = day + timedelta(days=1)
    index = expected_index(day.isoformat(), tomorrow.isoformat(), "h")
    cutoff, _ = issuance_and_cutoff(day)
    params = {
        "resultformat": 6, "version": 1,
        "startdatetime": local_midnight(day.isoformat()).tz_convert("UTC").strftime("%Y%m%dT%H:%M-0000"),
        "enddatetime": local_midnight(tomorrow.isoformat()).tz_convert("UTC").strftime("%Y%m%dT%H:%M-0000"),
    }
    archives: dict[str, bytes] = {}
    sources = []
    errors = []
    for report, market in (("SLD_FCST", demand_market), ("SLD_REN_FCST", "DAM")):
        relative = subpath / f"{report}.zip"
        try:
            archives[report] = cache.fetch(relative.as_posix(), OASIS_URL, dict(params, queryname=report, market_run_id=market))
            metadata = json.loads((cache.root / relative.with_suffix(".zip.json")).read_text())
        except (OSError, ValueError, KeyError, requests.RequestException, RuntimeError) as exc:
            errors.append(f"{report}: {exc}")
        else:
            sources.append({"report": report, "file": str((cache.root / relative).relative_to(root)), **metadata})

    hourly = None
    if not errors:
        try:
            hourly = hourly_net_load(archives["SLD_FCST"], archives["SLD_REN_FCST"], day, demand_market)
        except (BadZipFile, ValueError, KeyError) as exc:
            errors.append(str(exc))
    status = cutoff_status(day, sources) if hourly is not None else "unavailable"
    manifest = {
        "delivery_date": day.isoformat(), "demand_market": demand_market, "cutoff": cutoff.isoformat(),
        "capture": capture, "expected_hours": len(index), "matched_hours": len(hourly) if hourly is not None else 0,
        "status": status, "demand_area": DEMAND_AREA, "renewable_hubs": list(HUBS),
        "sources": sources, "errors": errors, "hourly_file": None, "hourly_sha256": None,
    }

    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as temporary:
        stage = Path(temporary)
        if hourly is not None:
            hourly = hourly.assign(eligible_at_cutoff=status == "eligible")
            file = stage / "hourly.parquet"
            hourly.to_parquet(file)
            manifest["hourly_file"] = str((output / file.name).relative_to(root))
            manifest["hourly_sha256"] = sha256(file.read_bytes())
            file.replace(output / file.name)
        manifest_file = stage / "audit.json"
        manifest_file.write_text(json.dumps(manifest, indent=2) + "\n")
        manifest_file.replace(output / manifest_file.name)
    return manifest


def audit_dates(root: Path, days: list[date], demand_market: str, *, offline: bool = False) -> list[dict]:
    """Save independent captures and replay them without changing receipt timestamps."""
    if demand_market not in DEMAND_ITEMS:
        raise ValueError("Demand market must be 2DA or DAM.")
    cache = RawCache(root / "data/raw/caiso", offline=offline)
    results = []
    for day in days:
        if offline:
            folder = cache.root / "net_load" / day.isoformat() / demand_market
            captures = sorted(path.name for path in folder.glob("*Z") if path.is_dir())
            if not captures:
                raise FileNotFoundError(f"No cached {demand_market} forecast samples for {day}.")
        else:
            captures = [datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")]
        results.extend(audit_capture(root, cache, day, demand_market, capture) for capture in captures)
    return results
