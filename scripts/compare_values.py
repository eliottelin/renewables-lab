"""Compare both agreed definitions from the cached 2025 hourly dataset."""

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))

from src.caiso_pipeline import sha256
from src.market_value import summarize_periods


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", default="2025-01-01")
    parser.add_argument("--end", default="2026-01-01")
    args = parser.parse_args()
    run_id = f"{args.start}_{args.end}"
    folder = PROJECT / "data/processed" / run_id
    hourly_path = folder / "hourly.parquet"
    manifest = json.loads((folder / "manifest.json").read_text())
    if sha256(hourly_path.read_bytes()) != manifest["hourly_parquet_sha256"]:
        raise ValueError("Hourly dataset checksum differs from its manifest")
    hourly = pd.read_parquet(hourly_path)
    for label in ["solar", "wind"]:
        if f"{label}_mwh_export" not in hourly:
            raise ValueError("Rebuild the hourly dataset with the agreed export/import policy first")
    daily = summarize_periods(hourly, "daily")
    monthly = summarize_periods(hourly, "monthly")
    daily.to_csv(folder / "daily_values.csv", index=False)
    monthly.to_csv(folder / "monthly_values.csv", index=False)
    metadata = {"dataset_id": manifest["dataset_id"], "calculation_code_sha256": sha256((PROJECT / "src/market_value.py").read_bytes()),
                "headline": "export-only capture price of reported positive aggregate output", "sensitivity": "signed net market value per net MWh exported",
                "coverage_policy": "full local day/month required for both metrics", "net_denominator_guard": "net > 0.000001 MWh and net/(exports+imports) >= 0.01",
                "daily_csv_sha256": sha256((folder / "daily_values.csv").read_bytes()), "monthly_csv_sha256": sha256((folder / "monthly_values.csv").read_bytes())}
    (folder / "value_manifest.json").write_text(json.dumps(metadata, indent=2) + "\n")
    lines = [f"# Export capture price and net-output sensitivity: {run_id}", "",
             f"Input dataset: `{manifest['dataset_id']}`. Both metrics retain negative prices.", "",
             "Headline: capture price of reported positive aggregate output. Sensitivity: signed net value per net MWh exported. Both are illustrative SP15 benchmarks, not project settlements.", "",
             "| Month | Technology | Export capture ($/MWh) | Signed net value ($/net MWh) | Difference | Available/expected hours | Status |",
             "|---|---|---:|---:|---:|---:|---|"]
    for row in monthly.itertuples(index=False):
        def display(value):
            return f"{value:.4f}" if pd.notna(value) else "unavailable"
        lines.append(f"| {row.period} | {row.technology} | {display(row.export_capture_price)} | {display(row.net_value_per_net_mwh)} | {display(row.difference_usd_per_mwh)} | {row.available_hours}/{row.expected_hours} | {row.status}; net: {row.net_status} |")
    lines += ["", "## Coverage and interpretation", "",
              f"Daily results: {int(daily.status.eq('ok').sum())}/{len(daily)} technology-days have complete coverage and positive exports.",
              "No incomplete day or month is silently calculated on a reduced subset. November's missing fall-back fuel hours invalidate that entire monthly value, not its other daily values.",
              "Export=max(reported MW,0) is applied before hourly integration; imports=max(-reported MW,0). This is an aggregate-output proxy, not reconstructed gross plant production or the sum of individual plant exports.",
              "Signed value includes negative generation multiplied by signed prices. It assumes SP15 day-ahead prices for imports too; actual station-service charges and contracts can differ. Negative weights mean this ratio need not lie between observed prices.",
              "Net ratios are unavailable for nonpositive net exports or near cancellation (net/total absolute source-interval energy below 1%). Value numerators and energy totals remain in the CSV for audit.",
              "See docs/DATA_METHOD.md for timestamp assumptions, absent publication vintages, and metric formulas. Missing values are not interpolated.",
              f"Daily/monthly CSVs and value_manifest.json are in data/processed/{run_id}/."]
    target = PROJECT / "reports" / f"value_comparison_{run_id}.md"
    target.write_text("\n".join(lines) + "\n")
    print(f"Wrote {target.relative_to(PROJECT)}")
    print(monthly[["period", "technology", "export_capture_price", "net_value_per_net_mwh", "status"]].to_string(index=False))


if __name__ == "__main__":
    main()
