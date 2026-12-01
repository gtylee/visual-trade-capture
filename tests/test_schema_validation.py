from datetime import date
from decimal import Decimal

from app.scenarios import SCENARIOS
from app.schema import Direction, ProductType, Trade, AgreementStatus
from app.validation import validate_extraction, validate_trade


def test_decimal_serializes_without_float_rounding():
    scenario = next(item for item in SCENARIOS if item["id"] == "fx-spot-01")
    encoded = scenario["expected"].model_dump(mode="json")
    assert encoded["trades"][0]["notional"] == "1000000"
    assert encoded["trades"][0]["price_rate_spread"] == "1.08420"


def test_fx_spot_schema_and_deterministic_validation():
    trade = Trade(
        trade_id="T-1", product_type=ProductType.FX_SPOT, currency_pair="EUR/USD",
        direction=Direction.BUY, notional=Decimal("1000000"), notional_currency="EUR",
        price_rate_spread=Decimal("1.08420"), trade_date=date(2026, 12, 1),
        settlement_date=date(2026, 12, 3), agreement_status=AgreementStatus.AGREED,
    )
    assert not [item for item in validate_trade(trade) if item.severity == "error"]


def test_rejects_negative_notional_and_duplicate_economics():
    scenario = next(item for item in SCENARIOS if item["id"] == "fx-spot-01")
    original = scenario["expected"].trades[0]
    invalid = original.model_copy(deep=True, update={"notional": Decimal("-1")})
    issues = validate_trade(invalid)
    assert any(item.field == "notional" and item.severity == "error" for item in issues)

    duplicate = scenario["expected"].model_copy(deep=True)
    duplicate.trades.append(duplicate.trades[0].model_copy(deep=True))
    _, duplicate_issues = validate_extraction(duplicate)
    assert any("Duplicate" in item.message for item in duplicate_issues)
