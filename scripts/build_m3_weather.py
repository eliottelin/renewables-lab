"""Weather inputs, hourly component models and a fresh Oct–Nov 2026 test."""
import argparse
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stage',choices=['weather','select','fetch','evaluate','report','all'],default='all');p.add_argument('--offline',action='store_true');a=p.parse_args()
    from src.forecasting_weather import select,fetch_test,evaluate,WEATHER_START,TEST
    if a.stage in ['weather','all']:
        from src.weather_inputs import acquire
        acquire(ROOT,WEATHER_START,TEST[0],offline=a.offline)
    if a.stage in ['select','all']:select(ROOT)
    if a.stage in ['fetch','all']:fetch_test(ROOT,offline=a.offline)
    if a.stage in ['evaluate','all']:evaluate(ROOT)
    if a.stage in ['report','all']:
        from src.weather_report import build_report
        build_report(ROOT)
