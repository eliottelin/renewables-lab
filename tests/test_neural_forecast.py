from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from src.caiso_pipeline import expected_index
from src.forecasting_weather import HOUR_FEATURES
from src.hourly_forecast_blocks import capture_output, pack_days, training_indices


def hourly_day(day):
    next_day = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
    frame = pd.DataFrame(1.0, index=expected_index(day, next_day, 'h'), columns=pd.Index(HOUR_FEATURES))
    frame['delivery_date'] = day
    frame['actual_price'] = -20.0
    frame['actual_solar'] = 10.0
    return frame


def test_pack_days_keeps_exact_pacific_dst_hours_and_checks_grid():
    spring = hourly_day('2026-03-08')
    fall = hourly_day('2026-11-01')
    blocks = pack_days(pd.concat([fall, spring]))
    assert blocks.valid_hours.sum(axis=1).tolist() == [23, 25]
    repeated = fall.index[fall.index.tz_convert('America/Los_Angeles').hour == 1]
    assert len(repeated) == 2
    with pytest.raises(ValueError, match='grid'):
        pack_days(fall.drop(repeated[0]))


def test_training_respects_cutoff_and_excludes_incomplete_outcomes():
    incomplete = hourly_day('2026-01-02')
    incomplete.loc[incomplete.index[0], 'actual_solar'] = np.nan
    blocks = pack_days(pd.concat([hourly_day('2024-12-31'), hourly_day('2025-01-01'),
                                 incomplete, hourly_day('2026-01-03'), hourly_day('2026-01-04')]))
    dates = blocks.dates[training_indices(blocks, date(2026, 1, 3))]
    assert dates.strftime('%Y-%m-%d').tolist() == ['2025-01-01', '2026-01-03']


def test_capture_keeps_signed_prices_masks_padding_and_flags_fallback():
    components = np.array([[[-20, 5], [30, 2], [100, 100], [50, 100]],
                           [[-10, -5], [30, 0], [100, 10], [50, 100]]])
    valid = np.array([[True, True, True, False]] * 2)
    night = np.array([[False, False, True, False]] * 2)
    capture, hourly, fallback = capture_output(components, valid, night, np.array([9.0, 17.0]))
    np.testing.assert_allclose(capture, [-40 / 7, 17])
    np.testing.assert_array_equal(hourly[:, :, 1], [[5, 2, 0, 0], [0, 0, 0, 0]])
    assert fallback.tolist() == [False, True]


@pytest.mark.parametrize('architecture', ['cnn', 'gru', 'transformer'])
def test_hourly_architecture_cannot_read_values_in_padding(architecture):
    torch = pytest.importorskip('torch')
    from src.neural_forecast import ARCHITECTURES

    torch.set_num_threads(1)
    torch.manual_seed(2025)
    model = ARCHITECTURES[architecture](3).eval()
    mask = torch.tensor([[True] * 23 + [False] * 2, [True] * 25])
    original = torch.randn(2, 25, 3)
    changed = original.clone()
    changed[0, 23:] = 10000
    with torch.no_grad():
        first, second = model(original, mask), model(changed, mask)
    assert first.shape == (2, 25, 2)
    torch.testing.assert_close(first, second)
    assert first[0, 23:].count_nonzero().item() == 0


def test_epoch_observer_preserves_final_predictions(monkeypatch):
    torch = pytest.importorskip('torch')
    from src import neural_forecast

    torch.set_num_threads(1)
    monkeypatch.setattr(neural_forecast, 'EPOCHS', 3)
    blocks = pack_days(pd.concat([hourly_day(f'2026-01-0{i}') for i in range(1, 5)]))
    train, test = np.arange(3), np.array([3])
    ordinary = neural_forecast.fit_neural(blocks, train, test)
    observed = {}

    def record(epoch, train_curve, test_curve):
        assert train_curve.shape == (3, 25, 2)
        observed[epoch] = test_curve

    traced = neural_forecast.fit_neural(blocks, train, test, on_epoch=record)
    assert list(observed) == [1, 2, 3]
    assert not np.array_equal(observed[1], observed[3])
    np.testing.assert_array_equal(traced, ordinary)
    np.testing.assert_array_equal(observed[3], ordinary)
