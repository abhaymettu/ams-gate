"""Shared bench helpers. Owner: lead. Every arm writes results/<ARM>.json through write_result (CONTRACTS S7)."""

from __future__ import annotations

import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
STATEMENT = ROOT / "bench" / "STATEMENT.md"
RESULTS = ROOT / "results"
ARMS = ("N0", "K1", "S1", "CF1", "R1", "R2", "H1")


def statement_sha256() -> str:
    return hashlib.sha256(STATEMENT.read_bytes()).hexdigest()


def git_commit() -> str:
    r = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, check=False)
    return r.stdout.strip() or "unknown"


def wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float | None, float | None]:
    """Wilson score interval for k successes in n trials; (None, None) when n == 0."""
    if n == 0:
        return None, None
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, mid - half), min(1.0, mid + half)


def metric(value: float, ci_low: float | None = None, ci_high: float | None = None, n: int | None = None) -> dict:
    return {"value": value, "ci_low": ci_low, "ci_high": ci_high, "n": n}


def rate_metric(k: int, n: int) -> dict:
    lo, hi = wilson(k, n)
    return metric(k / n if n else float("nan"), lo, hi, n)


def write_result(arm: str, *, config: dict[str, Any], seeds: list[int], n: int, metrics: dict[str, dict],
                 pass_bar: str, passed: bool | None, logs: str | None = None, command: str | None = None) -> Path:
    if arm not in ARMS:
        raise ValueError(f"unknown arm {arm}")
    doc = {
        "arm": arm,
        "statement_sha256": statement_sha256(),
        "git_commit": git_commit(),
        "command": command or " ".join([Path(sys.executable).name, *sys.argv]),
        "config": config,
        "seeds": seeds,
        "n": n,
        "metrics": metrics,
        "pass_bar": pass_bar,
        "passed": passed,
        "logs": logs,
    }
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"{arm}.json"
    out.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return out
