"""Independent energy/time examples and source failure cases for milestone M1."""

import io
import zipfile

import pandas as pd
import pytest
import requests

from src.caiso_pipeline import (
    HUB, TZ, RawCache, align_hourly, expected_index, parse_fuel, parse_prices,
)


def fuel_csv(times, solar=120):
    return pd.DataFrame({"Time": times, "Solar": solar, "Wind": 60}).to_csv(index=False).encode()


def price_zip(frame):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr("prices.csv", frame.to_csv(index=False))
    return stream.getvalue()


def one_day():
    index = expected_index("2025-06-01", "2025-06-02", "5min")
    fuel = pd.DataFrame({"Solar": 120.0, "Wind": 60.0}, index=index)
    prices = pd.DataFrame({"lmp_usd_per_mwh": 40.0}, index=expected_index("2025-06-01", "2025-06-02", "h"))
    return fuel, prices


def test_energy_conservation_and_hand_calculation():
    fuel, prices = one_day()
    fuel.iloc[:6, 0] = 60  # half an hour at 60 MW, half at 120 -> 90 MWh
    result = align_hourly(fuel, prices, "2025-06-01", "2025-06-02")
    assert result.solar_mwh.iloc[0] == pytest.approx(90)
    assert result.solar_mwh_signed.sum() == pytest.approx(90 + 23 * 120)
    assert result.wind_mwh.sum() == pytest.approx(24 * 60)
    assert result.solar_usable.all()


def test_missing_interval_and_missing_price_do_not_become_zero():
    fuel, prices = one_day()
    fuel = fuel.drop(fuel.index[2])
    prices = prices.drop(prices.index[1])
    result = align_hourly(fuel, prices, "2025-06-01", "2025-06-02")
    assert result.solar_observations.iloc[0] == 11
    assert pd.isna(result.solar_mwh_signed.iloc[0])
    assert not result.solar_zero_output.iloc[0]
    assert not result.price_available.iloc[1]
    assert not result.solar_usable.iloc[1]


def test_zero_negative_and_nonfinite_generation_remain_distinct():
    fuel, prices = one_day()
    fuel.iloc[:12, 0] = 0
    fuel.iloc[12, 0] = -12
    fuel.iloc[24, 0] = float("inf")
    prices.iloc[0, 0] = -20
    result = align_hourly(fuel, prices, "2025-06-01", "2025-06-02")
    assert result.solar_zero_output.iloc[0]
    assert result.negative_price.iloc[0]
    assert result.solar_mwh_signed.iloc[1] == pytest.approx(109)
    assert result.solar_negative_intervals.iloc[1] == 1
    assert result.solar_mwh_export.iloc[1] == pytest.approx(110)
    assert result.solar_mwh_import.iloc[1] == pytest.approx(1)
    assert result.solar_mwh.iloc[1] == pytest.approx(110)
    assert result.solar_usable.iloc[1]
    assert result.solar_observations.iloc[2] == 11
    assert pd.isna(result.solar_mwh_signed.iloc[2])


def test_export_import_split_precedes_hourly_netting():
    fuel, prices = one_day()
    fuel.iloc[:6, 0] = 120
    fuel.iloc[6:12, 0] = -12
    result = align_hourly(fuel, prices, "2025-06-01", "2025-06-02")
    assert result.solar_mwh_export.iloc[0] == pytest.approx(60)
    assert result.solar_mwh_import.iloc[0] == pytest.approx(6)
    assert result.solar_mwh_signed.iloc[0] == pytest.approx(54)


@pytest.mark.parametrize("day,end,hours", [("2025-03-09", "2025-03-10", 23), ("2025-11-02", "2025-11-03", 25)])
def test_dst_grid_and_constant_power_energy(day, end, hours):
    fine = expected_index(day, end, "5min")
    fuel = pd.DataFrame({"Solar": 120.0, "Wind": 60.0}, index=fine)
    prices = pd.DataFrame({"lmp_usd_per_mwh": 40.0}, index=expected_index(day, end, "h"))
    result = align_hourly(fuel, prices, day, end)
    assert len(result) == hours
    assert len(fine) == hours * 12
    assert result.solar_mwh.sum() == pytest.approx(hours * 120)
    assert result.index.is_unique


def test_raw_spring_placeholders_are_not_fabricated_energy():
    times = pd.date_range("2025-03-09", periods=288, freq="5min").strftime("%H:%M")
    raw = pd.DataFrame({"Time": times, "Solar": 120.0, "Wind": 60.0})
    raw.loc[raw.Time.str.startswith("02:"), ["Solar", "Wind"]] = float("nan")
    result, details = parse_fuel(raw.to_csv(index=False).encode(), "2025-03-09")
    assert len(result) == 276
    assert details["empty_or_missing_time_rows"] == 12
    assert result.index.equals(expected_index("2025-03-09", "2025-03-10", "5min"))


def test_raw_fall_single_ambiguous_hour_leaves_both_hours_missing():
    times = pd.date_range("2025-11-02", periods=288, freq="5min").strftime("%H:%M")
    fuel, details = parse_fuel(fuel_csv(times), "2025-11-02")
    prices = pd.DataFrame({"lmp_usd_per_mwh": 40.0}, index=expected_index("2025-11-02", "2025-11-03", "h"))
    result = align_hourly(fuel, prices, "2025-11-02", "2025-11-03")
    assert details["ambiguous_or_nonexistent_rows"] == 12
    assert len(result) == 25
    assert result.solar_complete.sum() == 23
    repeated = result.loc[result.interval_start_local.dt.hour.eq(1)]
    assert len(repeated) == 2
    assert repeated.solar_mwh_signed.isna().all()


def test_duplicate_fuel_is_rejected_instead_of_double_counted():
    with pytest.raises(ValueError, match="Duplicate"):
        parse_fuel(fuel_csv(["00:00", "00:00", "00:05"]), "2025-06-01")


def test_off_grid_fuel_is_rejected():
    with pytest.raises(ValueError, match="Off-grid"):
        parse_fuel(fuel_csv(["00:01", "00:05"]), "2025-06-01")


def test_price_parser_selects_total_not_sum_of_components():
    rows = pd.DataFrame({
        "INTERVALSTARTTIME_GMT": ["2025-06-01T07:00:00Z"] * 4,
        "INTERVALENDTIME_GMT": ["2025-06-01T08:00:00Z"] * 4,
        "NODE": HUB, "MARKET_RUN_ID": "DAM",
        "LMP_TYPE": ["LMP", "MCE", "MCC", "MCL"], "MW": [-5.0, 30.0, -34.0, -1.0],
    })
    result = parse_prices(price_zip(rows), "2025-06-01", "2025-06-02")
    assert result.lmp_usd_per_mwh.iloc[0] == -5
    assert str(result.index.tz) == "UTC"
    with pytest.raises(ValueError, match="Duplicate"):
        parse_prices(price_zip(pd.concat([rows, rows.iloc[:1]])), "2025-06-01", "2025-06-02")
    rows["NODE"] = "wrong node"
    with pytest.raises(ValueError, match="hub or market"):
        parse_prices(price_zip(rows), "2025-06-01", "2025-06-02")


def test_duplicate_or_naive_inputs_cannot_be_aligned():
    fuel, prices = one_day()
    with pytest.raises(ValueError, match="Duplicate"):
        align_hourly(pd.concat([fuel, fuel.iloc[:1]]), prices, "2025-06-01", "2025-06-02")
    fuel.index = fuel.index.tz_localize(None)
    with pytest.raises(ValueError, match="timezone-aware"):
        align_hourly(fuel, prices, "2025-06-01", "2025-06-02")


def test_persistent_http_failure_exhausts_retries(tmp_path, monkeypatch):
    cache = RawCache(tmp_path)
    calls = []
    class Response:
        status_code = 503
        headers = {}
        def raise_for_status(self):
            raise requests.HTTPError("503")
    def get(*args, **kwargs):
        calls.append(kwargs)
        return Response()
    monkeypatch.setattr(cache.session, "get", get)
    monkeypatch.setattr("src.caiso_pipeline.time.sleep", lambda _: None)
    with pytest.raises(requests.HTTPError):
        cache.fetch("bad.csv", "https://www.caiso.com/example")
    assert len(calls) == 3
    assert calls[0]["timeout"] == (10, 45)
    assert not (tmp_path / "bad.csv").exists()


def test_raw_cache_replay_and_corruption_detection(tmp_path, monkeypatch):
    cache = RawCache(tmp_path)
    body = fuel_csv(["00:00"])
    class Response:
        status_code = 200
        headers = {}
        content = body
        url = "https://www.caiso.com/example"
        def raise_for_status(self):
            pass
    monkeypatch.setattr(cache.session, "get", lambda *a, **k: Response())
    assert cache.fetch("fuel.csv", Response.url) == body
    replay = RawCache(tmp_path, offline=True)
    assert replay.fetch("fuel.csv", Response.url) == body
    (tmp_path / "fuel.csv").write_bytes(b"corrupted")
    with pytest.raises(ValueError, match="checksum"):
        replay.fetch("fuel.csv", Response.url)


def test_missing_offline_cache_is_explicit(tmp_path):
    with pytest.raises(FileNotFoundError, match="Not cached"):
        RawCache(tmp_path, offline=True).fetch("missing.csv", "https://www.caiso.com/example")


def test_rate_limit_retry_after_then_success(tmp_path, monkeypatch):
    cache = RawCache(tmp_path)
    waits = []
    class Response:
        url = "https://www.caiso.com/example"
        content = fuel_csv(["00:00"])
        def __init__(self, status):
            self.status_code = status
            self.headers = {"Retry-After": "7"} if status == 429 else {}
        def raise_for_status(self):
            if self.status_code >= 400:
                raise requests.HTTPError(str(self.status_code))
    responses = iter([Response(429), Response(200)])
    monkeypatch.setattr(cache.session, "get", lambda *a, **k: next(responses))
    monkeypatch.setattr("src.caiso_pipeline.time.sleep", waits.append)
    assert cache.fetch("fuel.csv", Response.url).startswith(b"Time,")
    assert 7 in waits


def test_http_404_is_not_retried(tmp_path, monkeypatch):
    cache = RawCache(tmp_path)
    calls = []
    class Response:
        status_code = 404
        def raise_for_status(self):
            raise requests.HTTPError("404")
    def get(*a, **k):
        calls.append(1)
        return Response()
    monkeypatch.setattr(cache.session, "get", get)
    with pytest.raises(requests.HTTPError, match="404"):
        cache.fetch("missing.csv", "https://www.caiso.com/example")
    assert len(calls) == 1


def test_oasis_xml_error_archive_is_not_price_data():
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr("error.xml", "<ERROR>no data</ERROR>")
    with pytest.raises(ValueError, match="error/no-data"):
        parse_prices(stream.getvalue(), "2025-06-01", "2025-06-02")


def test_wrong_price_interval_is_rejected():
    rows = pd.DataFrame({
        "INTERVALSTARTTIME_GMT": ["2025-06-01T07:00:00Z"],
        "INTERVALENDTIME_GMT": ["2025-06-01T07:05:00Z"],
        "NODE": HUB, "MARKET_RUN_ID": "DAM", "LMP_TYPE": "LMP", "MW": 40,
    })
    with pytest.raises(ValueError, match="not exactly one hour"):
        parse_prices(price_zip(rows), "2025-06-01", "2025-06-02")
