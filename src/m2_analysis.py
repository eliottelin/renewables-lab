"""M2 deterministic benchmarks and market-value exploration, not forecasting."""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.caiso_pipeline import TZ, expected_index, sha256
from src.market_value import period_values

BASE_RUN = "2025-01-01_2026-01-01"
RATIO_PRICE_FLOOR = 1.0  # Explicit reporting guard, not a market rule.


def price_benchmarks(prices, durations):
    """Arithmetic and duration-weighted prices; unavailable if any input is invalid."""
    prices, durations = np.asarray(prices, dtype=float), np.asarray(durations, dtype=float)
    if prices.shape != durations.shape or not len(prices):
        raise ValueError("Prices and durations must have the same non-empty shape")
    if not np.isfinite(prices).all() or not np.isfinite(durations).all() or (durations <= 0).any():
        return np.nan, np.nan
    return float(prices.mean()), float(np.dot(prices, durations) / durations.sum())


def add_benchmark(result: dict, prices, durations) -> dict:
    arithmetic, weighted = price_benchmarks(prices, durations)
    result = {**result, "arithmetic_price": arithmetic, "time_weighted_price": weighted,
              "capture_discount_usd_per_mwh": np.nan, "capture_ratio": np.nan,
              "capture_discount_pct": np.nan, "ratio_status": "incomplete"}
    capture = result["export_capture_price"]
    if not np.isfinite(capture) or not np.isfinite(weighted):
        return result
    result["capture_discount_usd_per_mwh"] = weighted - capture
    if weighted <= RATIO_PRICE_FLOOR:
        result["ratio_status"] = "benchmark_not_above_1_usd_per_mwh"
    else:
        result["ratio_status"] = "ok"
        result["capture_ratio"] = capture / weighted
        result["capture_discount_pct"] = (weighted - capture) / weighted * 100
    return result


def capture_table(hourly, frequency="monthly"):
    if frequency not in {"daily", "monthly", "seasonal"}:
        raise ValueError("Frequency must be daily, monthly or seasonal")
    if hourly.index.tz is None or hourly.index.has_duplicates:
        raise ValueError("Require unique timezone-aware timestamps")
    if frequency == "seasonal" and not hourly.index.equals(expected_index("2025-01-01", "2026-01-01", "h")):
        raise ValueError("Seasonal summaries require the full expected 2025 grid, including missing observations")
    local = hourly.index.tz_convert(TZ)
    if frequency == "seasonal":
        season = {12: "DJF", 1: "DJF", 2: "DJF", 3: "MAM", 4: "MAM", 5: "MAM",
                  6: "JJA", 7: "JJA", 8: "JJA", 9: "SON", 10: "SON", 11: "SON"}
        keys = pd.Index([season[m] for m in local.month])
    else:
        keys = local.strftime("%Y-%m-%d" if frequency == "daily" else "%Y-%m")
    rows = []
    for key, frame in hourly.groupby(keys):
        if frequency != "seasonal":
            start = pd.Timestamp(key)
            end = start + (pd.DateOffset(days=1) if frequency == "daily" else pd.DateOffset(months=1))
            frame = frame.reindex(expected_index(start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d"), "h"))
        # Every row is one physical UTC hour, including repeated local DST hours.
        durations = np.ones(len(frame))
        for hub in ["SP15", "NP15", "ZP26"]:
            scenario = frame.copy()
            scenario["lmp_usd_per_mwh"] = scenario[hub]
            for technology in ["solar", "wind"]:
                result = period_values(scenario, technology, len(frame))
                result = add_benchmark(result, scenario[hub], durations)
                rows.append({"period": key, "hub": hub, **result})
    return pd.DataFrame(rows)


def negative_exposure(hourly):
    """Observed matched-hour diagnosis, explicitly not a complete-year capture price."""
    rows = []
    for hub in ["SP15", "NP15", "ZP26"]:
        for technology in ["solar", "wind"]:
            energy = hourly[f"{technology}_mwh_export"]
            price = hourly[hub]
            available = np.isfinite(energy) & np.isfinite(price)
            energy, price = energy.loc[available], price.loc[available]
            negative = price.lt(0)
            total = energy.sum()
            loss = float((energy.loc[negative] * price.loc[negative]).sum())
            rows.append({"hub": hub, "technology": technology, "matched_hours": int(available.sum()),
                         "expected_hours": len(hourly), "negative_price_hours": int(negative.sum()),
                         "negative_price_export_mwh": float(energy.loc[negative].sum()),
                         "observed_export_mwh": float(total), "negative_price_value_usd": loss,
                         "export_share_at_negative_prices_pct": float(energy.loc[negative].sum()/total*100) if total>0 else np.nan,
                         "zero_price_floor_uplift_usd_per_mwh": -loss/total if total>0 else np.nan})
    return pd.DataFrame(rows)


def high_output_comparison(daily, hourly):
    """Within-sample association; never presented as a causal effect or ML feature."""
    frame = daily.loc[daily.hub.eq("SP15") & daily.technology.eq("solar") & daily.status.eq("ok")].copy()
    threshold = float(frame.export_mwh.quantile(0.75))
    frame["group"] = np.where(frame.export_mwh.ge(threshold), "Top-quartile solar output", "Other complete days")
    frame["solar_output_threshold_mwh"] = threshold
    grouped = hourly.groupby(hourly.index.tz_convert(TZ).strftime("%Y-%m-%d"))
    # Only a fully observed day gets a mean demand value.
    daily_load = grouped.load_mw.agg(lambda s: s.mean() if s.notna().all() else np.nan)
    frame["mean_load_mw"] = frame.period.map(daily_load)
    return frame


def load_inputs(root):
    base = root / "data/processed" / BASE_RUN
    extra = root / "data/processed/m2_2025"
    manifest = json.loads((base / "manifest.json").read_text())
    supplement = json.loads((extra / "inputs_manifest.json").read_text())
    if sha256((base / "hourly.parquet").read_bytes()) != manifest["hourly_parquet_sha256"]:
        raise ValueError("M1 hourly checksum mismatch")
    if sha256((extra / "inputs.parquet").read_bytes()) != supplement["output_sha256"]:
        raise ValueError("M2 input checksum mismatch")
    if sha256((root / "src/m2_data.py").read_bytes()) != supplement["code_sha256"]:
        raise ValueError("Rebuild M2 inputs with the current parser")
    hourly = pd.read_parquet(base / "hourly.parquet")
    hourly["SP15"] = hourly.lmp_usd_per_mwh
    hourly = hourly.join(pd.read_parquet(extra / "inputs.parquet"), validate="one_to_one")
    if not hourly.index.equals(expected_index("2025-01-01", "2026-01-01", "h")):
        raise ValueError("M2 requires the complete expected 2025 grid")
    return hourly, manifest, supplement


def build_tables(root):
    hourly, base, supplement = load_inputs(root)
    folder = root / "data/processed/m2_2025"
    tables = {"daily_capture": capture_table(hourly, "daily"),
              "monthly_capture": capture_table(hourly, "monthly"),
              "seasonal_capture": capture_table(hourly, "seasonal"),
              "negative_exposure": negative_exposure(hourly)}
    tables["high_output_days"] = high_output_comparison(tables["daily_capture"], hourly)
    from src.m2_reference import reference_values
    tables["lbl_reference"] = reference_values(root)
    hourly.to_parquet(folder / "analysis_hourly.parquet")
    hashes = {"analysis_hourly.parquet": sha256((folder / "analysis_hourly.parquet").read_bytes())}
    for name, frame in tables.items():
        target = folder / f"{name}.csv"
        frame.to_csv(target, index=False)
        hashes[target.name] = sha256(target.read_bytes())
    identity = {"m1_dataset_id": base["dataset_id"], "m2_input_id": supplement["dataset_id"],
                "analysis_code_sha256": sha256(Path(__file__).read_bytes()),
                "value_code_sha256": sha256((root / "src/market_value.py").read_bytes()),
                "reference_code_sha256": sha256((root / "src/m2_reference.py").read_bytes()),
                "external_workbook_sha256": sha256((root / "data/raw/external/lbl_utility_scale_solar_2026.xlsx").read_bytes()),
                "ratio_rule": "Only report ratios/percent discounts when time-weighted benchmark > $1/MWh",
                "output_sha256": hashes}
    manifest = {**identity, "analysis_id": sha256(json.dumps(identity, sort_keys=True).encode())[:16]}
    (folder / "analysis_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return hourly, tables, manifest


def load_built(root):
    """Integrity-checked dashboard/report input; never downloads or recalculates."""
    folder = root / "data/processed/m2_2025"
    manifest = json.loads((folder / "analysis_manifest.json").read_text())
    if sha256(Path(__file__).read_bytes()) != manifest["analysis_code_sha256"]:
        raise ValueError("M2 analysis code changed; run scripts/build_m2.py")
    for filename, expected in manifest["output_sha256"].items():
        if sha256((folder / filename).read_bytes()) != expected:
            raise ValueError(f"M2 artifact checksum mismatch: {filename}")
    frame = pd.read_parquet(folder / "analysis_hourly.parquet")
    tables = {filename.removesuffix(".csv"): pd.read_csv(folder / filename)
              for filename in manifest["output_sha256"] if filename.endswith(".csv")}
    return frame, tables, manifest
