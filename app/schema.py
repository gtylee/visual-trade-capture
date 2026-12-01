"""Canonical transport and extraction models.

Decimals serialize as JSON strings under Pydantic v2, avoiding float rounding in
the browser and in the encrypted envelope.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ProductType(StrEnum):
    FX_SPOT = "fx_spot"
    FX_FORWARD = "fx_forward"
    FX_SWAP = "fx_swap"
    INTEREST_RATE_SWAP = "interest_rate_swap"


class Direction(StrEnum):
    BUY = "buy"
    SELL = "sell"
    PAY_FIXED = "pay_fixed"
    RECEIVE_FIXED = "receive_fixed"
    UNKNOWN = "unknown"


class Perspective(StrEnum):
    SUBMITTING_PARTY = "submitting_party"
    COUNTERPARTY = "counterparty"
    UNKNOWN = "unknown"


class AgreementStatus(StrEnum):
    AGREED = "agreed"
    INDICATIVE = "indicative"
    CANCELLED = "cancelled"
    UNRESOLVED = "unresolved"


class EvidenceItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quote: str = ""
    source: str = "screenshot"
    confidence: float | None = Field(default=None, ge=0, le=1)


class Derivation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field: str
    value: str
    method: str
    inputs: list[str] = Field(default_factory=list)


class Trade(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trade_id: str
    product_type: ProductType
    instrument: str | None = None
    currency_pair: str | None = None
    direction: Direction = Direction.UNKNOWN
    perspective: Perspective = Perspective.UNKNOWN
    notional: Decimal | None = None
    notional_currency: str | None = None
    price_rate_spread: Decimal | None = None
    trade_date: date | None = None
    tenor: str | None = None
    effective_date: date | None = None
    maturity_date: date | None = None
    settlement_date: date | None = None
    counterparty: str | None = None
    agreement_status: AgreementStatus
    field_evidence: dict[str, EvidenceItem] = Field(default_factory=dict)
    unresolved_fields: list[str] = Field(default_factory=list)
    validation_warnings: list[str] = Field(default_factory=list)
    derivations: list[Derivation] = Field(default_factory=list)
    extensions: dict[str, Any] = Field(default_factory=dict)


class ExtractionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str = "1.0"
    provider: str = "mock"
    provider_metrics: dict[str, Any] = Field(default_factory=dict)
    trades: list[Trade] = Field(default_factory=list)
    no_trade_reason: str | None = None
    validation_warnings: list[str] = Field(default_factory=list)


class ValidationIssue(BaseModel):
    severity: str
    field: str
    message: str
    trade_id: str | None = None


class ExtractionRequest(BaseModel):
    scenario_id: str | None = None
    image_data_url: str | None = None
    transcript: str | None = None


class LinkRequest(BaseModel):
    extraction: ExtractionResult


class ConsumeRequest(BaseModel):
    token: str
