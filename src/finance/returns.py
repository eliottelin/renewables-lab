"""Return metrics for equally spaced annual cash flows, including year zero."""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Returns:
    npv_usd: Decimal
    irr: Decimal | None
    payback_years: Decimal | None


def _present_value(cash_flows: tuple[Decimal, ...], discount_factor: Decimal) -> Decimal:
    # Horner's method evaluates the discounted cash-flow polynomial without large powers.
    value = Decimal(0)
    for cash in reversed(cash_flows):
        value = cash + value * discount_factor
    return value


def _irr(cash_flows: tuple[Decimal, ...]) -> Decimal | None:
    signs = [cash > 0 for cash in cash_flows if cash != 0]
    # One sign change from outflows to inflows guarantees a unique root.
    if cash_flows[0] >= 0 or not signs[-1] or sum(a != b for a, b in zip(signs, signs[1:])) != 1:
        return None
    lower = Decimal(0)
    upper = Decimal(1)
    while _present_value(cash_flows, upper) < 0:
        lower = upper
        upper *= 2
    if lower == 0:
        lower = upper / 2
        while _present_value(cash_flows, lower) > 0:
            upper = lower
            lower /= 2
    for _ in range(120):
        middle = (lower + upper) / 2
        if middle in (lower, upper):
            break
        value = _present_value(cash_flows, middle)
        if value == 0:
            return 1 / middle - 1
        if value < 0:
            lower = middle
        else:
            upper = middle
    return 2 / (lower + upper) - 1


def _payback(cash_flows: tuple[Decimal, ...]) -> Decimal | None:
    balance = cash_flows[0]
    for year, cash in enumerate(cash_flows[1:], start=1):
        if balance < 0 <= balance + cash:
            return year - 1 - balance / cash
        balance += cash
    return None


def calculate_returns(cash_flows: tuple[Decimal, ...], real_discount_rate: Decimal) -> Returns:
    """Calculate NPV, conventional IRR, and first undiscounted payback."""
    if len(cash_flows) < 2 or not all(cash.is_finite() for cash in cash_flows):
        raise ValueError("Provide finite cash flows for year zero and at least one operating year.")
    if cash_flows[0] > 0:
        raise ValueError("Year-zero project or equity cash flow must be zero or an investment.")
    if not real_discount_rate.is_finite() or real_discount_rate < 0:
        raise ValueError("The real discount rate must be finite and nonnegative.")
    return Returns(
        _present_value(cash_flows, 1 / (1 + real_discount_rate)),
        _irr(cash_flows),
        _payback(cash_flows) if cash_flows[0] < 0 else None,
    )
