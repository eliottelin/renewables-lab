"""Shared example assumptions and contract comparisons for the CLI and dashboard."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from src.finance.financing import EquityAssumptions, EquityValuation, TermLoan, finance_solar
from src.finance.returns import Returns, calculate_returns
from src.finance.solar import FixedPricePpa, SolarProject, Valuation, value_solar


EXAMPLE_PROJECT = SolarProject(
    first_operating_year=2030,
    operating_years=25,
    capacity_mw_ac=Decimal("100"),
    pre_curtailment_capacity_factor=Decimal("0.27"),
    curtailment_fraction=Decimal("0.03"),
    annual_degradation=Decimal("0.007"),
    capex_usd_per_kw_ac=Decimal("1920"),
    fixed_opex_usd_per_kw_ac_year=Decimal("25"),
    real_discount_rate=Decimal("0.08"),
)
EXAMPLE_EQUITY = EquityAssumptions(
    real_discount_rate=Decimal("0.10"),
    cash_tax_rate=Decimal("0.25"),
    depreciation_years=25,
    loan=TermLoan(Decimal("0.50"), Decimal("0.05"), 15),
)
EXAMPLE_PPA = FixedPricePpa(15, Decimal("0.70"), Decimal("40"))
MARKET_PRICES = {
    "Downside": (Decimal("14.01"), Decimal("8")),
    "Base": (Decimal("20"), Decimal("18")),
    "Upside": (Decimal("27"), Decimal("34")),
}
OFFTAKE = ("Merchant", "Partial PPA", "Full PPA")


@dataclass(frozen=True)
class Sp15SolarPrice:
    """Observed export-weighted regional price over Pacific delivery dates."""

    start: date
    end: date
    usd_per_mwh: Decimal

    @property
    def period(self) -> str:
        return f"{self.start:%b %d, %Y} to {self.end:%b %d, %Y}"


def capture_price_path(first_year: Decimal, year_ten: Decimal, operating_years: int) -> tuple[Decimal, ...]:
    """Move linearly through year ten and hold the year-ten price thereafter."""
    return tuple(
        first_year + (year_ten - first_year) * min(elapsed, 9) / 9
        for elapsed in range(operating_years)
    )


@dataclass(frozen=True)
class CaseResult:
    project: Valuation
    project_returns: Returns
    equity: EquityValuation


def evaluate_case(
    project: SolarProject,
    prices: tuple[Decimal, ...],
    ppa: FixedPricePpa | None,
    equity_assumptions: EquityAssumptions,
) -> CaseResult:
    operations = value_solar(project, prices, ppa)
    returns = calculate_returns(operations.project_cash_flows, project.real_discount_rate)
    return CaseResult(operations, returns, finance_solar(operations, equity_assumptions))
