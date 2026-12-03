"""Read a public example or the validated market cache and print capture-price JSON."""

import argparse
from datetime import date
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from src.caiso_pipeline import expected_index, sha256
from src.dashboard_data import market_history, source_paths
from src.m2_analysis import add_benchmark, load_built
from src.market_value import period_values


ROOT = Path(__file__).resolve().parents[2]
HUBS = ("SP15", "NP15", "ZP26")


def public_example() -> dict:
    path = ROOT / "reports/m4/hourly_example.csv"
    frame = pd.read_csv(path)
    prices = frame["lmp_usd_per_mwh"]
    exports = frame["solar_export_mwh"]
    if (
        frame.hour_pt.tolist() != list(range(24))
        or not np.isfinite(frame[["lmp_usd_per_mwh", "solar_export_mwh"]]).all().all()
        or exports.lt(0).any()
        or exports.sum() <= 0
    ):
        raise ValueError("The bundled example needs a complete 24-hour price and export profile.")
    result = add_benchmark({
        "expected_hours": 24, "available_hours": 24, "coverage": 1.0,
        "export_mwh": float(exports.sum()), "export_capture_price": float((prices * exports).sum() / exports.sum()),
        "status": "ok",
    }, prices, np.ones(len(prices)))
    return {
        "start_pt": "2026-11-30", "end_pt_exclusive": "2026-12-01", "hub": "SP15", "technology": "solar",
        "data_basis": "CAISO-wide solar export profile and SP15 day-ahead market prices",
        "sources": [{"file": str(path.relative_to(ROOT)), "sha256": sha256(path.read_bytes())}],
        **result,
    }


def cached_period(start: date, end: date, hub: str, technology: str) -> dict:
    if end <= start:
        raise ValueError("End date must follow the start date. The end date is exclusive.")
    base, _, manifest = load_built(ROOT)
    index = expected_index(start.isoformat(), end.isoformat(), "h")
    frame = market_history(ROOT, base).reindex(index)
    frame["lmp_usd_per_mwh"] = frame[hub]
    result = add_benchmark(period_values(frame, technology, len(index)), frame[hub], np.ones(len(index)))
    return {
        "start_pt": start.isoformat(), "end_pt_exclusive": end.isoformat(), "hub": hub,
        "data_basis": "CAISO-wide generation profile and hub day-ahead market prices",
        "market_analysis_id": manifest["analysis_id"],
        "input_manifests": [{"file": str(path.relative_to(ROOT)), "sha256": sha256(path.read_bytes())}
                            for path in source_paths(ROOT)],
        **result,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--example", action="store_true", help="Use the bundled November 30, 2026 SP15 solar example.")
    parser.add_argument("--start", type=date.fromisoformat, help="First Pacific delivery date.")
    parser.add_argument("--end", type=date.fromisoformat, help="Exclusive end date in Pacific time.")
    parser.add_argument("--hub", choices=HUBS, help="Day-ahead price hub. Defaults to SP15.")
    parser.add_argument("--technology", choices=("solar", "wind"), help="Generation profile. Defaults to solar.")
    args = parser.parse_args()
    try:
        if args.example:
            if any((args.start, args.end, args.hub, args.technology)):
                parser.error("--example uses the bundled dates, hub, and technology.")
            result = public_example()
        else:
            if not args.start or not args.end:
                parser.error("Supply both --start and --end or choose --example.")
            result = cached_period(args.start, args.end, args.hub or "SP15", args.technology or "solar")
    except (OSError, KeyError, ValueError) as exc:
        parser.error(str(exc))
    clean = {key: (None if isinstance(value, float) and not math.isfinite(value) else value)
             for key, value in result.items()}
    print(json.dumps(clean, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
