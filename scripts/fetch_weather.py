"""Cache timestamp-audited NOAA HRRR forecasts for M3 weather experiments."""
import argparse
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--start',default='2025-01-01');p.add_argument('--end',default='2026-10-01');p.add_argument('--offline',action='store_true');a=p.parse_args()
    from src.weather_inputs import acquire
    acquire(ROOT,a.start,a.end,offline=a.offline)
