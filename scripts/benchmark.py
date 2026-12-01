#!/usr/bin/env python3
"""Run extraction metrics against the synthetic benchmark using a configured provider.

For an image/OCR comparison, place one PNG/JPEG/WebP per case at
<images-dir>/<case-id>.<ext> and install the Tesseract CLI. No screenshots are
checked into the repository and no benchmark results are pre-filled.
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import shutil
import statistics
import subprocess
import time
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "data" / "benchmark.json"


def request_json(base_url: str, path: str, value: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    data = json.dumps(value).encode()
    req = urllib.request.Request(base_url.rstrip("/") + path, data=data,
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            return response.status, json.loads(response.read().decode())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read().decode(errors="replace") or "{}")


def to_data_url(path: Path) -> str:
    mime = mimetypes.guess_type(path.name)[0]
    if mime not in {"image/png", "image/jpeg", "image/webp"}:
        raise ValueError(f"Unsupported image type: {path}")
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def ocr_text(path: Path) -> str:
    if not shutil.which("tesseract"):
        raise RuntimeError("OCR mode needs the Tesseract CLI. Install it or run without --images-dir.")
    result = subprocess.run(["tesseract", str(path), "stdout"], check=True,
                            capture_output=True, text=True, timeout=90)
    return result.stdout


def decimal_equal(left: Any, right: Any) -> bool:
    try:
        return Decimal(str(left)) == Decimal(str(right))
    except (InvalidOperation, TypeError):
        return left == right


FIELDS = ["product_type", "instrument", "currency_pair", "direction", "perspective",
          "notional", "notional_currency", "price_rate_spread", "trade_date", "tenor",
          "effective_date", "maturity_date", "settlement_date", "counterparty", "agreement_status", "extensions"]
NUMERIC_FIELDS = {"notional", "price_rate_spread"}


def score_case(expected: dict[str, Any], actual: dict[str, Any]) -> dict[str, Any]:
    expected_trades = expected.get("trades", [])
    actual_trades = actual.get("trades", [])
    remaining = list(actual_trades)
    aligned_trades = []
    for expected_trade in expected_trades:
        match_index = next((index for index, candidate in enumerate(remaining)
                            if candidate.get("product_type") == expected_trade.get("product_type")
                            and candidate.get("currency_pair") == expected_trade.get("currency_pair")
                            and candidate.get("instrument") == expected_trade.get("instrument")), None)
        if match_index is None:
            match_index = 0 if remaining else None
        aligned_trades.append(remaining.pop(match_index) if match_index is not None else {})
    correct = total = numeric_correct = numeric_total = 0
    direction_correct = direction_total = 0
    for index, expected_trade in enumerate(expected_trades):
        actual_trade = aligned_trades[index]
        for field in FIELDS:
            if field not in expected_trade:
                continue
            expected_value = expected_trade.get(field)
            if expected_value is None:
                continue
            actual_value = actual_trade.get(field)
            is_correct = decimal_equal(actual_value, expected_value) if field in NUMERIC_FIELDS else actual_value == expected_value
            correct += int(is_correct)
            total += 1
            if field in NUMERIC_FIELDS:
                numeric_correct += int(is_correct)
                numeric_total += 1
            if field == "direction":
                direction_correct += int(is_correct)
                direction_total += 1
        expected_extensions = expected_trade.get("extensions") or {}
        actual_extensions = actual_trade.get("extensions") or {}
        for leg_name in ("near_leg", "far_leg"):
            expected_leg = expected_extensions.get(leg_name) or {}
            actual_leg = actual_extensions.get(leg_name) or {}
            for field in ("date", "rate", "direction"):
                if field not in expected_leg:
                    continue
                matches = (decimal_equal(actual_leg.get(field), expected_leg[field]) if field == "rate"
                           else actual_leg.get(field) == expected_leg[field])
                if field == "rate":
                    numeric_correct += int(matches)
                    numeric_total += 1
                if field == "direction":
                    direction_correct += int(matches)
                    direction_total += 1
    expected_agreed = any(t.get("agreement_status") == "agreed" for t in expected_trades)
    actual_agreed = any(t.get("agreement_status") == "agreed" for t in actual_trades)
    multiple_expected = len(expected_trades) > 1
    return {
        "exact_fields_correct": correct,
        "exact_fields_total": total,
        "numeric_correct": numeric_correct,
        "numeric_total": numeric_total,
        "direction_correct": direction_correct,
        "direction_total": direction_total,
        "agreement_expected": expected_agreed,
        "agreement_actual": actual_agreed,
        "agreement_correct": expected_agreed == actual_agreed,
        "false_positive_agreement": not expected_agreed and actual_agreed,
        "multiple_expected": multiple_expected,
        "multiple_exact": not multiple_expected or len(actual_trades) == len(expected_trades),
        "expected_trade_count": len(expected_trades),
        "actual_trade_count": len(actual_trades),
    }


def summarize(cases: list[dict[str, Any]]) -> dict[str, Any]:
    sums = defaultdict(int)
    for case in cases:
        for key in ("exact_fields_correct", "exact_fields_total", "numeric_correct", "numeric_total",
                    "direction_correct", "direction_total", "agreement_correct", "false_positive_agreement",
                    "multiple_exact", "multiple_expected"):
            sums[key] += int(case["scores"][key])
    latencies = [case["latency_ms"] for case in cases if isinstance(case.get("latency_ms"), (int, float))]
    costs = [case["estimated_cost_usd"] for case in cases if isinstance(case.get("estimated_cost_usd"), (int, float))]
    payload_sizes = [case["encrypted_payload_bytes"] for case in cases if case.get("encrypted_payload_bytes")]
    rate = lambda a, b: round(a / b, 4) if b else None
    return {
        "conversation_count": len(cases),
        "exact_trade_field_accuracy": rate(sums["exact_fields_correct"], sums["exact_fields_total"]),
        "numeric_accuracy": rate(sums["numeric_correct"], sums["numeric_total"]),
        "direction_accuracy": rate(sums["direction_correct"], sums["direction_total"]),
        "agreement_detection_accuracy": rate(sums["agreement_correct"], len(cases)),
        "false_positive_agreed_trade_count": sums["false_positive_agreement"],
        "multiple_trade_exact_count_accuracy": rate(sums["multiple_exact"], sums["multiple_expected"]),
        "mean_end_to_end_latency_ms": round(statistics.mean(latencies), 2) if latencies else None,
        "median_end_to_end_latency_ms": round(statistics.median(latencies), 2) if latencies else None,
        "estimated_inference_cost_per_agreed_trade_usd": round(sum(costs) / max(1, sum(c["expected_trade_count"] for c in cases)), 8) if costs else None,
        "mean_encrypted_payload_bytes": round(statistics.mean(payload_sizes), 1) if payload_sizes else None,
        "cost_note": "Null means provider token usage or user-supplied pricing was unavailable; no cost was inferred.",
    }


def run_mode(base_url: str, rows: list[dict[str, Any]], mode: str, image_dir: Path | None) -> list[dict[str, Any]]:
    cases = []
    for row in rows:
        transcript = "\n".join(f"{m['time']} {m['sender']}: {m['text']}" for m in row["conversation"])
        image_path = None
        image_data = None
        input_text = transcript
        if mode == "multimodal":
            if image_dir is None:
                raise RuntimeError("Multimodal mode requires --images-dir.")
            image_path = next((image_dir / f"{row['id']}{ext}" for ext in (".png", ".jpg", ".jpeg", ".webp")
                               if (image_dir / f"{row['id']}{ext}").exists()), None)
            if image_path is None:
                raise RuntimeError(f"No image file found for {row['id']} in {image_dir}")
            image_data = to_data_url(image_path)
            input_text = ""
        elif mode == "ocr_text":
            if image_dir is None:
                raise RuntimeError("OCR text mode requires --images-dir.")
            image_path = next((image_dir / f"{row['id']}{ext}" for ext in (".png", ".jpg", ".jpeg", ".webp")
                               if (image_dir / f"{row['id']}{ext}").exists()), None)
            if image_path is None:
                raise RuntimeError(f"No image file found for {row['id']} in {image_dir}")
            input_text = ocr_text(image_path)
        started = time.perf_counter()
        status, response = request_json(base_url, "/api/extract", {
            "image_data_url": image_data,
            "transcript": input_text,
        })
        latency = (time.perf_counter() - started) * 1000
        if status != 200:
            raise RuntimeError(f"Extraction failed for {row['id']} ({status}): {response}")
        result = response["extraction"]
        score = score_case(row["ground_truth"], result)
        link_status, link = (None, {})
        payload_bytes = None
        if any(trade.get("agreement_status") == "agreed" for trade in result.get("trades", [])):
            link_status, link = request_json(base_url, "/api/link", {"extraction": result})
            if link_status == 200:
                payload_bytes = len(link["url"].split("#", 1)[-1].encode("utf-8"))
        cases.append({
            "id": row["id"], "category": row["category"], "scores": score,
            "latency_ms": round(latency, 2),
            "estimated_cost_usd": response.get("estimated_cost_usd"),
            "actual_trade_count": len(result.get("trades", [])),
            "link_status": link_status,
            "encrypted_payload_bytes": payload_bytes,
        })
    return cases


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--images-dir", type=Path, help="Directory with <scenario-id>.png images; enables multimodal and OCR comparison.")
    parser.add_argument("--output", type=Path, help="Output JSON path (defaults to benchmark-results/ with timestamp).")
    args = parser.parse_args()
    rows = json.loads(DATASET.read_text(encoding="utf-8"))
    with urllib.request.urlopen(args.base_url.rstrip("/") + "/api/health", timeout=10) as response:
        health = json.loads(response.read().decode())
    if health.get("provider") == "mock":
        raise SystemExit("Benchmark requires a real configured provider; the deterministic mock is not a measurement.")
    if args.images_dir:
        modes = ["multimodal", "ocr_text"]
    else:
        modes = ["text_only"]
    output: dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "provider": health.get("provider"),
        "model": health.get("model"),
        "dataset_count": len(rows),
        "measurement_note": "Measured from this run only. Estimated cost is omitted when pricing is not configured.",
        "modes": {},
    }
    for mode in modes:
        cases = run_mode(args.base_url, rows, mode, args.images_dir)
        output["modes"][mode] = {"summary": summarize(cases), "cases": cases}
    target = args.output or ROOT / "benchmark-results" / f"benchmark-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(target), "modes": {name: body["summary"] for name, body in output["modes"].items()}}, indent=2))


if __name__ == "__main__":
    main()
