"""Illustrative energy value sensitivity with explicit units and signed prices."""

from dataclasses import dataclass
from decimal import Decimal


HOURS_PER_YEAR = Decimal('8760')


@dataclass(frozen=True)
class Scenario:
    capacity_mw_ac: Decimal
    net_capacity_factor: Decimal
    price_usd_mwh: Decimal
    annual_export_mwh: Decimal
    gross_energy_value_usd: Decimal


def energy_value(capacity_mw_ac: Decimal, net_capacity_factor: Decimal,
                 price_usd_mwh: Decimal) -> Scenario:
    """Apply a constant scenario price to annual net exported energy."""
    if not all(value.is_finite() for value in (capacity_mw_ac, net_capacity_factor, price_usd_mwh)):
        raise ValueError('Scenario inputs must be finite.')
    if capacity_mw_ac <= 0:
        raise ValueError('AC capacity must be positive.')
    if not 0 <= net_capacity_factor <= 1:
        raise ValueError('Net capacity factor must be between 0 and 1.')
    exports = capacity_mw_ac * HOURS_PER_YEAR * net_capacity_factor
    return Scenario(capacity_mw_ac, net_capacity_factor, price_usd_mwh, exports, exports * price_usd_mwh)
