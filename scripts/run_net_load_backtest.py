"""Report forecast coverage and run the F2 matched comparison when data permit."""

import argparse
import json
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.caiso_pipeline import sha256
from src.dashboard_data import market_history, source_paths
from src.forecasting import daily_outcomes
from src.forecasting_extended import features
from src.forecasting_net_load import load_net_load_features, run_matched_backtest
from src.gridstatus_net_load import load_versioned_features


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='Save the JSON report to this file.')
    parser.add_argument('--gridstatus', type=Path, help='Use complete Grid Status forecast-query JSONL responses.')
    args = parser.parse_args()
    try:
        net_load, coverage = (load_versioned_features(args.gridstatus) if args.gridstatus
                              else load_net_load_features(ROOT))
        hourly = market_history(ROOT, pd.DataFrame())
        daily = (features(daily_outcomes(hourly)) if not hourly.empty
                 else pd.DataFrame({'actual': pd.Series(dtype=float)}, index=pd.DatetimeIndex([])))
        result = run_matched_backtest(daily, net_load)
        result['coverage'].update(coverage)
        result['market_input_manifests'] = {
            path.relative_to(ROOT).as_posix(): sha256(path.read_bytes()) for path in source_paths(ROOT)
        }
        report = json.dumps(result, indent=2, allow_nan=False) + '\n'
        if args.output:
            args.output.write_text(report)
    except (OSError, KeyError, ValueError) as exc:
        parser.error(str(exc))
    print(report, end='')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
