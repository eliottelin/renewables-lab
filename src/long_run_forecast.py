"""Projections of CAISO solar energy prices conditional on grid scenarios."""

from dataclasses import dataclass
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import numpy as np
import pandas as pd

from src.finance.grid_prices import MODEL_YEARS, SCENARIOS, GridPriceScenario, verified_table


ML_SOURCE = "Ridge ML"
XGBOOST_SOURCE = "XGBoost"
ML_MODELS = (ML_SOURCE, XGBOOST_SOURCE)
LAST_PRICE = "Last annual price"
BACKTEST_LEADS = (1, 3, 5)
MIN_TRAIN_YEARS = 7


def historical_values(root: Path) -> pd.DataFrame:
    raw = verified_table(root / "reports" / "long_run_ml_history.csv")
    history = pd.read_csv(BytesIO(raw)).set_index("year")
    if tuple(history.index) != tuple(range(2012, 2026)) or not np.isfinite(history).all().all():
        raise ValueError("Long-run ML needs the complete CAISO annual training series.")
    exports, curtailed, load = (history[key] for key in (
        "utility_pv_delivered_mwh", "utility_pv_curtailed_mwh", "annual_naked_load_mwh",
    ))
    if exports.le(0).any() or load.le(exports).any() or curtailed.lt(0).any():
        raise ValueError("Long-run ML historical energy inputs are invalid.")
    # Re-express Berkeley Lab's pre-curtailment value per estimated delivered MWh.
    return pd.DataFrame({
        "solar_share": exports / load,
        "capture_price": history.reported_energy_value_2025_usd_mwh * (exports + curtailed) / exports,
    }, index=history.index)


def scenario_solar_shares(root: Path) -> dict[str, np.ndarray]:
    raw = verified_table(root / "reports" / "cambium_solar_capture.csv")
    table = pd.read_csv(BytesIO(raw))
    result = {}
    for name in SCENARIOS:
        case = table.loc[table.scenario.eq(name)]
        if tuple(case.year) != MODEL_YEARS or not np.isfinite(case[["utility_pv_mwh", "busbar_load_mwh"]]).all().all():
            raise ValueError(f"Missing Cambium solar and load inputs for {name}.")
        if case.utility_pv_mwh.lt(0).any() or case.busbar_load_mwh.le(0).any():
            raise ValueError(f"Invalid Cambium solar generation or load for {name}.")
        result[name] = (case.utility_pv_mwh / case.busbar_load_mwh).to_numpy()
    return result


def price_predictions(history: pd.DataFrame, solar_share: np.ndarray, method: str = ML_SOURCE) -> np.ndarray:
    if method == XGBOOST_SOURCE:
        from xgboost import XGBRegressor

        booster = XGBRegressor(
            n_estimators=48, max_depth=2, min_child_weight=2, learning_rate=.05,
            reg_lambda=5, objective="reg:squarederror", tree_method="hist", random_state=2025, n_jobs=1,
        )
        booster.fit(history.solar_share.to_numpy().reshape(-1, 1), history.capture_price.to_numpy())
        return booster.predict(solar_share.reshape(-1, 1))
    if method != ML_SOURCE:
        raise ValueError(f"Unknown long-run model: {method}")

    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    def feature(share: np.ndarray) -> np.ndarray:
        # Use a smooth curve with diminishing changes as the solar share grows.
        return np.log1p(100 * share).reshape(-1, 1)

    model = make_pipeline(StandardScaler(), Ridge(alpha=1.0))
    model.fit(feature(history.solar_share.to_numpy()), history.capture_price.to_numpy())
    return model.predict(feature(solar_share))


def historical_backtest(history: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for split in range(MIN_TRAIN_YEARS, len(history)):
        train = history.iloc[:split]
        latest = train.iloc[-1]
        growth = float(train.solar_share.iloc[-4:].diff().dropna().mean())
        leads = [lead for lead in BACKTEST_LEADS if split + lead <= len(history)]
        # Reconstruct each historical issue using the last three known changes in solar share.
        projected_shares = np.maximum(0.0, float(latest.solar_share) + np.array(leads) * growth)
        predictions = {method: price_predictions(train, projected_shares, method) for method in ML_MODELS}
        for position, (lead, projected_share) in enumerate(zip(leads, projected_shares, strict=True)):
            target_pos = split + lead - 1
            rows.append({
                "Origin year": int(train.index[-1]), "Target year": int(history.index[target_pos]),
                "Lead (years)": lead, "Predicted solar share": projected_share,
                **{method: values[position] for method, values in predictions.items()},
                LAST_PRICE: float(latest.capture_price),
                "Observed proxy": float(history.capture_price.iloc[target_pos]),
            })
    return pd.DataFrame(rows)


@dataclass(frozen=True)
class LongRunForecast:
    history: pd.DataFrame
    backtest: pd.DataFrame
    paths: dict[str, GridPriceScenario]
    solar_share: pd.DataFrame
    xgboost_paths: dict[str, GridPriceScenario]


def long_run_scorecard(backtest: pd.DataFrame) -> tuple[pd.DataFrame, str | None]:
    """Summarize MAE by lead. Prefer an ML model if it beats every alternative at each lead."""
    errors = backtest[[*ML_MODELS, LAST_PRICE]].sub(backtest["Observed proxy"], axis=0).abs()
    by_lead = errors.groupby(backtest["Lead (years)"])
    scores = by_lead.mean()
    winners = scores.columns[scores.rank(axis=1, method="max").eq(1).all()]
    preferred = str(winners[0]) if len(winners) == 1 and winners[0] in ML_MODELS else None
    scores["Scored years"] = by_lead.size()
    return scores, preferred


def long_run_forecast(root: Path) -> LongRunForecast:
    history = historical_values(root)
    years = np.arange(MODEL_YEARS[0], MODEL_YEARS[-1] + 1)
    shares = {name: np.interp(years, MODEL_YEARS, values) for name, values in scenario_solar_shares(root).items()}
    model_paths = {}
    for method in ML_MODELS:
        paths = {}
        for name, scenario_shares in shares.items():
            prices = price_predictions(history, scenario_shares, method)
            points = tuple((int(year), Decimal(f"{price:.8f}")) for year, price in zip(years, prices, strict=True))
            paths[name] = GridPriceScenario(name, points, method)
        model_paths[method] = paths
    return LongRunForecast(history, historical_backtest(history), model_paths[ML_SOURCE],
                           pd.DataFrame(shares, index=years), model_paths[XGBOOST_SOURCE])


def load_monthly_profiles(root: Path) -> pd.DataFrame:
    raw = verified_table(root / "reports" / "cambium_solar_monthly.csv")
    profiles = pd.read_csv(BytesIO(raw)).set_index(["scenario", "year", "month"]).sort_index()
    expected = pd.MultiIndex.from_product([SCENARIOS, MODEL_YEARS, range(1, 13)]).sort_values()
    if not profiles.index.equals(expected) or not np.isfinite(profiles).all().all():
        raise ValueError("Cambium monthly profiles require 12 valid months for every scenario year.")
    if profiles.utility_pv_mwh.le(0).any():
        raise ValueError("Each Cambium month needs positive solar generation.")
    return profiles


def monthly_price_projection(profiles: pd.DataFrame, scenario: str, annual_prices: pd.DataFrame) -> pd.DataFrame:
    """Use Cambium seasonality and preserve each annual solar-weighted price."""
    years = annual_prices.index.to_numpy()
    case = profiles.loc[scenario].unstack("month").reindex(MODEL_YEARS)
    quantities = {}
    for field in ("utility_pv_mwh", "solar_energy_value_2025_usd"):
        quantities[field] = np.column_stack([
            np.interp(years, MODEL_YEARS, case[field][month]) for month in range(1, 13)
        ])
    generation = quantities["utility_pv_mwh"]
    value = quantities["solar_energy_value_2025_usd"]
    weights = generation / generation.sum(axis=1, keepdims=True)
    seasonal_offset = value / generation - value.sum(axis=1, keepdims=True) / generation.sum(axis=1, keepdims=True)
    dates = [f"{year}-{month:02d}-01" for year in years for month in range(1, 13)]
    monthly = pd.DataFrame({
        field: (annual_prices[field].to_numpy()[:, None] + seasonal_offset).ravel()
        for field in annual_prices.columns
    }, index=pd.DatetimeIndex(dates, tz="UTC", name="Month"))
    monthly["Solar generation weight"] = weights.ravel()
    return monthly
