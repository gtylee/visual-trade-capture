"""Deterministic checks kept separate from model extraction."""

from __future__ import annotations

from collections import Counter
from datetime import date

from app.schema import (
    AgreementStatus,
    Direction,
    ExtractionResult,
    ProductType,
    Trade,
    ValidationIssue,
)

SUPPORTED_CURRENCIES = {
    "AUD", "CAD", "CHF", "CNH", "CNY", "DKK", "EUR", "GBP", "HKD",
    "JPY", "NOK", "NZD", "SEK", "SGD", "USD",
}


def validate_trade(trade: Trade) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []

    def issue(field: str, message: str, severity: str = "warning") -> None:
        issues.append(ValidationIssue(severity=severity, field=field, message=message))

    if trade.notional is not None and trade.notional <= 0:
        issue("notional", "Notional must be greater than zero.", "error")
    if trade.notional_currency and trade.notional_currency.upper() not in SUPPORTED_CURRENCIES:
        issue("notional_currency", f"Unsupported currency: {trade.notional_currency}.", "error")
    if trade.currency_pair:
        parts = trade.currency_pair.upper().replace("-", "/").split("/")
        if len(parts) != 2 or any(code not in SUPPORTED_CURRENCIES for code in parts):
            issue("currency_pair", "Currency pair must contain two supported currency codes.", "error")
        elif trade.notional_currency and trade.notional_currency.upper() not in parts:
            issue("notional_currency", "Notional currency is not one of the currency pair legs.")
    if trade.trade_date and trade.settlement_date and trade.settlement_date < trade.trade_date:
        issue("settlement_date", "Settlement date is earlier than trade date.", "error")
    if trade.trade_date and trade.effective_date and trade.effective_date < trade.trade_date:
        issue("effective_date", "Effective date is earlier than trade date.", "error")
    if trade.maturity_date and trade.effective_date and trade.maturity_date <= trade.effective_date:
        issue("maturity_date", "Maturity date must be after the effective date.", "error")
    if trade.maturity_date and trade.trade_date and trade.maturity_date <= trade.trade_date:
        issue("maturity_date", "Maturity date must be after the trade date.", "error")

    required: dict[ProductType, tuple[str, ...]] = {
        ProductType.FX_SPOT: ("currency_pair", "notional", "notional_currency", "price_rate_spread", "trade_date", "settlement_date", "counterparty"),
        ProductType.FX_FORWARD: ("currency_pair", "notional", "notional_currency", "price_rate_spread", "trade_date", "maturity_date", "counterparty"),
        ProductType.FX_SWAP: ("currency_pair", "notional", "notional_currency", "trade_date", "counterparty"),
        ProductType.INTEREST_RATE_SWAP: ("instrument", "notional", "notional_currency", "price_rate_spread", "trade_date", "effective_date", "maturity_date", "counterparty"),
    }
    if trade.agreement_status == AgreementStatus.AGREED:
        for name in required[trade.product_type]:
            value = getattr(trade, name)
            if value is None or (isinstance(value, str) and not value.strip()):
                issue(name, f"Required {name} is missing from an agreed {trade.product_type.value}.")
        if trade.direction == Direction.UNKNOWN:
            issue("direction", "Direction is unresolved.")
        if trade.perspective.value == "unknown":
            issue("perspective", "Buyer/seller perspective is unresolved.")
        if trade.product_type == ProductType.INTEREST_RATE_SWAP and trade.direction not in {Direction.PAY_FIXED, Direction.RECEIVE_FIXED}:
            issue("direction", "Interest rate swap direction must specify pay-fixed or receive-fixed.")
        if trade.product_type in {ProductType.FX_SPOT, ProductType.FX_FORWARD, ProductType.FX_SWAP} and trade.direction not in {Direction.BUY, Direction.SELL}:
            issue("direction", "FX direction must specify buy or sell.")
        if trade.product_type == ProductType.FX_SWAP:
            leg_values: dict[str, dict[str, object]] = {}
            for leg in ("near_leg", "far_leg"):
                value = trade.extensions.get(leg)
                if not isinstance(value, dict):
                    issue(f"extensions.{leg}", f"FX swap {leg.replace('_', ' ')} terms are required.")
                else:
                    leg_values[leg] = value
                    for required_leg_field in ("date", "rate", "direction"):
                        if value.get(required_leg_field) in (None, ""):
                            issue(f"extensions.{leg}.{required_leg_field}", f"FX swap {leg.replace('_', ' ')} {required_leg_field} is missing.")
            if "near_leg" in leg_values and "far_leg" in leg_values:
                near = leg_values["near_leg"]
                far = leg_values["far_leg"]
                if near.get("direction") != trade.direction.value:
                    issue("extensions.near_leg.direction", "Trade direction must match the FX swap near-leg direction.")
                opposite = {"buy": "sell", "sell": "buy"}.get(str(near.get("direction")))
                if opposite and far.get("direction") != opposite:
                    issue("extensions.far_leg.direction", "FX swap far-leg direction must oppose its near leg.")
                try:
                    if date.fromisoformat(str(far.get("date"))) <= date.fromisoformat(str(near.get("date"))):
                        issue("extensions", "FX swap far date must be after its near date.", "error")
                except (TypeError, ValueError):
                    issue("extensions", "FX swap leg dates must use ISO YYYY-MM-DD format.")
        if trade.product_type == ProductType.FX_SPOT and trade.price_rate_spread is not None and trade.price_rate_spread <= 0:
            issue("price_rate_spread", "FX spot price must be greater than zero.", "error")
        if trade.product_type == ProductType.FX_FORWARD and trade.price_rate_spread is not None and trade.price_rate_spread <= 0:
            issue("price_rate_spread", "FX forward price must be greater than zero.", "error")

    for unresolved in trade.unresolved_fields:
        issue(unresolved, f"Field remains unresolved: {unresolved}.")
    return issues


def validate_extraction(result: ExtractionResult) -> tuple[ExtractionResult, list[ValidationIssue]]:
    all_issues: list[ValidationIssue] = []
    id_counts = Counter(trade.trade_id for trade in result.trades)
    signatures: Counter[tuple[object, ...]] = Counter()
    for trade in result.trades:
        issues = validate_trade(trade)
        if id_counts[trade.trade_id] > 1:
            issues.append(ValidationIssue(
                severity="error", field="trade_id", message=f"Duplicate trade identifier: {trade.trade_id}."))
        signature = (
            trade.product_type, trade.currency_pair or trade.instrument, trade.direction,
            trade.notional, trade.notional_currency, trade.price_rate_spread,
            trade.trade_date, trade.maturity_date, trade.settlement_date,
        )
        signatures[signature] += 1
        if signatures[signature] > 1:
            issues.append(ValidationIssue(
                severity="warning", field="trade", message="Possible duplicate trade economics in this extraction."))
        for entry in issues:
            entry.trade_id = trade.trade_id
        warnings = [entry.message for entry in issues if entry.severity != "error"]
        trade.validation_warnings = list(dict.fromkeys([*trade.validation_warnings, *warnings]))
        all_issues.extend(issues)
    result.validation_warnings = list(dict.fromkeys(
        [*result.validation_warnings, *(entry.message for entry in all_issues)]
    ))
    return result, all_issues
