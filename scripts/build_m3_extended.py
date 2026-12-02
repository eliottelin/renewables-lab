"""Extend M3 with more history and fixed model search; original experiment stays intact."""
import argparse
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage',choices=['history','select','fetch','evaluate','report','all'],default='all')
    parser.add_argument('--offline',action='store_true')
    args=parser.parse_args()
    from src.forecasting_extended import HISTORY,select,fetch_test,evaluate
    if args.stage in ['history','all']:
        from src.caiso_pipeline import run_pipeline
        result=run_pipeline(ROOT,*HISTORY,offline=args.offline)
        if result['source_errors']:raise SystemExit('History source errors; inspect quality report before selection')
    if args.stage in ['select','all']:select(ROOT)
    if args.stage in ['fetch','all']:fetch_test(ROOT,offline=args.offline)
    if args.stage in ['evaluate','all']:evaluate(ROOT)
    if args.stage in ['report','all']:
        from src.m3_extended_report import build_report
        build_report(ROOT)
