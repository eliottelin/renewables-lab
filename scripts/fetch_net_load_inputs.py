"""Capture public CAISO forecast inputs for tomorrow or replay a historical audit."""

import argparse
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.caiso_pipeline import TZ
from src.net_load_inputs import DEMAND_ITEMS, audit_dates


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", type=date.fromisoformat, action="append", help="Pacific delivery date. Repeat for a sample of dates.")
    parser.add_argument("--demand-market", choices=DEMAND_ITEMS, default="2DA", help="Default: earlier two-day-ahead demand.")
    parser.add_argument("--offline", action="store_true", help="Replay saved captures and their original receipt times.")
    args = parser.parse_args()
    tomorrow = datetime.now(ZoneInfo(TZ)).date() + timedelta(days=1)
    try:
        results = audit_dates(ROOT, args.date or [tomorrow], args.demand_market, offline=args.offline)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    fields = ("delivery_date", "demand_market", "cutoff", "matched_hours", "expected_hours", "status", "hourly_file", "errors")
    print(json.dumps([{key: result[key] for key in fields} for result in results], indent=2))
    return int(any(result["status"] == "unavailable" for result in results))


if __name__ == "__main__":
    raise SystemExit(main())
