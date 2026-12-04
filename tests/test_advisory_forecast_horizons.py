"""Check the advisory CLI's horizon-specific paths and model evidence."""

import json
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]


def run_forecast(*args):
    result = subprocess.run(
        [sys.executable, "-m", "advisory.tools.forecast_horizons", *args],
        cwd=ROOT, check=True, capture_output=True, text=True,
    )
    return json.loads(result.stdout)


@pytest.mark.skipif(not (ROOT / "data/processed/m2_2025/analysis_manifest.json").exists(),
                    reason="Build local M2 data before testing the next-year forecast.")
def test_advisory_next_year_uses_monthly_backtest_leader():
    result = run_forecast("next-year", "--as-of", "2026-12-03")
    assert result["selected_model"] == result["recommended_model"] == "Ridge ML"
    assert result["forecast_year"] == 2027
    assert result["model_scores"][0]["monthly_mae_usd_per_mwh"] == pytest.approx(5.43, abs=.01)
    assert sum(row["solar_export_weight"] for row in result["months"]) == pytest.approx(1.0)
    annual_price = sum(row["solar_export_weight"] * row["capture_price_usd_per_mwh"] for row in result["months"])
    assert annual_price == pytest.approx(result["annual_capture_price_usd_per_mwh"])
    assert any(source["file"].endswith("analysis_manifest.json") for source in result["sources"])


def test_advisory_project_years_use_cambium_scenarios_and_ridge_for_ml():
    cambium = run_forecast("project-years", "--first-year", "2030", "--years", "2")
    assert cambium["selected_model"] == "Cambium"
    assert cambium["source_label"] == "Cambium · Mid-case"
    assert cambium["annual_prices"][0]["capture_price_2025_usd_per_mwh"] == pytest.approx(23.91, abs=.01)

    ml = run_forecast("project-years", "--price-source", "ml", "--first-year", "2030", "--years", "22")
    assert ml["selected_model"] == ml["recommended_model"] == "Ridge ML"
    assert ml["source_label"] == "Ridge ML · Mid-case"
    assert ml["annual_prices"][0]["capture_price_2025_usd_per_mwh"] == pytest.approx(22.95, abs=.01)
    last_two = [row["capture_price_2025_usd_per_mwh"] for row in ml["annual_prices"][-2:]]
    assert last_two[0] == last_two[1]
    assert [row["Lead (years)"] for row in ml["backtest_by_lead"]] == [1, 3, 5]
