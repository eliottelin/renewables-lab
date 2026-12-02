import pandas as pd
import pytest

from src.market_value import period_values, summarize_periods


def example(exports, imports, prices):
    return pd.DataFrame({"solar_mwh_export": exports, "solar_mwh_import": imports,
                         "solar_mwh_signed": [a-b for a,b in zip(exports, imports)],
                         "lmp_usd_per_mwh": prices})


def test_hand_example_exports_and_paid_consumption():
    result = period_values(example([10, 0], [0, 1], [50, -20]), "solar", 2)
    assert result["export_value_usd"] == 500
    assert result["net_value_usd"] == 520
    assert result["export_capture_price"] == 50
    assert result["net_value_per_net_mwh"] == pytest.approx(520/9)


def test_negative_price_preserved_with_positive_exports():
    result = period_values(example([10], [0], [-20]), "solar", 1)
    assert result["export_capture_price"] == -20
    assert result["net_value_per_net_mwh"] == -20


@pytest.mark.parametrize("exports,imports,expected", [([0], [0], "nonpositive_net_exports"), ([10], [10], "nonpositive_net_exports"), ([10], [9.99], "near_cancellation"), ([0], [1], "nonpositive_net_exports")])
def test_zero_and_unstable_denominators(exports, imports, expected):
    result = period_values(example(exports, imports, [40]), "solar", 1)
    assert result["net_status"] == expected
    assert pd.isna(result["net_value_per_net_mwh"])
    if sum(exports) == 0:
        assert pd.isna(result["export_capture_price"])


def test_incomplete_period_never_reports_partial_capture_price():
    result = period_values(example([10, 20], [0, 0], [40, float("nan")]), "solar", 2)
    assert result["status"] == "incomplete"
    assert result["available_hours"] == 1
    assert pd.isna(result["export_capture_price"])


def test_partial_local_day_is_incomplete_and_dst_days_have_right_expected_hours():
    for start, end, expected in [("2025-03-09", "2025-03-10", 23), ("2025-11-02", "2025-11-03", 25)]:
        index = pd.date_range(pd.Timestamp(start,tz="America/Los_Angeles"),pd.Timestamp(end,tz="America/Los_Angeles"),freq="h",inclusive="left").tz_convert("UTC")
        frame = example([10]*len(index), [0]*len(index), [40]*len(index))
        frame.index = index
        for suffix in ["mwh_export", "mwh_import", "mwh_signed"]:
            frame[f"wind_{suffix}"] = frame[f"solar_{suffix}"]
        summary = summarize_periods(frame)
        assert summary.expected_hours.eq(expected).all()
        assert summary.status.eq("ok").all()
        incomplete = summarize_periods(frame.iloc[:-1])
        assert incomplete.status.eq("incomplete").all()


def test_whole_missing_interior_day_is_reported_not_skipped():
    index = pd.date_range("2025-06-01", "2025-06-04", tz="America/Los_Angeles", freq="h", inclusive="left").tz_convert("UTC")
    frame = example([10]*len(index), [0]*len(index), [40]*len(index))
    frame.index = index
    for suffix in ["mwh_export", "mwh_import", "mwh_signed"]:
        frame[f"wind_{suffix}"] = frame[f"solar_{suffix}"]
    frame = frame.loc[frame.index.tz_convert("America/Los_Angeles").day != 2]
    summary = summarize_periods(frame)
    missing = summary.loc[summary.period.eq("2025-06-02")]
    assert len(missing) == 2
    assert missing.status.eq("incomplete").all()
    assert missing.available_hours.eq(0).all()
