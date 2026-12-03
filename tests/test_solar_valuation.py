from dataclasses import replace
from decimal import Decimal

import pytest

from src.finance.financing import EquityAssumptions, TermLoan, finance_solar
from src.finance.returns import calculate_returns
from src.finance.solar import FixedPricePpa, SolarProject, simple_payback_thresholds, value_solar


@pytest.fixture
def project() -> SolarProject:
    return SolarProject(
        first_operating_year=2030,
        operating_years=2,
        capacity_mw_ac=Decimal("1"),
        pre_curtailment_capacity_factor=Decimal("0.5"),
        curtailment_fraction=Decimal("0.1"),
        annual_degradation=Decimal("0.1"),
        capex_usd_per_kw_ac=Decimal("50"),
        fixed_opex_usd_per_kw_ac_year=Decimal("10"),
        real_discount_rate=Decimal("0.1"),
    )


def test_hybrid_cash_flows_reconcile_by_hand(project: SolarProject) -> None:
    ppa = FixedPricePpa(1, Decimal("0.5"), Decimal("40"))
    result = value_solar(project, (Decimal("20"), Decimal("30")), ppa)
    first, second = result.annual

    assert result.upfront_capex_usd == 50_000
    assert (first.calendar_year, first.generation_mwh, first.curtailed_mwh) == (2030, 4380, 438)
    assert first.contracted_mwh == first.merchant_mwh == 1971
    assert first.exports_mwh == 3942
    assert first.ppa_revenue_usd == 78_840
    assert first.merchant_revenue_usd == 39_420
    assert first.fixed_opex_usd == 10_000
    assert first.operating_cash_flow_usd == 108_260

    assert second.calendar_year == 2031
    assert second.exports_mwh == Decimal("3547.8")
    assert second.ppa_revenue_usd == second.contracted_mwh == 0
    assert second.merchant_revenue_usd == 106_434
    assert result.npv_usd == (
        Decimal(108_260) / Decimal("1.1") + Decimal(96_434) / Decimal("1.21") - 50_000
    )


def test_negative_merchant_prices_and_full_ppa(project: SolarProject) -> None:
    prices = (Decimal("-5"), Decimal("-10"))
    merchant = value_solar(project, prices).annual[0]
    assert merchant.merchant_revenue_usd == -19_710
    assert merchant.operating_cash_flow_usd == -29_710
    ppa = FixedPricePpa(2, Decimal("1"), Decimal("50"))
    contracted = value_solar(project, prices, ppa).annual[0]
    assert contracted.merchant_mwh == 0
    assert contracted.ppa_revenue_usd == 197_100


def test_payback_thresholds_hold_other_contract_inputs_fixed(project: SolarProject) -> None:
    signed = (Decimal("20"), Decimal("-10"))
    merchant = value_solar(project, signed)
    capex, price = simple_payback_thresholds(merchant, for_ppa=False)
    assert capex == Decimal(68_840)  # Cash reaches its peak in year one.
    assert price == Decimal(70_000) / Decimal("7489.8")
    ppa = FixedPricePpa(1, Decimal("0.5"), Decimal("40"))
    hybrid = value_solar(project, signed, ppa)
    capex, price = simple_payback_thresholds(hybrid, for_ppa=True)
    assert capex == Decimal(108_260)
    assert price == Decimal(20_580) / Decimal(1971)
    zero_energy = value_solar(replace(project, curtailment_fraction=Decimal(1)), signed)
    assert simple_payback_thresholds(zero_energy, for_ppa=False) == (Decimal(0), None)


def test_rejects_incomplete_or_invalid_merchant_path(project: SolarProject) -> None:
    with pytest.raises(ValueError, match="each operating year"):
        value_solar(project, (Decimal("20"),))
    with pytest.raises(ValueError, match="must be finite"):
        value_solar(project, (Decimal("20"), Decimal("NaN")))
    with pytest.raises(ValueError, match="exceeds the project"):
        value_solar(project, (Decimal("20"), Decimal("25")), FixedPricePpa(3, Decimal("1"), Decimal("30")))


def test_rejects_invalid_project_and_contract_assumptions(project: SolarProject) -> None:
    with pytest.raises(ValueError, match="curtailment_fraction"):
        replace(project, curtailment_fraction=Decimal("1.01"))
    with pytest.raises(ValueError, match="degradation"):
        replace(project, annual_degradation=Decimal("1"))
    with pytest.raises(ValueError, match="export share"):
        FixedPricePpa(2, Decimal("1.01"), Decimal("30"))


def test_equity_cash_flow_tax_and_debt_match_hand_calculation(project: SolarProject) -> None:
    ppa = FixedPricePpa(1, Decimal("0.5"), Decimal("40"))
    operating = value_solar(project, (Decimal("20"), Decimal("30")), ppa)
    loan = TermLoan(Decimal("0.5"), Decimal("0.10"), 1)
    result = finance_solar(operating, EquityAssumptions(Decimal("0.10"), Decimal("0.25"), 2, loan))
    first, second = result.annual

    assert result.debt_at_cod_usd == result.equity_at_cod_usd == 25_000
    assert first.interest_usd == 2_500
    assert first.debt_principal_paid_usd == 25_000
    assert first.debt_service_usd == 27_500
    assert first.closing_debt_usd == second.opening_debt_usd == 0
    assert first.taxable_income_before_loss_floor_usd == 80_760
    assert first.cash_tax_usd == 20_190
    assert first.cash_available_for_debt_service_usd == 88_070
    assert first.dscr == result.minimum_dscr == Decimal(88_070) / Decimal(27_500)
    assert first.equity_cash_flow_usd == 60_570
    assert second.dscr is None
    assert second.equity_cash_flow_usd == Decimal("78575.50")
    assert result.returns.npv_usd == pytest.approx(
        Decimal(60_570) / Decimal("1.1") + Decimal("78575.50") / Decimal("1.21") - 25_000
    )


def test_level_payment_and_zero_interest_loan_repay_principal(project: SolarProject) -> None:
    operating = value_solar(project, (Decimal("20"), Decimal("30")))
    for rate in (Decimal(0), Decimal("0.10")):
        loan = TermLoan(Decimal("0.5"), rate, 2)
        result = finance_solar(operating, EquityAssumptions(Decimal("0.1"), Decimal(0), 2, loan))
        first, second = result.annual
        assert second.debt_service_usd == pytest.approx(first.debt_service_usd)
        assert first.interest_usd == Decimal(25_000) * rate
        assert second.interest_usd == first.closing_debt_usd * rate
        assert first.debt_principal_paid_usd + second.debt_principal_paid_usd == 25_000
        assert second.closing_debt_usd == 0


def test_losses_create_no_tax_credit_and_all_equity_has_no_dscr(project: SolarProject) -> None:
    operating = value_solar(project, (Decimal("-30"), Decimal("30")))
    result = finance_solar(operating, EquityAssumptions(Decimal(0), Decimal("0.2"), 1))
    first, second = result.annual
    assert first.cash_tax_usd == 0
    assert second.depreciation_usd == 0
    assert second.cash_tax_usd == second.taxable_income_before_loss_floor_usd * Decimal("0.2")
    assert first.dscr is second.dscr is result.minimum_dscr is None
    assert result.equity_at_cod_usd == operating.upfront_capex_usd
    loan = TermLoan(Decimal("0.5"), Decimal("0.10"), 3)
    with pytest.raises(ValueError, match="loan term exceeds"):
        finance_solar(operating, EquityAssumptions(Decimal(0), Decimal(0), 1, loan))


def test_returns_distinguish_negative_irr_and_absent_payback() -> None:
    positive = calculate_returns((Decimal(-100), Decimal(121)), Decimal("0.10"))
    assert positive.irr == pytest.approx(Decimal("0.21"))
    assert positive.npv_usd == pytest.approx(Decimal(10))
    assert positive.payback_years == Decimal(100) / Decimal(121)
    weak = calculate_returns((Decimal(-100), Decimal(81)), Decimal("0.10"))
    assert weak.irr == pytest.approx(Decimal("-0.19"))
    assert weak.payback_years is None
    assert calculate_returns((Decimal(-100), Decimal(-1)), Decimal(0)).irr is None
    changing = calculate_returns((Decimal(-100), Decimal(230), Decimal(-132)), Decimal("0.10"))
    assert changing.irr is None
    assert changing.payback_years == Decimal(100) / Decimal(230)
