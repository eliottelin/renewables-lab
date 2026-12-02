"""Run the M1 pipeline. VS Code Run Python File defaults to June 2025."""

import argparse
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))

from src.caiso_pipeline import run_pipeline


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", default="2025-06-01", help="Inclusive Pacific date")
    parser.add_argument("--end", default="2025-07-01", help="Exclusive Pacific date")
    parser.add_argument("--offline", action="store_true", help="Use only integrity-checked cached files")
    parser.add_argument("--refresh", action="store_true", help="Explicitly replace cached source snapshots")
    args = parser.parse_args()
    if args.offline and args.refresh:
        parser.error("--offline and --refresh cannot be combined")
    summary = run_pipeline(PROJECT, args.start, args.end, offline=args.offline, refresh=args.refresh)
    if summary["source_errors"]:
        print("Some sources failed. See the report; the output is incomplete.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
