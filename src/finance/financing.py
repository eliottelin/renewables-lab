"""Apply a term loan and simplified cash taxes to the solar operating schedule."""

from dataclasses import dataclass
from decimal import Decimal

from src.finance.returns import Returns, calculate_returns
from src.finance.solar import Valuation


ZERO = Decimal(0)


@dataclass(frozen=True)
class TermLoan:
    """Loan at COD with level annual debt service in real dollars."""

    debt_share: Decimal
    real_interest_rate: Decimal
    term_years: int

    def __post_init__(self) -> None:
        if not self.debt_share.is_finite() or not 0 < self.debt_share < 1:
            raise ValueError("Debt share must be greater than zero and below 100%.")
        if not self.real_interest_rate.is_finite() or self.real_interest_rate < 0:
            raise ValueError("The real interest rate must be finite and nonnegative.")
        if type(self.term_years) is not int or self.term_years <= 0:
            raise ValueError("The loan term must be a positive whole number of years.")


@dataclass(frozen=True)
class EquityAssumptions:
    real_discount_rate: Decimal
    cash_tax_rate: Decimal
    depreciation_years: int
    loan: TermLoan | None = None

    def __post_init__(self) -> None:
        if not self.real_discount_rate.is_finite() or self.real_discount_rate < 0:
            raise ValueError("The real equity discount rate must be finite and nonnegative.")
        if not self.cash_tax_rate.is_finite() or not 0 <= self.cash_tax_rate <= 1:
            raise ValueError("The cash tax rate must be a fraction between zero and one.")
        if type(self.depreciation_years) is not int or self.depreciation_years <= 0:
            raise ValueError("The depreciation life must be a positive whole number of years.")


@dataclass(frozen=True)
class AnnualFinancing:
    calendar_year: int
    opening_debt_usd: Decimal
    interest_usd: Decimal
    debt_principal_paid_usd: Decimal
    debt_service_usd: Decimal
    closing_debt_usd: Decimal
    depreciation_usd: Decimal
    taxable_income_before_loss_floor_usd: Decimal
    cash_tax_usd: Decimal
    cash_available_for_debt_service_usd: Decimal
    dscr: Decimal | None
    equity_cash_flow_usd: Decimal


@dataclass(frozen=True)
class EquityValuation:
    debt_at_cod_usd: Decimal
    equity_at_cod_usd: Decimal
    annual: tuple[AnnualFinancing, ...]
    returns: Returns
    minimum_dscr: Decimal | None


def finance_solar(valuation: Valuation, assumptions: EquityAssumptions) -> EquityValuation:
    """Model debt, current-period cash taxes, and any required equity contributions."""
    loan = assumptions.loan
    if loan and loan.term_years > len(valuation.annual):
        raise ValueError("The loan term exceeds the project's operating life.")

    capex = valuation.upfront_capex_usd
    opening_debt = capex * loan.debt_share if loan else ZERO
    equity_at_cod = capex - opening_debt
    straight_line = capex / assumptions.depreciation_years
    balance = opening_debt
    payment = ZERO
    if loan:
        discount = 1 + loan.real_interest_rate
        annuity_factor = sum(discount ** -year for year in range(1, loan.term_years + 1))
        payment = opening_debt / annuity_factor

    annual = []
    for year, operations in enumerate(valuation.annual, start=1):
        starting_balance = balance
        interest = principal = ZERO
        if loan and year <= loan.term_years:
            interest = balance * loan.real_interest_rate
            principal = balance if year == loan.term_years else payment - interest
            balance -= principal
        debt_service = principal + interest

        depreciation = straight_line if year <= assumptions.depreciation_years else ZERO
        taxable_income = operations.operating_cash_flow_usd - depreciation - interest
        cash_tax = max(ZERO, taxable_income) * assumptions.cash_tax_rate
        cash_available = operations.operating_cash_flow_usd - cash_tax
        annual.append(AnnualFinancing(
            calendar_year=operations.calendar_year,
            opening_debt_usd=starting_balance,
            interest_usd=interest,
            debt_principal_paid_usd=principal,
            debt_service_usd=debt_service,
            closing_debt_usd=balance,
            depreciation_usd=depreciation,
            taxable_income_before_loss_floor_usd=taxable_income,
            cash_tax_usd=cash_tax,
            cash_available_for_debt_service_usd=cash_available,
            dscr=cash_available / debt_service if debt_service > 0 else None,
            equity_cash_flow_usd=cash_available - debt_service,
        ))
    equity_returns = calculate_returns(
        (-equity_at_cod, *(row.equity_cash_flow_usd for row in annual)),
        assumptions.real_discount_rate,
    )
    return EquityValuation(
        opening_debt, equity_at_cod, tuple(annual), equity_returns,
        min((row.dscr for row in annual if row.dscr is not None), default=None),
    )
