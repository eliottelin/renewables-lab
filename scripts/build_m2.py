"""Build M2 calculations, memo, figures and HTML from cached inputs; no downloads."""

import os
from pathlib import Path
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="renewables-m2-") as temporary:
        os.environ.setdefault("MPLCONFIGDIR",temporary)
        import matplotlib
        matplotlib.use("Agg")
        from src.m2_analysis import build_tables
        from src.m2_report import make_report
        hourly,tables,manifest=build_tables(ROOT)
        make_report(ROOT,hourly,tables,manifest)
        print("Analysis version:",manifest["analysis_id"])
        print(tables["monthly_capture"].loc[lambda f:f.hub.eq("SP15"),["period","technology","export_capture_price","time_weighted_price","capture_discount_usd_per_mwh","status"]].to_string(index=False))
