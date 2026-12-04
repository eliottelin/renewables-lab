from datetime import date, timedelta
from io import BytesIO
from zipfile import ZipFile

import pandas as pd
import pytest

from src.caiso_pipeline import expected_index
from src.net_load_inputs import cutoff_status, hourly_net_load


def report(frame: pd.DataFrame) -> bytes:
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        archive.writestr("forecast.csv", frame.to_csv(index=False))
    return output.getvalue()


def fixtures(day: date, market: str = "2DA") -> tuple[pd.DataFrame, pd.DataFrame]:
    index = expected_index(day.isoformat(), (day + timedelta(days=1)).isoformat(), "h")
    intervals = {"INTERVALSTARTTIME_GMT": index, "INTERVALENDTIME_GMT": index + pd.Timedelta(hours=1)}
    item = "SYS_FCST_2DA_MW" if market == "2DA" else "SYS_FCST_DA_MW"
    demand = pd.concat([
        pd.DataFrame({**intervals, "TAC_AREA_NAME": area, "MARKET_RUN_ID": market, "XML_DATA_ITEM": item, "MW": mw})
        for area, mw in (("CA ISO-TAC", 100), ("PGE-TAC", 500))
    ], ignore_index=True)
    renewables = pd.concat([
        pd.DataFrame({**intervals, "TRADING_HUB": hub, "RENEWABLE_TYPE": resource,
                      "MARKET_RUN_ID": "DAM", "XML_DATA_ITEM": "RENEW_FCST_DA_MW", "MW": mw})
        for hub in ("NP15", "SP15", "ZP26", "AVA_") for resource, mw in (("Solar", 35), ("Wind", 8))
    ], ignore_index=True)
    return demand, renewables


@pytest.mark.parametrize(("day", "hours"), [(date(2026, 3, 8), 23), (date(2026, 6, 1), 24), (date(2026, 11, 1), 25)])
def test_net_load_uses_only_caiso_scope_and_preserves_signed_values(day, hours):
    demand, renewables = fixtures(day)
    frame = hourly_net_load(report(demand), report(renewables), day, "2DA")
    assert len(frame) == frame.index.nunique() == hours
    assert str(frame.index.tz) == "UTC"
    assert frame.iloc[0].to_dict() == {
        "demand_forecast_mw": 100, "solar_forecast_mw": 105, "wind_forecast_mw": 24, "net_load_forecast_mw": -29,
    }


@pytest.mark.parametrize("change", ["missing", "duplicate", "wrong_market"])
def test_incomplete_or_ambiguous_forecast_is_rejected(change):
    day = date(2026, 6, 1)
    demand, renewables = fixtures(day, "DAM")
    if change == "missing":
        renewables = renewables.iloc[1:]
    elif change == "duplicate":
        renewables = pd.concat([renewables, renewables.iloc[[0]]])
    else:
        demand["MARKET_RUN_ID"] = "ACTUAL"
    with pytest.raises(ValueError):
        hourly_net_load(report(demand), report(renewables), day, "DAM")


def test_both_reports_need_a_timezone_aware_capture_by_pacific_cutoff():
    day = date(2026, 11, 2)
    early = {"retrieved_at_utc": "2026-11-01T15:59:59Z"}
    at_cutoff = {"retrieved_at_utc": "2026-11-01T16:00:00Z"}
    late = {"retrieved_at_utc": "2026-11-01T16:00:01Z", "last_modified": "2026-11-01T15:00:00Z"}
    unknown = {"retrieved_at_utc": "2026-11-01T15:00:00"}
    assert cutoff_status(day, [early, at_cutoff]) == "eligible"
    assert cutoff_status(day, [early, late]) == "unverified_at_cutoff"
    assert cutoff_status(day, [early, unknown]) == "unverified_at_cutoff"
