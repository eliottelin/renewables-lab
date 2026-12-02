"""User-authorized comparison of export capture price and signed net value.

Inputs are hourly MWh and $/MWh. These are hub-based illustrative benchmarks.
"""

import numpy as np
import pandas as pd

from src.caiso_pipeline import TZ, expected_index


def period_values(frame: pd.DataFrame, technology: str, expected_hours: int) -> dict:
    """Require full common coverage; guard zero/unstable energy denominators."""
    if technology not in {"solar", "wind"}:
        raise ValueError("Technology must be solar or wind")
    columns = [f"{technology}_mwh_export", f"{technology}_mwh_import",
               f"{technology}_mwh_signed", "lmp_usd_per_mwh"]
    values = frame[columns]
    available = np.isfinite(values).all(axis=1)
    result = {
        "technology": technology, "expected_hours": expected_hours,
        "available_hours": int(available.sum()), "coverage": float(available.sum() / expected_hours) if expected_hours else 0.0,
        "export_mwh": np.nan, "import_mwh": np.nan, "net_mwh": np.nan,
        "export_value_usd": np.nan, "net_value_usd": np.nan,
        "export_capture_price": np.nan, "net_value_per_net_mwh": np.nan,
        "difference_usd_per_mwh": np.nan, "status": "incomplete", "net_status": "incomplete",
    }
    if expected_hours <= 0 or len(frame) != expected_hours or not available.all():
        return result
    export, imports, signed, price = [values[column] for column in columns]
    if export.lt(0).any() or imports.lt(0).any():
        raise ValueError("Export and import magnitude must be nonnegative")
    if not np.allclose(export - imports, signed, atol=1e-8, rtol=1e-10):
        raise ValueError("Signed energy must equal export minus import")
    exported, imported, net = float(export.sum()), float(imports.sum()), float(signed.sum())
    export_value = float((export * price).sum())
    net_value = float((signed * price).sum())
    result.update(export_mwh=exported, import_mwh=imported, net_mwh=net,
                  export_value_usd=export_value, net_value_usd=net_value)
    result["status"] = "ok" if exported > 1e-6 else "zero_exports"
    if result["status"] == "ok":
        result["export_capture_price"] = export_value / exported
    # A positive net denominator can still be unstable when imports almost cancel exports.
    result["net_status"] = "nonpositive_net_exports" if net <= 1e-6 else "ok"
    if net > 1e-6 and net / (exported + imported) < 0.01:
        result["net_status"] = "near_cancellation"
    if result["net_status"] == "ok":
        result["net_value_per_net_mwh"] = net_value / net
    result["difference_usd_per_mwh"] = result["net_value_per_net_mwh"] - result["export_capture_price"]
    return result


def summarize_periods(hourly: pd.DataFrame, frequency="daily") -> pd.DataFrame:
    if frequency not in {"daily", "monthly"}:
        raise ValueError("Frequency must be daily or monthly")
    if hourly.index.tz is None or hourly.index.has_duplicates:
        raise ValueError("Require unique timezone-aware hourly index")
    if hourly.empty:
        raise ValueError("No hourly observations to summarize")
    utc = hourly.index.tz_convert("UTC")
    if not utc.equals(utc.floor("h")):
        raise ValueError("Require timestamps on the UTC hour grid")
    # Reveal a wholly missing interior day/month as well as missing individual rows.
    hourly = hourly.reindex(pd.date_range(utc.min(), utc.max(), freq="h"))
    local = hourly.index.tz_convert(TZ)
    keys = local.strftime("%Y-%m-%d" if frequency == "daily" else "%Y-%m")
    rows = []
    for key, frame in hourly.groupby(keys):
        start = pd.Timestamp(key)
        stop = start + (pd.DateOffset(days=1) if frequency == "daily" else pd.DateOffset(months=1))
        index = expected_index(start.strftime("%Y-%m-%d"), stop.strftime("%Y-%m-%d"), "h")
        # Reindexing also reveals partial periods and missing rows in external inputs.
        frame = frame.reindex(index)
        for technology in ["solar", "wind"]:
            rows.append({"period": key, **period_values(frame, technology, len(index))})
    return pd.DataFrame(rows)
