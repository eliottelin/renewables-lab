"""Annual real-dollar cash flows for a standalone utility-scale solar project."""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class SolarProject:
    first_operating_year: int
    operating_years: int
    capacity_mw_ac: Decimal
    pre_curtailment_capacity_factor: Decimal
    curtailment_fraction: Decimal
    annual_degradation: Decimal
    capex_usd_per_kw_ac: Decimal
    fixed_opex_usd_per_kw_ac_year: Decimal
    real_discount_rate: Decimal

    def __post_init__(self) -> None:
        if type(self.first_operating_year) is not int or type(self.operating_years) is not int:
            raise ValueError("Provide whole numbers for the first operating year and project life.")
        if not 1 <= self.first_operating_year <= 9999 or self.operating_years < 1:
            raise ValueError("Provide a valid first operating year and a positive life.")
        if self.first_operating_year + self.operating_years - 1 > 9999:
            raise ValueError("The last operating year must be a valid calendar year.")

        for name in (
            "capacity_mw_ac", "capex_usd_per_kw_ac",
            "fixed_opex_usd_per_kw_ac_year", "real_discount_rate",
        ):
            value = getattr(self, name)
            if not value.is_finite() or value < 0:
                raise ValueError(f"{name} must be finite and nonnegative.")
        if self.capacity_mw_ac == 0:
            raise ValueError("AC capacity must be positive.")

        for name in ("pre_curtailment_capacity_factor", "curtailment_fraction", "annual_degradation"):
            value = getattr(self, name)
            if not value.is_finite() or not 0 <= value <= 1:
                raise ValueError(f"{name} must be a fraction between zero and one.")
        if self.annual_degradation == 1:
            raise ValueError("Annual degradation must be below 100%.")


@dataclass(frozen=True)
class FixedPricePpa:
    """Pay-as-produced PPA for a share of exported MWh from the first year."""

    term_years: int
    export_share: Decimal
    real_price_usd_per_mwh: Decimal

    def __post_init__(self) -> None:
        if type(self.term_years) is not int or self.term_years < 1:
            raise ValueError("The PPA term must be a positive whole number of years.")
        if not self.export_share.is_finite() or not 0 < self.export_share <= 1:
            raise ValueError("The PPA export share must be above zero and at most one.")
        if not self.real_price_usd_per_mwh.is_finite():
            raise ValueError("The PPA price must be finite.")


@dataclass(frozen=True)
class AnnualCashFlow:
    calendar_year: int
    generation_mwh: Decimal
    curtailed_mwh: Decimal
    exports_mwh: Decimal
    contracted_mwh: Decimal
    merchant_mwh: Decimal
    merchant_capture_price_usd_per_mwh: Decimal
    ppa_revenue_usd: Decimal
    merchant_revenue_usd: Decimal
    fixed_opex_usd: Decimal
    operating_cash_flow_usd: Decimal
    present_value_usd: Decimal


@dataclass(frozen=True)
class Valuation:
    upfront_capex_usd: Decimal
    annual: tuple[AnnualCashFlow, ...]
    npv_usd: Decimal

    @property
    def project_cash_flows(self) -> tuple[Decimal, ...]:
        """Undiscounted pre-tax project cash, starting with the installed cost at COD."""
        return (-self.upfront_capex_usd, *(row.operating_cash_flow_usd for row in self.annual))


def simple_payback_thresholds(valuation: Valuation, *, for_ppa: bool) -> tuple[Decimal, Decimal | None]:
    """Return the maximum upfront cost and minimum fixed sales price for simple payback."""
    cumulative_cash = other_cash = adjustable_mwh = cost_limit = Decimal(0)
    price_floor = None
    for year in valuation.annual:
        cumulative_cash += year.operating_cash_flow_usd
        cost_limit = max(cost_limit, cumulative_cash)
        # Change one price while holding the other sales and operating costs fixed.
        adjustable_mwh += year.contracted_mwh if for_ppa else year.merchant_mwh
        other_cash += (year.merchant_revenue_usd if for_ppa else year.ppa_revenue_usd) - year.fixed_opex_usd
        if adjustable_mwh > 0:
            price = (valuation.upfront_capex_usd - other_cash) / adjustable_mwh
            price_floor = price if price_floor is None else min(price_floor, price)
    return cost_limit, price_floor


def value_solar(
    project: SolarProject,
    merchant_capture_prices: tuple[Decimal, ...],
    ppa: FixedPricePpa | None = None,
) -> Valuation:
    """Value annual cash flows at COD in constant dollars, before debt and taxes."""
    if len(merchant_capture_prices) != project.operating_years:
        raise ValueError("Supply one merchant capture price for each operating year.")
    if not all(price.is_finite() for price in merchant_capture_prices):
        raise ValueError("Merchant capture prices must be finite.")
    if ppa and ppa.term_years > project.operating_years:
        raise ValueError("The PPA term exceeds the project operating life.")

    capacity_kw_ac = project.capacity_mw_ac * 1000
    upfront_capex = capacity_kw_ac * project.capex_usd_per_kw_ac
    fixed_opex = capacity_kw_ac * project.fixed_opex_usd_per_kw_ac_year
    first_year_generation = project.capacity_mw_ac * 8760 * project.pre_curtailment_capacity_factor
    annual = []
    for elapsed, price in enumerate(merchant_capture_prices):
        generation = first_year_generation * (1 - project.annual_degradation) ** elapsed
        curtailed = generation * project.curtailment_fraction
        exported = generation - curtailed
        contracted = Decimal(0)
        ppa_revenue = Decimal(0)
        if ppa is not None and elapsed < ppa.term_years:
            contracted = exported * ppa.export_share
            ppa_revenue = contracted * ppa.real_price_usd_per_mwh

        merchant = exported - contracted
        merchant_revenue = merchant * price
        operating_cash = ppa_revenue + merchant_revenue - fixed_opex
        present_value = operating_cash / (1 + project.real_discount_rate) ** (elapsed + 1)
        annual.append(AnnualCashFlow(
            calendar_year=project.first_operating_year + elapsed,
            generation_mwh=generation,
            curtailed_mwh=curtailed,
            exports_mwh=exported,
            contracted_mwh=contracted,
            merchant_mwh=merchant,
            merchant_capture_price_usd_per_mwh=price,
            ppa_revenue_usd=ppa_revenue,
            merchant_revenue_usd=merchant_revenue,
            fixed_opex_usd=fixed_opex,
            operating_cash_flow_usd=operating_cash,
            present_value_usd=present_value,
        ))
    npv = sum(row.present_value_usd for row in annual) - upfront_capex
    return Valuation(upfront_capex, tuple(annual), npv)
