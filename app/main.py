"""FastAPI app for the local Visual Trade Capture demonstration."""

from __future__ import annotations

import os
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

from app.crypto import decrypt_envelope, encrypt_envelope, load_or_create_private_key, public_jwk
from app.extraction import extract
from app.scenarios import SCENARIOS, public_scenario
from app.schema import (
    AgreementStatus,
    ConsumeRequest,
    ExtractionRequest,
    ExtractionResult,
    LinkRequest,
)
from app.validation import validate_extraction

WEB = ROOT / "web"
app = FastAPI(
    title="Visual Trade Capture",
    version="0.1.0",
    description="Synthetic trade negotiation to human-reviewed demo ticket.",
)
app.mount("/static", StaticFiles(directory=WEB), name="static")
private_key = load_or_create_private_key()
DESTINATION = "visual-trade-booking"


def configured_ttl() -> int:
    try:
        ttl = int(os.getenv("DEEP_LINK_TTL_SECONDS", "300"))
    except ValueError as error:
        raise HTTPException(status_code=500, detail="DEEP_LINK_TTL_SECONDS must be an integer.") from error
    if ttl < 1 or ttl > 3600:
        raise HTTPException(status_code=500, detail="DEEP_LINK_TTL_SECONDS must be between 1 and 3600.")
    return ttl


@app.get("/", include_in_schema=False)
async def home() -> FileResponse:
    return FileResponse(WEB / "index.html")


@app.get("/ticket", include_in_schema=False)
async def ticket() -> FileResponse:
    return FileResponse(WEB / "ticket.html")


@app.get("/api/health")
async def health() -> dict[str, object]:
    return {
        "ok": True,
        "provider": os.getenv("EXTRACTION_PROVIDER", "mock"),
        "model": os.getenv("LLM_MODEL") or None,
        "scenario_count": len(SCENARIOS),
    }


@app.get("/api/scenarios")
async def scenarios() -> list[dict[str, object]]:
    return [public_scenario(scenario) for scenario in SCENARIOS]


@app.get("/api/public-key")
async def get_public_key() -> dict[str, object]:
    return {"destination": DESTINATION, "key": public_jwk(private_key)}


@app.post("/api/extract")
async def extract_trade(request: ExtractionRequest) -> dict[str, object]:
    try:
        result = await run_in_threadpool(extract, request)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    result, issues = validate_extraction(result)
    return {
        "extraction": result.model_dump(mode="json"),
        "issues": [issue.model_dump() for issue in issues],
        "latency_ms": result.provider_metrics.get("latency_ms"),
        "estimated_cost_usd": result.provider_metrics.get("estimated_cost_usd"),
    }


@app.post("/api/link")
async def create_deep_link(request: LinkRequest, http_request: Request) -> dict[str, str | int]:
    result, issues = validate_extraction(request.extraction.model_copy(deep=True))
    agreed = [trade for trade in result.trades if trade.agreement_status == AgreementStatus.AGREED]
    if not agreed:
        raise HTTPException(status_code=409, detail="No agreed trade is available to open as a draft ticket.")
    agreed_ids = {trade.trade_id for trade in agreed}
    blocking = [issue for issue in issues if issue.severity == "error"
                and (issue.trade_id is None or issue.trade_id in agreed_ids)]
    if blocking:
        raise HTTPException(status_code=422, detail={
            "message": "Deterministic validation found blocking errors.",
            "issues": [issue.model_dump() for issue in blocking],
        })
    result.trades = agreed
    now = int(time.time())
    ttl = configured_ttl()
    envelope = {
        "schema_version": "1.0",
        "destination": DESTINATION,
        "issued_at": now,
        "expires_at": now + ttl,
        "request_id": str(uuid.uuid4()),
        "payload": result.model_dump(mode="json"),
    }
    encrypted = encrypt_envelope(envelope, private_key)
    port = http_request.url.port or 8000
    return {"url": f"http://localhost:{port}/ticket#{encrypted}", "expires_at": envelope["expires_at"]}


@app.post("/api/consume")
async def consume_deep_link(request: ConsumeRequest) -> dict[str, object]:
    if len(request.token) > 500_000 or request.token.count(".") != 4:
        raise HTTPException(status_code=400, detail="Malformed JWE compact payload.")
    try:
        envelope = decrypt_envelope(request.token, private_key)
    except Exception as error:
        raise HTTPException(status_code=400, detail="Payload could not be decrypted or authenticated.") from error
    now = int(time.time())
    if envelope.get("schema_version") != "1.0":
        raise HTTPException(status_code=400, detail="Unsupported envelope schema version.")
    if envelope.get("destination") != DESTINATION:
        raise HTTPException(status_code=400, detail="Payload is addressed to another application.")
    max_ttl = configured_ttl()
    if not isinstance(envelope.get("issued_at"), int) or not isinstance(envelope.get("expires_at"), int):
        raise HTTPException(status_code=400, detail="Envelope timestamps are invalid.")
    if (envelope["issued_at"] > now + 60 or envelope["expires_at"] <= now
            or envelope["expires_at"] <= envelope["issued_at"]
            or envelope["expires_at"] - envelope["issued_at"] > max_ttl):
        raise HTTPException(status_code=410, detail="Deep link is expired or was issued in the future.")
    if not isinstance(envelope.get("request_id"), str) or not isinstance(envelope.get("payload"), dict):
        raise HTTPException(status_code=400, detail="Envelope is missing required data.")
    try:
        result = ExtractionResult.model_validate(envelope["payload"])
    except Exception as error:
        raise HTTPException(status_code=400, detail="Decrypted trade data does not match the canonical schema.") from error
    result, issues = validate_extraction(result)
    if not result.trades or any(trade.agreement_status != AgreementStatus.AGREED for trade in result.trades):
        raise HTTPException(status_code=422, detail="Ticket payload must contain only agreed trades.")
    if any(issue.severity == "error" for issue in issues):
        raise HTTPException(status_code=422, detail="Decrypted trade payload failed deterministic validation.")
    return {
        "request_id": envelope["request_id"],
        "extraction": result.model_dump(mode="json"),
        "issues": [issue.model_dump() for issue in issues],
    }
