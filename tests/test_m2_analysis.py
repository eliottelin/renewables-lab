import io
import zipfile

import numpy as np
import pandas as pd
import pytest

from src.m2_analysis import price_benchmarks, add_benchmark, capture_table, negative_exposure
from src.m2_data import parse_demand, parse_other_hubs
from src.caiso_pipeline import expected_index


def test_duration_weighted_benchmark_hand_example():
    ordinary, weighted = price_benchmarks([10, 30], [1, 3])
    assert ordinary == 20
    assert weighted == 25
    assert price_benchmarks([-20, 40], [1, 1]) == (10, 10)


@pytest.mark.parametrize("benchmark", [-10, 0, 0.5, 1])
def test_unstable_or_negative_benchmark_keeps_dollar_difference_only(benchmark):
    result = add_benchmark({"export_capture_price": -2}, [benchmark]*2, [1,1])
    assert result["capture_discount_usd_per_mwh"] == benchmark+2
    assert np.isnan(result["capture_ratio"])
    assert result["ratio_status"] != "ok"


def test_discount_premium_and_negative_capture_price():
    result = add_benchmark({"export_capture_price": -5}, [20,20], [1,1])
    assert result["capture_discount_usd_per_mwh"] == 25
    assert result["capture_ratio"] == -0.25
    assert result["capture_discount_pct"] == 125
    premium = add_benchmark({"export_capture_price": 30}, [20], [1])
    assert premium["capture_discount_usd_per_mwh"] == -10


def test_missing_benchmark_never_uses_remaining_prices():
    assert all(np.isnan(v) for v in price_benchmarks([20,np.nan],[1,1]))


def make_day(day, end):
    index=expected_index(day,end,"h")
    frame=pd.DataFrame(index=index)
    for technology in ['solar','wind']:
        frame[f'{technology}_mwh_export']=10.0
        frame[f'{technology}_mwh_import']=0.0
        frame[f'{technology}_mwh_signed']=10.0
    for hub in ['SP15','NP15','ZP26']:
        frame[hub]=20.0
    return frame


def test_capture_and_negative_exposure_conserve_value():
    frame=make_day('2025-06-01','2025-06-02')
    frame.iloc[0,frame.columns.get_loc('SP15')]=-20
    result=capture_table(frame,'daily')
    solar=result.loc[result.hub.eq('SP15') & result.technology.eq('solar')].iloc[0]
    assert solar.export_capture_price == pytest.approx((-20+23*20)/24)
    exposure=negative_exposure(frame)
    row=exposure.loc[exposure.hub.eq('SP15') & exposure.technology.eq('solar')].iloc[0]
    assert row.negative_price_value_usd == -200
    assert row.zero_price_floor_uplift_usd_per_mwh == pytest.approx(200/240)


def test_daily_dst_benchmark_has_25_hours_and_missing_capture_guard():
    frame=make_day('2025-11-02','2025-11-03')
    frame.iloc[1,frame.columns.get_loc('solar_mwh_export')]=np.nan
    table=capture_table(frame,'daily')
    assert table.expected_hours.eq(25).all()
    solar=table.loc[table.technology.eq('solar')]
    assert solar.status.eq('incomplete').all()
    assert solar.time_weighted_price.eq(20).all()
    assert solar.capture_discount_usd_per_mwh.isna().all()


def test_demand_ambiguous_rows_are_quarantined():
    times=pd.date_range('2025-11-02',periods=288,freq='5min').strftime('%H:%M')
    body=pd.DataFrame({'Time':times,'Current demand':30000}).to_csv(index=False).encode()
    series,details=parse_demand(body,'2025-11-02')
    assert len(series)==276
    assert details['unidentified_time_rows']==12


def test_partial_year_cannot_be_mislabeled_a_complete_season():
    with pytest.raises(ValueError,match='full expected 2025'):
        capture_table(make_day('2025-06-01','2025-06-02'),'seasonal')


def test_other_hub_parser_rejects_duplicate_prices():
    rows=pd.DataFrame({'NODE':['TH_NP15_GEN-APND','TH_ZP26_GEN-APND'],
                       'MARKET_RUN_ID':'DAM','LMP_TYPE':'LMP','MW':[-10,20],
                       'INTERVALSTARTTIME_GMT':'2025-06-01T07:00:00Z',
                       'INTERVALENDTIME_GMT':'2025-06-01T08:00:00Z'})
    def zipped(frame):
        stream=io.BytesIO()
        with zipfile.ZipFile(stream,'w') as z: z.writestr('prices.csv',frame.to_csv(index=False))
        return stream.getvalue()
    result=parse_other_hubs(zipped(rows),'2025-06-01','2025-06-02')
    assert result.NP15.iloc[0]==-10
    with pytest.raises(ValueError,match='Duplicate'):
        parse_other_hubs(zipped(pd.concat([rows,rows.iloc[:1]])),'2025-06-01','2025-06-02')
