"""Experimental twelve-month SP15 solar capture-price forecast."""

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import cast

import numpy as np
import pandas as pd

from src.caiso_pipeline import TZ, expected_index
from src.dashboard_data import market_history
from src.m2_analysis import load_built


RIDGE = "Ridge ML"
XGBOOST = "XGBoost"
BASELINE = "Seasonal baseline"
MODELS = (RIDGE, XGBOOST, BASELINE)
MIN_TRAIN_MONTHS = 18
MIN_COVERAGE = 0.99


def monthly_history(root: Path) -> pd.DataFrame:
    base, _, _ = load_built(root)
    hourly = market_history(root, base)[["SP15", "solar_mwh_export"]]
    return monthly_capture(hourly)


def monthly_capture(hourly: pd.DataFrame) -> pd.DataFrame:
    index = hourly.index
    if (hourly.empty or not isinstance(index, pd.DatetimeIndex) or
            getattr(index, "tz", None) is None or index.has_duplicates):
        raise ValueError("Monthly capture prices need unique, timezone-aware hourly history.")
    local = index.tz_convert(TZ).tz_localize(None).to_period("M")
    months = pd.period_range(local.min(), local.max(), freq="M")
    groups = dict(iter(hourly.groupby(local)))
    rows = []
    for month in months:
        start, end = month.start_time.date().isoformat(), (month + 1).start_time.date().isoformat()
        expected = expected_index(start, end, "h")
        frame = groups.get(month, hourly.iloc[:0]).reindex(expected)
        present = np.isfinite(frame).all(axis=1) & frame.solar_mwh_export.ge(0)
        coverage = float(present.sum() / len(expected))
        observed = frame.loc[present]
        energy = float(observed.solar_mwh_export.sum())
        sufficient = coverage >= MIN_COVERAGE and energy > 0
        rows.append({
            "capture_price": float((observed.SP15 * observed.solar_mwh_export).sum() / energy) if sufficient else np.nan,
            "export_per_hour": float(observed.solar_mwh_export.mean()) if sufficient else np.nan,
            "coverage": coverage,
        })
    return pd.DataFrame(rows, index=months)


def features(months: pd.PeriodIndex, origin: pd.Period) -> np.ndarray:
    angle = 2 * np.pi * (np.asarray([month.month for month in months]) - 1) / 12
    years_from_origin = (months.asi8 - origin.ordinal) / 12
    return np.column_stack((np.sin(angle), np.cos(angle), np.sin(2 * angle), np.cos(2 * angle), years_from_origin))


def predict_at(history: pd.DataFrame, origin: pd.Period, target: pd.PeriodIndex) -> pd.DataFrame:
    from sklearn.linear_model import Ridge
    from xgboost import XGBRegressor

    if (target < origin).any():
        raise ValueError("Forecast months must be on or after the issue month.")
    train = history.loc[history.index < origin].dropna(subset=["capture_price"])
    if len(train) < MIN_TRAIN_MONTHS:
        raise ValueError(f"At least {MIN_TRAIN_MONTHS} eligible historical months are needed.")
    actual = train.capture_price
    seasonal = actual.groupby(actual.index.month).median()
    baseline = seasonal.reindex([month.month for month in target]).fillna(actual.median()).to_numpy()
    train_features = features(train.index, origin)
    target_features = features(target, origin)
    ridge = Ridge(alpha=4.0).fit(train_features, actual)
    # Fix the shallow booster settings before scoring the available backtest windows.
    booster = XGBRegressor(
        n_estimators=48, max_depth=2, min_child_weight=2, learning_rate=.05,
        reg_lambda=5, objective="reg:squarederror", tree_method="hist", random_state=2025, n_jobs=1,
    ).fit(train_features, actual)
    return pd.DataFrame({
        RIDGE: ridge.predict(target_features), XGBOOST: booster.predict(target_features), BASELINE: baseline,
    }, index=target)


@dataclass(frozen=True)
class NextYearForecast:
    prices: pd.DataFrame
    annual_price: dict[str, float]
    history: pd.DataFrame
    backtest: pd.DataFrame
    lead_months: int


def monthly_backtest_mae(backtest: pd.DataFrame) -> pd.Series:
    """Rank by the mean absolute error over the same scored months for every model."""
    errors = backtest[list(MODELS)].sub(backtest.observed, axis=0).abs()
    return errors.mean().sort_values(kind="stable")


def next_year_forecast(history: pd.DataFrame, as_of: date) -> NextYearForecast:
    issue = cast(pd.Period, pd.Period(as_of, freq="M"))
    observed = history.loc[history.index < issue]
    first = issue + (13 - as_of.month)
    target = pd.period_range(first, periods=12, freq="M")
    prices = predict_at(observed, issue, target)
    available = observed.dropna(subset=["capture_price"])
    profile = available.export_per_hour.groupby(available.index.month).mean()
    expected_hours = [
        len(expected_index(month.start_time.date().isoformat(), (month + 1).start_time.date().isoformat(), "h"))
        for month in target
    ]
    weights = (profile.reindex([month.month for month in target]).fillna(available.export_per_hour.mean())
               .to_numpy() * expected_hours)
    prices["Solar export weight"] = weights / weights.sum()
    annual = {model: float(np.average(prices[model], weights=weights)) for model in MODELS}

    lead = first.ordinal - issue.ordinal
    folds = []
    for start in observed.index:
        if start.month not in (1, 4, 7, 10) or start + 11 >= issue:
            continue
        prior_issue = start - lead
        if observed.loc[observed.index < prior_issue, "capture_price"].count() < MIN_TRAIN_MONTHS:
            continue
        horizon = pd.period_range(start, periods=12, freq="M")
        actual = observed.capture_price.reindex(horizon).dropna()
        if len(actual) < 9:
            continue
        estimates = predict_at(observed, prior_issue, horizon).loc[actual.index]
        folds.append(estimates.assign(issue_month=str(prior_issue), observed=actual))
    backtest = pd.concat(folds) if folds else pd.DataFrame({name: [] for name in (*MODELS, "issue_month", "observed")})
    return NextYearForecast(prices, annual, observed, backtest, lead)
