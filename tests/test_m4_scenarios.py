from decimal import Decimal as D
import pytest
from src.m4_scenarios import energy_value


def test_benchmark_and_solar_capture_use_same_exports():
    capture = energy_value(D(100), D('.25'), D('14.01'))
    flat = energy_value(D(100), D('.25'), D('27.53'))
    assert capture.annual_export_mwh == flat.annual_export_mwh == D(219000)
    assert capture.gross_energy_value_usd == D(3068190)
    assert flat.gross_energy_value_usd - capture.gross_energy_value_usd == D(2960880)


def test_negative_and_zero_price_keep_sign_and_export_energy():
    assert energy_value(D(100), D('.25'), D('-4.55')).gross_energy_value_usd == D(-996450)
    assert energy_value(D(100), D(0), D('-4.55')).gross_energy_value_usd == 0
    assert energy_value(D(100), D('.20'), D(0)).annual_export_mwh == D(175200)


@pytest.mark.parametrize('values', [('0', '.25', '14'), ('100', '1.01', '14'),
                                     ('100', '-.01', '14'), ('100', '.25', 'NaN')])
def test_invalid_inputs(values):
    with pytest.raises(ValueError):
        energy_value(*(D(value) for value in values))
