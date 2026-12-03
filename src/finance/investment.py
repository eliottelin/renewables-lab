"""Evaluate and stress-test an illustrative solar investment using real USD."""

from dataclasses import dataclass, replace
from decimal import Decimal

from src.finance.cases import CaseResult
from src.finance.financing import EquityAssumptions, finance_solar
from src.finance.returns import Returns, calculate_returns
from src.finance.solar import FixedPricePpa, SolarProject, value_solar


ZERO = Decimal(0)
MILLION = Decimal(1_000_000)


@dataclass(frozen=True)
class StorageAssumptions:
    power_mw: Decimal = Decimal(20)
    duration_hours: Decimal = Decimal(4)
    efficiency: Decimal = Decimal(".85")
    cycles_per_year: int = 250
    merchant_charge_share: Decimal = Decimal(".25")
    discharge_premium_usd_per_mwh: Decimal = Decimal(45)
    capex_usd_per_kwh: Decimal = Decimal(250)
    fixed_opex_usd_per_kw_year: Decimal = Decimal(10)
    operating_years: int = 15

    def __post_init__(self) -> None:
        positive = (self.power_mw, self.duration_hours, self.efficiency)
        nonnegative = (self.capex_usd_per_kwh, self.fixed_opex_usd_per_kw_year)
        if any(not value.is_finite() or value <= 0 for value in positive):
            raise ValueError("Battery power, duration and efficiency must be positive and finite.")
        if any(not value.is_finite() or value < 0 for value in nonnegative):
            raise ValueError("Battery costs must be finite and nonnegative.")
        if not self.merchant_charge_share.is_finite() or not 0 <= self.merchant_charge_share <= 1 or self.efficiency > 1:
            raise ValueError("Battery charging share and efficiency must be fractions up to one.")
        if not self.discharge_premium_usd_per_mwh.is_finite():
            raise ValueError("Battery discharge premium must be finite.")
        if type(self.cycles_per_year) is not int or not 0 <= self.cycles_per_year <= 365:
            raise ValueError("Battery cycles must be a whole number from zero to 365 per year.")
        if type(self.operating_years) is not int or self.operating_years < 1:
            raise ValueError("Battery operating life must be a positive whole number of years.")

    @property
    def charge_capacity_mwh(self) -> Decimal:
        return self.power_mw * self.duration_hours

    @property
    def capex_usd(self) -> Decimal:
        return self.charge_capacity_mwh * 1000 * self.capex_usd_per_kwh


@dataclass(frozen=True)
class InvestmentCase:
    name: str
    project: SolarProject
    equity: EquityAssumptions
    merchant_prices: tuple[Decimal, ...]
    price_source: str
    ppa: FixedPricePpa | None = None
    interconnection_cost_usd: Decimal = ZERO
    storage: StorageAssumptions | None = None

    def __post_init__(self) -> None:
        if not self.name.strip() or len(self.name) > 100:
            raise ValueError("Enter a case name of 1–100 characters.")
        if not self.price_source.strip():
            raise ValueError("Identify the source of the annual merchant price path.")
        if not self.interconnection_cost_usd.is_finite() or self.interconnection_cost_usd < 0:
            raise ValueError("Additional interconnection cost must be finite and nonnegative.")
        if self.storage is not None and self.storage.operating_years > self.project.operating_years:
            raise ValueError("Battery life must fit within the solar project's operating life.")
        if len(self.merchant_prices) != self.project.operating_years or not all(
            price.is_finite() for price in self.merchant_prices
        ):
            raise ValueError("Provide one finite merchant price per project operating year.")


@dataclass(frozen=True)
class StressAssumptions:
    capex_fraction: Decimal = Decimal(".20")
    merchant_price_usd_per_mwh: Decimal = Decimal(5)
    extra_interconnection_cost_usd: Decimal = Decimal(10_000_000)
    delay_years: int = 2
    lower_generation_fraction: Decimal = Decimal(".10")
    minimum_dscr: Decimal = Decimal("1.20")

    def __post_init__(self) -> None:
        fractions = (self.capex_fraction, self.lower_generation_fraction)
        if any(not value.is_finite() or not 0 <= value <= 1 for value in fractions):
            raise ValueError("Cost and generation changes must be finite fractions from zero to one.")
        amounts = (self.merchant_price_usd_per_mwh, self.extra_interconnection_cost_usd, self.minimum_dscr)
        if any(not value.is_finite() or value < 0 for value in amounts):
            raise ValueError("Price swing, upgrade cost and debt coverage must be finite and nonnegative.")
        if type(self.delay_years) is not int or not 0 <= self.delay_years <= 10:
            raise ValueError("Enter a delay of zero to ten whole years.")


@dataclass(frozen=True)
class StorageYear:
    calendar_year: int
    charged_mwh: Decimal
    discharged_mwh: Decimal
    displaced_merchant_sales_usd: Decimal
    discharge_sales_usd: Decimal
    fixed_opex_usd: Decimal

    @property
    def additional_sales_usd(self) -> Decimal:
        return self.discharge_sales_usd - self.displaced_merchant_sales_usd

    @property
    def incremental_cash_usd(self) -> Decimal:
        return self.additional_sales_usd - self.fixed_opex_usd


@dataclass(frozen=True)
class InvestmentValue:
    finance: CaseResult
    storage_years: tuple[StorageYear, ...] = ()

    @property
    def annual_sales_usd(self) -> tuple[Decimal, ...]:
        solar = self.finance.project.annual
        storage_sales = {year.calendar_year: year.additional_sales_usd for year in self.storage_years}
        return tuple(row.merchant_revenue_usd + row.ppa_revenue_usd + storage_sales.get(row.calendar_year, ZERO)
                     for row in solar)


@dataclass(frozen=True)
class Sensitivity:
    name: str
    assumption: str
    project_npv_usd: Decimal
    project_irr: Decimal | None


@dataclass(frozen=True)
class PriceCostCell:
    installed_cost_change: Decimal
    price_change_usd_per_mwh: Decimal
    project_npv_usd: Decimal


@dataclass(frozen=True)
class InvestmentScreen:
    case: InvestmentCase
    stresses: StressAssumptions
    base: InvestmentValue
    solar_only: InvestmentValue
    sensitivities: tuple[Sensitivity, ...]
    price_cost_cases: tuple[PriceCostCell, ...]
    combined_downside: Returns
    price_cost_interaction_usd: Decimal
    decision: str
    reasons: tuple[str, ...]
    delayed_price_source: str
    delayed_merchant_prices: tuple[Decimal, ...]


def value_investment(case: InvestmentCase) -> InvestmentValue:
    """Apply incremental interconnection and solar-charged storage economics."""
    solar = value_solar(case.project, case.merchant_prices, case.ppa)
    cost = solar.upfront_capex_usd + case.interconnection_cost_usd
    storage_years = []
    operations = list(solar.annual)
    battery = case.storage
    if battery is not None:
        cost += battery.capex_usd
        annual_charge_limit = battery.charge_capacity_mwh * battery.cycles_per_year
        fixed_opex = battery.power_mw * 1000 * battery.fixed_opex_usd_per_kw_year
        for index, row in enumerate(solar.annual[:battery.operating_years]):
            charge = min(row.merchant_mwh * battery.merchant_charge_share, annual_charge_limit)
            discharge = charge * battery.efficiency
            price = row.merchant_capture_price_usd_per_mwh
            cash = StorageYear(row.calendar_year, charge, discharge, charge * price,
                               discharge * (price + battery.discharge_premium_usd_per_mwh), fixed_opex)
            storage_years.append(cash)
            operating_cash = row.operating_cash_flow_usd + cash.incremental_cash_usd
            operations[index] = replace(
                row, operating_cash_flow_usd=operating_cash,
                present_value_usd=operating_cash / (1 + case.project.real_discount_rate) ** (index + 1),
            )
    valuation = replace(solar, upfront_capex_usd=cost, annual=tuple(operations),
                        npv_usd=sum((row.present_value_usd for row in operations), -cost))
    returns = calculate_returns(valuation.project_cash_flows, case.project.real_discount_rate)
    equity = finance_solar(valuation, case.equity)
    return InvestmentValue(CaseResult(valuation, returns, equity), tuple(storage_years))


def _screen_decision(base: InvestmentValue, downside: Returns, minimum_dscr: Decimal) -> tuple[str, tuple[str, ...]]:
    project = base.finance.project_returns
    equity = base.finance.equity
    reasons = tuple(label for label, failed in (
        ("Base project NPV is below zero.", project.npv_usd < 0),
        ("Base equity NPV is below zero.", equity.returns.npv_usd < 0),
    ) if failed)
    if reasons:
        return "Defer", reasons
    reasons = tuple(label for label, failed in (
        ("Base debt coverage falls below the entered hurdle.",
         equity.minimum_dscr is not None and equity.minimum_dscr < minimum_dscr),
        ("Combined downside project NPV is below zero.", downside.npv_usd < 0),
    ) if failed)
    if reasons:
        return "Revise", reasons
    return "Invest", ("Base project and equity NPVs clear zero, applicable debt coverage clears its hurdle, "
                      "and combined downside project NPV clears zero.",)


def screen_investment(
    case: InvestmentCase, stresses: StressAssumptions = StressAssumptions(), *,
    delayed_prices: tuple[Decimal, ...] | None = None,
) -> InvestmentScreen:
    """Revalue one-way, price-by-cost and combined downside scenarios."""
    base = value_investment(case)
    solar_only = value_investment(replace(case, storage=None)) if case.storage is not None else base
    base_npv = base.finance.project_returns.npv_usd
    project = case.project
    cost = stresses.capex_fraction
    price = stresses.merchant_price_usd_per_mwh
    lower_generation = project.pre_curtailment_capacity_factor * (1 - stresses.lower_generation_fraction)
    upgrade = case.interconnection_cost_usd + stresses.extra_interconnection_cost_usd
    delay = stresses.delay_years
    price_basis = "Operating-year price path reused"
    if delayed_prices is not None and delay:
        price_basis = "Annual price path realigned to delayed calendar years"
    delay_prices = delayed_prices if delayed_prices is not None and delay else case.merchant_prices
    delayed_project = replace(project, first_operating_year=project.first_operating_year + delay)

    def changed_case(base_case: InvestmentCase, capex_change: Decimal, price_change: Decimal) -> InvestmentCase:
        updated = replace(base_case.project, capex_usd_per_kw_ac=project.capex_usd_per_kw_ac * (1 + capex_change))
        return replace(base_case, project=updated,
                       merchant_prices=tuple(value + price_change for value in base_case.merchant_prices))

    def delayed_returns(delayed: InvestmentCase) -> Returns:
        project_cash = value_investment(delayed).finance.project.project_cash_flows
        # Build and upgrade costs are committed at the original COD. Only operating cash is deferred.
        return calculate_returns((project_cash[0], *((ZERO,) * delay), *project_cash[1:]), project.real_discount_rate)

    grid_returns = {(cost_step, price_step): value_investment(
        changed_case(case, cost_step * cost, price_step * price)
    ).finance.project_returns for cost_step in (-1, 0, 1) for price_step in (-1, 0, 1)
                    if (cost_step, price_step) != (0, 0)}
    grid_returns[0, 0] = base.finance.project_returns
    grid = tuple(PriceCostCell(cost_step * cost, price_step * price, grid_returns[cost_step, price_step].npv_usd)
                 for cost_step in (-1, 0, 1) for price_step in (-1, 0, 1))
    delayed = replace(case, project=delayed_project, merchant_prices=delay_prices)
    interconnection = value_investment(replace(case, interconnection_cost_usd=upgrade)).finance.project_returns
    performance = value_investment(replace(case, project=replace(
        project, pre_curtailment_capacity_factor=lower_generation
    ))).finance.project_returns
    downside = delayed_returns(changed_case(
        replace(delayed, project=replace(delayed_project, pre_curtailment_capacity_factor=lower_generation),
                interconnection_cost_usd=upgrade),
        cost, -price,
    ))
    changes = (
        ("Merchant price down", f"−${price:g}/MWh", grid_returns[0, -1]),
        ("Merchant price up", f"+${price:g}/MWh", grid_returns[0, 1]),
        ("Installed PV cost up", f"+{cost:.0%}", grid_returns[1, 0]),
        ("Installed PV cost down", f"−{cost:.0%}", grid_returns[-1, 0]),
        ("Interconnection overrun", f"+${stresses.extra_interconnection_cost_usd / MILLION:g}M", interconnection),
        ("Operating delay", f"+{delay} years", delayed_returns(delayed)),
        ("Lower solar generation", f"−{stresses.lower_generation_fraction:.0%}", performance),
    )
    sensitivities = tuple(sorted(
        (Sensitivity(name, assumption, returns.npv_usd, returns.irr) for name, assumption, returns in changes),
        key=lambda row: abs(row.project_npv_usd - base_npv), reverse=True,
    ))
    interaction = (grid_returns[1, -1].npv_usd - grid_returns[1, 0].npv_usd -
                   grid_returns[0, -1].npv_usd + base_npv)
    decision, reasons = _screen_decision(base, downside, stresses.minimum_dscr)
    return InvestmentScreen(case, stresses, base, solar_only, sensitivities, grid, downside, interaction,
                            decision, reasons, price_basis, delay_prices)
