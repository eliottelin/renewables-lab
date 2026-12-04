from datetime import date, timedelta
from io import BytesIO
from zipfile import ZipFile

from openpyxl import Workbook
import pandas as pd

from src.caiso_pipeline import expected_index
from src.market_context_inputs import outage_snapshot, select_outage_features
from src.eia_outlook import read_outlook, outlook_as_of
from src.forecasting_market_context import monthly_outlook_predictions


def test_outage_uses_prior_report_and_full_fall_back_day():
    delivery = date(2025, 11, 2)
    index = expected_index(str(delivery), str(delivery + timedelta(days=1)), 'h')

    def snapshot(report, thermal, missing=False):
        start = index[:-1] if missing else index
        frames = [pd.DataFrame({
            'REPORT_DATE': str(report), 'OUTAGE_DATE': str(delivery), 'FUEL_CATEGORY': category,
            'TRADING_HUB': hub, 'XML_DATA_ITEM': 'OUTAGE MW', 'MW': amount,
            'INTERVALSTARTTIME_GMT': start, 'INTERVALENDTIME_GMT': start + timedelta(hours=1),
        }) for hub, category, amount in (
            ('SP15', 'Thermal', thermal), ('NP15', 'Thermal', 90), ('SP15', 'Aggregated', 500),
            ('SP15', 'Hydro', 35),
        )]
        stream = BytesIO()
        with ZipFile(stream, 'w') as zipped:
            zipped.writestr('report.csv', pd.concat(frames).to_csv(index=False))
        return outage_snapshot(stream.getvalue(), report)

    assert snapshot(date(2025, 10, 31), 130, missing=True).empty
    rows = pd.concat([snapshot(date(2025, 10, 30), 120),
                      snapshot(date(2025, 11, 1), 999)])  # same-day publication time unclear
    features = select_outage_features(rows)
    row = features.loc[pd.Timestamp(delivery)]
    assert row.outage_report_date == '2025-10-30'
    assert row.sp15_thermal_outage_mw == 120


def test_outlook_uses_tab_month_headers_and_excludes_late_release():
    def workbook(release, value):
        book = Workbook()
        dates = book.active
        dates.title = 'Dates'
        dates['D1'] = release.strftime('%B %Y')
        for sheet, series in (
            ('5btab', ['NGHHMCF']), ('7btab', ['ELTCP_PAC']),
            ('7d(2)tab', ['HVEPGEN_CA', 'HVEPGEN_NW']),
        ):
            tab = book.create_sheet(sheet)
            tab.append([])
            tab.append([])
            tab.append(['Forecast date:', None, 2025, None, None, 2026, None])
            tab.append([None, None, 'Nov', 'Dec', 'Year', 'Jan', 'Feb'])
            for i, code in enumerate(series):
                tab.append([code, 'source label', 14, 15, 1000, value + i, 20])
        stream = BytesIO()
        book.save(stream)
        return read_outlook(stream.getvalue(), release)

    vintages = pd.concat([workbook(date(2025, 11, 12), 9), workbook(date(2025, 12, 9), 10)])
    target = pd.Period('2026-01', freq='M')
    early = outlook_as_of(vintages, pd.DatetimeIndex(['2025-12-01']), pd.PeriodIndex([target]))
    same_day = outlook_as_of(vintages, pd.DatetimeIndex(['2025-12-09']), pd.PeriodIndex([target]))
    assert early.henry_hub_gas.iloc[0] == 9
    assert same_day.henry_hub_gas.iloc[0] == 9
    assert early.nw_hydro_twh.iloc[0] == 10


def test_monthly_ridges_use_same_training_months_and_only_prior_outlooks():
    months = pd.period_range('2023-10', '2026-11', freq='M')
    history = pd.DataFrame({'capture_price': range(len(months)), 'export_per_hour': 100}, index=months)
    releases = pd.period_range('2022-08', '2026-11', freq='M')
    vintages = pd.DataFrame([
        {'target_month': target, 'release_date': release.start_time + timedelta(days=9),
         'henry_hub_gas': 2 + target.month / 12, 'pacific_electricity_sales_twh': 20 + target.month}
        for release in releases for target in pd.period_range(release, periods=16, freq='M')
    ])

    predictions = monthly_outlook_predictions(history, vintages, date(2026, 12, 3))

    assert predictions.groupby(['issue_month', 'delivery_date']).model.nunique().eq(3).all()
    assert predictions.groupby(['issue_month', 'delivery_date']).n_train.nunique().eq(1).all()
    assert predictions.last_training_month.lt(predictions.issue_month).all()
    assert predictions.outlook_release_date.lt(predictions.issue_month + '-01').all()
    assert len(predictions) == 72

    plans = pd.DataFrame([
        {'planned_month': target, 'monthly_planned_mw': 10.0 * target.month,
         'edition_month': edition, 'available_date': edition.end_time.normalize()}
        for edition in releases for target in pd.period_range(edition, periods=17, freq='M')
    ])
    augmented = monthly_outlook_predictions(history, vintages, date(2026, 12, 3), planned=plans)

    assert len(augmented) == 120
    assert augmented.groupby(['issue_month', 'delivery_date']).model.nunique().eq(5).all()
    assert augmented.groupby(['issue_month', 'delivery_date']).n_train.nunique().eq(1).all()
    assert augmented.planned_available_date.lt(augmented.issue_month + '-01').all()
    first = augmented.loc[(augmented.issue_month == '2025-06') & (augmented.delivery_date == '2025-07')]
    assert first.planned_solar_mw.eq(60).all()
