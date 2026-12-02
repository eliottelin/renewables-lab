"""M3 stages: select on 2025, fetch new holdout, evaluate, then report.

Default stage 'all' reuses the immutable lock/cache. No retuning against test data.
"""

import argparse
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage",choices=["select","fetch","evaluate","report","all"],default="all")
    parser.add_argument("--offline",action="store_true",help="Use cached raw holdout inputs only")
    args=parser.parse_args()
    from src.forecasting import select_models,verify_lock,run_test,RUN
    if args.stage in {"select","all"}:select_models(ROOT)
    if args.stage in {"fetch","all"}:
        import json
        from src.caiso_pipeline import run_pipeline
        lock=json.loads((ROOT/"data/processed"/RUN/"selection_lock.json").read_text());verify_lock(lock,ROOT)
        summary=run_pipeline(ROOT,"2026-01-01","2026-04-01",offline=args.offline)
        if summary["source_errors"]:raise SystemExit("Holdout sources incomplete; inspect the quality report before evaluation")
    if args.stage in {"evaluate","all"}:run_test(ROOT)
    if args.stage in {"report","all"}:
        from src.m3_report import build_report
        build_report(ROOT)
