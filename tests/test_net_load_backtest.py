from datetime import date, timedelta
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.caiso_pipeline import expected_index, sha256
from src.forecasting_extended import features
from src.forecasting_net_load import load_net_load_features, run_matched_backtest


def save_capture(root, day, capture, receipts, *, solar, net_load):
    directory = root / 'data/processed/net_load_audit' / day / '2DA' / capture
    directory.mkdir(parents=True)
    end = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
    index = expected_index(day, end, 'h')
    path = directory / 'hourly.parquet'
    pd.DataFrame({'solar_forecast_mw': solar, 'net_load_forecast_mw': net_load}, index=index).to_parquet(path)
    sources = [{'report': report, 'retrieved_at_utc': receipt} for report, receipt in zip(
        ('SLD_FCST', 'SLD_REN_FCST'), receipts,
    )]
    (directory / 'audit.json').write_text(json.dumps({
        'delivery_date': day, 'demand_market': '2DA', 'capture': capture, 'status': 'eligible',
        'sources': sources, 'hourly_sha256': sha256(path.read_bytes()),
        'hourly_file': path.relative_to(root).as_posix(),
    }))
    return path


def test_features_use_latest_eligible_pair_and_keep_both_fall_back_hours(tmp_path):
    day = '2026-11-01'
    solar = [0, 10, 30] + [0] * 22
    save_capture(tmp_path, day, 'early', ['2026-10-31T13:00Z'] * 2, solar=solar, net_load=900)
    eligible = save_capture(tmp_path, day, 'eligible', ['2026-10-31T14:59Z', '2026-10-31T15:00Z'],
                            solar=solar, net_load=[50, 50, -30] + [50] * 22)
    save_capture(tmp_path, day, 'late', ['2026-10-31T14:30Z', '2026-10-31T15:01Z'], solar=solar, net_load=800)

    frame, audit = load_net_load_features(tmp_path)

    assert audit['verified_forecast_days'] == 1
    assert frame.index.tolist() == [pd.Timestamp(day)]
    row = frame.iloc[0]
    assert Path(row.audit_file) == eligible.with_name('audit.json').relative_to(tmp_path)
    assert row.net_load_mean_mw == pytest.approx(46.8)
    assert row.net_load_min_mw == -30
    assert row.solar_weighted_net_load_mw == -10


def test_modified_hourly_file_is_rejected(tmp_path):
    path = save_capture(tmp_path, '2026-11-01', 'eligible', ['2026-10-31T14:00Z'] * 2, solar=10, net_load=80)
    path.write_bytes(b'changed')

    with pytest.raises(ValueError, match='checksum'):
        load_net_load_features(tmp_path)


def test_matched_comparison_waits_for_outcomes_then_scores_common_days():
    dates = pd.date_range('2025-01-01', periods=152)
    n = np.arange(len(dates))
    daily = features(pd.DataFrame({'actual': np.sin(n / 5) * 10, 'flat_price': 20, 'actual_export_mwh': 30}, index=dates))
    net = pd.DataFrame({'net_load_mean_mw': n - 50, 'net_load_min_mw': n - 60,
                        'solar_weighted_net_load_mw': (n % 7) * 10, 'audit_file': 'audit.json'}, index=dates)

    pending = run_matched_backtest(daily.iloc[:-1], net)
    result = run_matched_backtest(daily, net)

    assert pending['status'] == 'insufficient_data'
    assert pending['coverage']['matched_outcome_days'] == 151
    assert pending['coverage']['eligible_evaluation_days'] == 29
    assert pending['scores'] == []
    assert result['status'] == 'scored'
    predictions = pd.DataFrame(result['predictions'])
    assert predictions.groupby('delivery_date')['model'].nunique().eq(3).all()
    assert len(predictions) == 90
    assert predictions.delivery_date.min() == '2025-05-03'
    assert predictions.last_training_label.le(predictions.training_cutoff).all()
    assert predictions.groupby('delivery_date').n_train.nunique().eq(1).all()
    assert predictions.actual.lt(0).any()
    assert len(result['scores']) == 3
    assert len(result['low_net_load_scores']) == 3
