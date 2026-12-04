"""Print next-calendar-year solar forecasts or project-life price scenarios as JSON."""

import argparse
from datetime import date, datetime
import json
from math import isfinite
from pathlib import Path
from zoneinfo import ZoneInfo

from src.caiso_pipeline import TZ, sha256
from src.dashboard_data import source_paths
from src.finance.cases import EXAMPLE_PROJECT
from src.finance.grid_prices import MODEL_YEARS, SCENARIOS, load_grid_prices
from src.long_run_forecast import ML_MODELS, ML_SOURCE, XGBOOST_SOURCE, long_run_forecast, long_run_scorecard
from src.next_year_forecast import MODELS, RIDGE, monthly_backtest_mae, monthly_history, next_year_forecast


ROOT = Path(__file__).resolve().parents[2]


def sources(root: Path, paths: list[Path]) -> list[dict[str, str]]:
    return [{"file": str(path.relative_to(root)), "sha256": sha256(path.read_bytes())} for path in paths]


def next_year_brief(root: Path, as_of: date, model: str | None = None) -> dict:
    result = next_year_forecast(monthly_history(root), as_of)
    errors = monthly_backtest_mae(result.backtest)
    recommended = str(errors.index[0]) if errors.notna().any() else None
    selected = model or recommended or RIDGE
    model_scores = [
        {"model": str(name), "annual_capture_price_usd_per_mwh": float(result.annual_price[str(name)]),
         "monthly_mae_usd_per_mwh": float(error) if isfinite(error) else None}
        for name, error in errors.items()
    ]
    paths = [root / "data/processed/m2_2025/analysis_manifest.json", *source_paths(root)]
    return {
        "as_of_pacific": as_of.isoformat(), "forecast_year": as_of.year + 1,
        "benchmark": "CAISO solar exports weighted at SP15 day-ahead prices",
        "selected_model": selected, "recommended_model": recommended, "model_scores": model_scores,
        "lead_months": result.lead_months, "training_months": int(result.history.capture_price.count()),
        "backtest_months": int(result.backtest.index.nunique()),
        "backtest_windows": int(result.backtest.issue_month.nunique()),
        "annual_capture_price_usd_per_mwh": float(result.annual_price[selected]),
        "months": [
            {"month": str(month), "capture_price_usd_per_mwh": float(price), "solar_export_weight": float(weight)}
            for month, price, weight in zip(
                result.prices.index, result.prices[selected], result.prices["Solar export weight"], strict=True,
            )
        ],
        "evaluation_limit": "Historical publication and revision timing is assumed. Backtest windows can overlap.",
        "sources": sources(root, paths),
    }


def project_years_brief(
    root: Path, scenario: str, first_year: int, years: int, price_source: str, model: str | None = None,
) -> dict:
    if years < 1:
        raise ValueError("Operating life must be at least one year.")
    path = load_grid_prices(root)[scenario]
    manifests = [root / "reports/cambium_solar_capture.json"]
    evidence = {}
    if price_source == "ml":
        fitted = long_run_forecast(root)
        scores, recommended = long_run_scorecard(fitted.backtest)
        selected = model or recommended or ML_SOURCE
        paths = {ML_SOURCE: fitted.paths, XGBOOST_SOURCE: fitted.xgboost_paths}
        path = paths[selected][scenario]
        manifests.append(root / "reports/long_run_ml_history.json")
        evidence = {
            "recommended_model": recommended,
            "backtest_by_lead": scores.reset_index().to_dict(orient="records"),
            "evaluation_limit": "Annual backtests score 1-, 3-, and 5-year leads with overlapping samples.",
        }
    return {
        "scenario": scenario, "selected_model": path.source, "source_label": path.label,
        "forecast_basis": "Regional solar-weighted price path conditional on the selected Cambium grid scenario.",
        "last_scenario_year": MODEL_YEARS[-1],
        "annual_prices": [
            {"year": year, "capture_price_2025_usd_per_mwh": float(price)}
            for year, price in enumerate(path.annual_prices(first_year, years), start=first_year)
        ],
        **evidence,
        "sources": sources(root, manifests),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    horizons = parser.add_subparsers(dest="horizon", required=True)
    next_year = horizons.add_parser("next-year", help="Forecast the twelve months of the next Pacific calendar year.")
    next_year.add_argument("--as-of", type=date.fromisoformat, default=datetime.now(ZoneInfo(TZ)).date(),
                           help="Forecast issue date in Pacific time, given as YYYY-MM-DD.")
    next_year.add_argument("--model", choices=MODELS, help="Choose a model instead of the monthly backtest leader.")
    project = horizons.add_parser("project-years", help="Get annual project prices conditional on a grid scenario.")
    project.add_argument("--scenario", choices=SCENARIOS, default=SCENARIOS[0])
    project.add_argument("--first-year", type=int, default=EXAMPLE_PROJECT.first_operating_year)
    project.add_argument("--years", type=int, default=EXAMPLE_PROJECT.operating_years)
    project.add_argument("--price-source", choices=("cambium", "ml"), default="cambium")
    project.add_argument("--model", choices=ML_MODELS, help="Choose an ML model with --price-source ml.")
    args = parser.parse_args()
    try:
        if args.horizon == "next-year":
            result = next_year_brief(ROOT, args.as_of, args.model)
        else:
            if args.model is not None and args.price_source != "ml":
                project.error("--model requires --price-source ml.")
            result = project_years_brief(ROOT, args.scenario, args.first_year, args.years, args.price_source, args.model)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, KeyError, ValueError, ImportError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
