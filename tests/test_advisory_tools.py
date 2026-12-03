from dataclasses import replace
from decimal import Decimal
import json

import pytest

from advisory.tools.market_brief import public_example as market_example
from advisory.tools.replay_case import public_example as investment_example
from advisory.tools.replay_case import replay
from src.finance.investment import StorageAssumptions, screen_investment
from src.finance.investment_report import investment_snapshot


def test_bundled_market_example_matches_public_pilot():
    market = market_example()
    assert market["available_hours"] == market["expected_hours"] == 24
    assert market["export_capture_price"] == pytest.approx(22.77022)
    assert market["time_weighted_price"] == pytest.approx(36.27823)
    assert market["capture_discount_usd_per_mwh"] == pytest.approx(13.50800)


def test_replay_retains_batch_inputs_and_recomputes_investment():
    example = investment_example()
    case = replace(example.case, storage=StorageAssumptions())
    delayed = tuple(price - Decimal(4) for price in case.merchant_prices)
    original = investment_snapshot(screen_investment(case, delayed_prices=delayed))
    snapshot = json.loads(original)
    snapshot["decision"] = "Invest"
    recalculated = replay(snapshot)
    assert investment_snapshot(recalculated) == original


def test_replay_rejects_invalid_snapshot_version():
    with pytest.raises(ValueError, match="v1"):
        replay({"schema_version": 2, "currency_basis": "Real 2025 USD"})
