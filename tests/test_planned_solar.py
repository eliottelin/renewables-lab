from datetime import date
from io import BytesIO
from typing import cast

from openpyxl import Workbook
import pandas as pd

from src.planned_solar import PLANNED_SOLAR_MW, planned_solar_as_of, read_planned_solar


def test_planned_table_keeps_california_photovoltaic_nameplate_only():
    headers = ['Year', 'Month', 'Plant State', 'Energy Source Code', 'Prime Mover Code',
               'Plant ID', 'Generator ID', 'Nameplate Capacity (MW)', 'Net Summer Capacity (MW)']
    rows = [
        (2026, 7, 'CA', 'SUN', 'PV', 1, 'SOL', 100, 95),
        (2026, 7, 'CA', 'MWH', 'BA', 1, 'BAT', 200, 200),
        (2026, 7, 'CA', 'SUN', 'ST', 2, 'CSP', 300, 300),
        (2026, 7, 'AZ', 'SUN', 'PV', 3, 'AH', 400, 400),
        (2026, 9, 'CA', 'SUN', 'PV', 4, 'SOL', 50, 47),
        (5028, 5, 'VA', 'MWH', 'BA', 5, 'MAYB', 150, 150),
    ]
    source = BytesIO()
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.append(['Table 6.5. Planned U.S. Electric Generating Unit Additions'])
    sheet.append(headers)
    for row in rows:
        sheet.append(row)
    book.save(source)

    issue = cast(pd.Period, pd.Period('2026-06'))
    data = read_planned_solar(source.getvalue(), issue, date(2026, 6, 30))

    assert data.monthly_planned_mw.iloc[:3].tolist() == [100, 0, 50]
    assert data.planned_month.iloc[:3].tolist() == list(pd.period_range('2026-07', '2026-09', freq='M'))
    assert data.planned_month.max() == issue + 24


def test_planned_capacity_skips_future_vintages_and_delivery_month():
    months = pd.period_range('2026-05', '2026-10', freq='M')
    editions = pd.concat([
        pd.DataFrame({'planned_month': months, 'monthly_planned_mw': [70, 10, 40, 200, 250, 300],
                      'edition_month': pd.Period('2026-05'), 'available_date': pd.Timestamp('2026-05-31')}),
        pd.DataFrame({'planned_month': months, 'monthly_planned_mw': 999,
                      'edition_month': pd.Period('2026-06'), 'available_date': pd.Timestamp('2026-07-01')}),
    ])
    values = planned_solar_as_of(
        editions, pd.DatetimeIndex(['2026-05-31', '2026-06-01', '2026-07-01', '2026-07-02']),
        pd.PeriodIndex(['2026-08'] * 4, freq='M'),
    )

    assert pd.isna(values[PLANNED_SOLAR_MW].iloc[0])
    assert values[PLANNED_SOLAR_MW].iloc[1:].tolist() == [50, 40, 999]
    assert values.planned_edition.iloc[1:].tolist() == ['2026-05', '2026-05', '2026-06']
