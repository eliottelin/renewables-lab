"""Hourly standalone battery arbitrage on a signed wholesale price series."""

from dataclasses import dataclass
from math import sqrt

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import lil_matrix

from src.caiso_pipeline import TZ, expected_index


RULE = 'Fixed hours'
FORECAST = 'Predicted prices'
CEILING = 'Perfect foresight'


@dataclass(frozen=True)
class Battery:
    power_mw: float
    energy_mwh: float
    round_trip_efficiency: float
    daily_cycles: float
    wear_usd_per_mwh: float = 0.0

    def __post_init__(self):
        values = [self.power_mw, self.energy_mwh, self.round_trip_efficiency, self.daily_cycles,
                  self.wear_usd_per_mwh]
        if not np.isfinite(values).all() or min(self.power_mw, self.energy_mwh, self.daily_cycles) <= 0:
            raise ValueError('Power, energy and cycle limits must be positive and finite.')
        if not 0 < self.round_trip_efficiency <= 1 or self.wear_usd_per_mwh < 0:
            raise ValueError('Efficiency must be in (0, 1] and wear cost must be nonnegative.')

    @property
    def eta(self):
        return sqrt(self.round_trip_efficiency)


def fixed_schedule(hours, battery):
    """Charge 10:00–16:00 and discharge 17:00–23:00 Pacific, regardless of price."""
    charge = np.zeros(len(hours))
    discharge = np.zeros(len(hours))
    buy = (hours >= 10) & (hours < 16)
    sell = (hours >= 17) & (hours < 23)
    if not (buy.any() and sell.any()):
        return charge, discharge
    stored = min(battery.energy_mwh, battery.daily_cycles * battery.energy_mwh,
                 buy.sum() * battery.power_mw * battery.eta,
                 sell.sum() * battery.power_mw / battery.eta)
    charge[buy] = stored / battery.eta / buy.sum()
    discharge[sell] = stored * battery.eta / sell.sum()
    return charge, discharge


def optimal_schedule(prices, battery):
    """Optimize a one-day schedule using only the prices passed to this function."""
    prices = np.asarray(prices, float)
    if prices.ndim != 1 or len(prices) == 0 or not np.isfinite(prices).all():
        raise ValueError('Dispatch needs a complete finite price sequence.')
    n = len(prices)
    eta = battery.eta
    power = battery.power_mw
    # Blocks are grid charge, grid discharge, stored energy and a binary charge mode.
    matrix = lil_matrix((3*n+1, 4*n))
    for t in range(n):
        matrix[t, t] = -eta
        matrix[t, n+t] = 1/eta
        matrix[t, 2*n+t] = 1
        if t > 0:
            matrix[t, 2*n+t-1] = -1
        matrix[n+t, t] = 1
        matrix[n+t, 3*n+t] = -power
        matrix[2*n+t, n+t] = 1
        matrix[2*n+t, 3*n+t] = power
    matrix[-1, n:2*n] = 1/eta
    lower = np.concatenate([np.zeros(n), np.full(2*n+1, -np.inf)])
    upper = np.concatenate([np.zeros(2*n), np.full(n, power), [battery.daily_cycles*battery.energy_mwh]])
    bounds = np.concatenate([np.full(2*n, power), np.full(n, battery.energy_mwh), np.ones(n)])
    bounds[3*n-1] = 0  # terminal stored energy, including on DST days
    cost = np.concatenate([prices, battery.wear_usd_per_mwh-prices, np.zeros(2*n)])
    result = milp(cost, integrality=np.r_[np.zeros(3*n), np.ones(n)], bounds=Bounds(0, bounds),
                  constraints=LinearConstraint(matrix.tocsr(), lower, upper),
                  options={'time_limit': 8, 'mip_rel_gap': 0.0})
    if not result.success or result.x is None:
        raise ValueError('The dispatch optimizer did not converge. Try fewer days or another assumption.')
    charge = np.clip(result.x[:n], 0, power)
    discharge = np.clip(result.x[n:2*n], 0, power)
    return charge, discharge


def past_price_profile(hourly, day, index):
    """Blend the same Pacific delivery hour on D−3 and D−7. One lag may be missing."""
    profiles = []
    for lag in (3, 7):
        old = day - pd.DateOffset(days=lag)
        source_index = expected_index(f'{old:%Y-%m-%d}', f'{old + pd.DateOffset(days=1):%Y-%m-%d}', 'h')
        observed = hourly.reindex(source_index)
        profile = observed.groupby(source_index.tz_convert(TZ).strftime('%H').astype(int)).mean()
        profiles.append(profile.reindex(index.tz_convert(TZ).strftime('%H').astype(int).to_numpy()).to_numpy())
    return pd.DataFrame(np.stack(profiles)).mean(axis=0).to_numpy()


def settle(charge, discharge, prices, battery):
    return pd.DataFrame({
        'price_usd_mwh': prices,
        'charge_mwh': charge,
        'discharge_mwh': discharge,
        'stored_mwh': np.cumsum(charge*battery.eta - discharge/battery.eta),
        'purchase_cost_usd': charge*prices,
        'sale_revenue_usd': discharge*prices,
        'gross_arbitrage_usd': (discharge-charge)*prices,
        'wear_usd': discharge*battery.wear_usd_per_mwh,
    }).assign(energy_margin_usd=lambda frame: frame.gross_arbitrage_usd-frame.wear_usd)


def simulate(hourly, start, days, battery, spread=1.0, *, forecast_prices: pd.Series | None = None):
    """Fix the forecast plan before settlement. Score each strategy on common days."""
    if not isinstance(hourly.index, pd.DatetimeIndex) or hourly.index.tz is None or not hourly.index.is_unique:
        raise ValueError('Use unique, timezone-aware hourly prices.')
    if forecast_prices is not None:
        index = forecast_prices.index
        if not isinstance(index, pd.DatetimeIndex) or index.tz is None or not index.is_unique:
            raise ValueError('Use unique, timezone-aware hourly forecast prices.')
    if not np.isfinite(spread) or spread < 0 or not 1 <= days <= 31:
        raise ValueError('Use 1–31 days and a finite, nonnegative spread multiplier.')
    plans = []
    skipped = []
    for day in pd.date_range(start, periods=days, freq='D'):
        index = expected_index(f'{day:%Y-%m-%d}', f'{day + pd.DateOffset(days=1):%Y-%m-%d}', 'h')
        realized = hourly.reindex(index).to_numpy(float)
        forecast = (past_price_profile(hourly, day, index) if forecast_prices is None
                    else forecast_prices.reindex(index).to_numpy(float))
        if not (np.isfinite(realized).all() and np.isfinite(forecast).all()):
            skipped.append(day.strftime('%Y-%m-%d'))
            continue
        # Apply the spread around each series' own mean. Forecast dispatch cannot access the actual mean.
        realized = realized.mean() + spread * (realized-realized.mean())
        forecast = forecast.mean() + spread * (forecast-forecast.mean())
        for name, decision in (
            (RULE, fixed_schedule(index.tz_convert(TZ).strftime('%H').astype(int).to_numpy(), battery)),
            (FORECAST, optimal_schedule(forecast, battery)),
            (CEILING, optimal_schedule(realized, battery)),
        ):
            table = settle(*decision, realized, battery)
            table['interval_start_utc'] = index
            table['delivery_date'] = day.strftime('%Y-%m-%d')
            table['strategy'] = name
            table['predicted_price_usd_mwh'] = forecast
            plans.append(table)
    if not plans:
        raise ValueError('No common complete days were available to settle the three strategies.')
    return pd.concat(plans, ignore_index=True), skipped


def summarize(plan):
    fields = ['charge_mwh', 'discharge_mwh', 'purchase_cost_usd', 'sale_revenue_usd',
              'gross_arbitrage_usd', 'wear_usd', 'energy_margin_usd']
    return plan.groupby('strategy', sort=False)[fields].sum()
