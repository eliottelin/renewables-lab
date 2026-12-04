"""Retrospective comparisons of dated market inputs on matched forecast dates."""

from datetime import date, timedelta
from typing import cast

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from src.eia_outlook import outlook_as_of
from src.forecasting import issuance_and_cutoff
from src.forecasting_extended import ARCHIVED
from src.forecasting_weather import DAILY_WX, TEST, make_model
from src.market_context_inputs import OUTAGE_COLUMN
from src.next_year_forecast import MIN_TRAIN_MONTHS, features, next_year_forecast
from src.planned_solar import PLANNED_SOLAR_MW, planned_solar_as_of

DAILY_CONTROL = 'Weather XGBoost'
BASELINE_NAME = 'latest_weekly_blend'
DAILY_GROUPS = {
    DAILY_CONTROL: (),
    'Weather + SP15 thermal outages': (OUTAGE_COLUMN,),
    'Weather + California/Northwest hydro outlook': ('california_hydro_twh', 'nw_hydro_twh'),
    'Weather + Henry Hub outlook': ('henry_hub_gas',),
}
MONTHLY_GROUP = ['henry_hub_gas', 'pacific_electricity_sales_twh']
DAILY_EVALUATION = (('2026-01-01', TEST[0]), TEST)


def daily_context_predictions(daily: pd.DataFrame, outages: pd.DataFrame, vintages: pd.DataFrame) -> pd.DataFrame:
    """Fit every daily model on the same eligible training days and dates to score."""
    days = pd.DatetimeIndex(daily.index)
    outlook = outlook_as_of(vintages, days - timedelta(days=1), days.to_period('M')).set_index(days)
    frame = daily.join(outages).join(outlook)
    added = [column for columns in DAILY_GROUPS.values() for column in columns]
    frame = frame.loc[np.isfinite(frame['actual']) & np.isfinite(frame[added]).all(axis=1)]
    rows = []
    with threadpool_limits(limits=1):
        for period in DAILY_EVALUATION:
            test = frame.loc[frame.index.to_series().between(*period, inclusive='left')]
            for anchor in pd.date_range(*period, freq='7D', inclusive='left'):
                _, cutoff = issuance_and_cutoff(anchor)
                start = max(pd.Timestamp('2025-01-01'), cutoff - pd.DateOffset(days=729))
                train = frame.loc[start:cutoff]
                week = test.loc[anchor:anchor + timedelta(days=6)]
                if len(train) < 120 or week.empty:
                    continue
                forecasts = {'Recent + weekly baseline': week[f'baseline_{BASELINE_NAME}'].to_numpy(float)}
                for model, additions in DAILY_GROUPS.items():
                    columns = list(ARCHIVED + DAILY_WX + additions)
                    fitted = make_model('xgb').fit(train[columns].to_numpy(float), train.actual.to_numpy(float))
                    forecasts[model] = fitted.predict(week[columns].to_numpy(float))
                metadata = week[['actual', 'actual_has_negative_prices', 'outage_report_date', 'release_date']].copy()
                metadata['delivery_date'] = week.index.strftime('%Y-%m-%d')
                metadata['training_cutoff'] = cutoff.strftime('%Y-%m-%d')
                metadata['last_training_label'] = train.index[-1].strftime('%Y-%m-%d')
                metadata['n_train'] = len(train)
                for name, values in forecasts.items():
                    if not np.isfinite(values).all():
                        raise ValueError(f'Nonfinite {name} forecast in the week starting {anchor.date()}.')
                    rows.append(metadata.assign(model=name, prediction=values))
    predictions = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()
    if predictions.empty or predictions.delivery_date.nunique() < 30:
        raise ValueError('F3 needs at least 30 matched evaluation days with 120 eligible training labels per fit.')
    return predictions


def monthly_outlook_predictions(history: pd.DataFrame, vintages: pd.DataFrame, as_of: date, *,
                                planned: pd.DataFrame | None = None) -> pd.DataFrame:
    """Compare fixed Ridge with and without dated outlooks at the same leads."""
    folds = next_year_forecast(history, as_of).backtest
    model_inputs = {'Ridge + EIA demand and gas outlook': MONTHLY_GROUP}
    required = MONTHLY_GROUP
    if planned is not None:
        required = MONTHLY_GROUP + [PLANNED_SOLAR_MW]
        model_inputs.update({'Ridge + planned solar additions': [PLANNED_SOLAR_MW],
                             'Ridge + EIA outlook and planned solar additions': required})
    rows = []
    for issue_label, fold in folds.groupby('issue_month'):
        origin = cast(pd.Period, pd.Period(issue_label, freq='M'))
        train = history.loc[history.index < origin].dropna(subset=['capture_price'])
        for label, result in fold.iterrows():
            month = cast(pd.Period, label)
            lead = month.ordinal - origin.ordinal
            training_issues = (train.index - lead).to_timestamp()
            target_issue = pd.DatetimeIndex([origin.start_time])
            target_month = pd.PeriodIndex([month])
            training_outlook = outlook_as_of(vintages, training_issues, train.index)
            target_outlook = outlook_as_of(vintages, target_issue, target_month)
            source_details = {}
            if planned is not None:
                training_outlook = training_outlook.join(planned_solar_as_of(planned, training_issues, train.index))
                target_planned = planned_solar_as_of(planned, target_issue, target_month)
                target_outlook = target_outlook.join(target_planned)
                source_details = target_planned.iloc[0].to_dict()
            known = np.isfinite(training_outlook[required]).all(axis=1).to_numpy()
            if known.sum() < MIN_TRAIN_MONTHS or not np.isfinite(target_outlook[required]).all(axis=None):
                continue
            matched = train.loc[known]
            y = matched.capture_price.to_numpy(float)
            x = features(matched.index, origin)
            target = features(target_month, origin)
            seasonal = matched.loc[matched.index.month == month.month, 'capture_price']
            estimates = {
                'Seasonal baseline': float(seasonal.median() if not seasonal.empty else np.median(y)),
                'Calendar Ridge': float(Ridge(alpha=4.0).fit(x, y).predict(target)[0]),
            }
            for model, columns in model_inputs.items():
                past_outlook = training_outlook.loc[known, columns].to_numpy(float)
                scaler = StandardScaler().fit(past_outlook)
                x_augmented = np.column_stack((x, scaler.transform(past_outlook)))
                target_augmented = np.column_stack((target, scaler.transform(target_outlook[columns].to_numpy(float))))
                estimates[model] = float(Ridge(alpha=4.0).fit(x_augmented, y).predict(target_augmented)[0])
            for model, prediction in estimates.items():
                rows.append({
                    'delivery_date': str(month), 'issue_month': str(origin), 'lead_months': lead, 'model': model,
                    'actual': float(result.observed), 'prediction': prediction, 'n_train': len(matched),
                    'last_training_month': str(matched.index[-1]),
                    'outlook_release_date': target_outlook.release_date.iloc[0].date().isoformat(),
                    **source_details,
                })
    return pd.DataFrame(rows)
