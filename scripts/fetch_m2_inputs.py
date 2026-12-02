"""Download/cache 2025 load and NP15/ZP26 prices; --offline reuses saved files."""

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.m2_data import acquire_m2
from src.m2_reference import reference_file

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    manifest = acquire_m2(ROOT, offline=args.offline)
    reference_file(ROOT, offline=args.offline)
    raise SystemExit(1 if manifest["source_errors"] else 0)
