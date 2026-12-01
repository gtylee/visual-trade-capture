#!/usr/bin/env python3
"""Write the checked-in, entirely synthetic 30-conversation benchmark set."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.scenarios import benchmark_rows

target = ROOT / "data" / "benchmark.json"
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(json.dumps(benchmark_rows(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(f"Wrote {target.relative_to(ROOT)} with {len(benchmark_rows())} synthetic conversations")
