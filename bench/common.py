"""Shared bench helpers. Owner: lead. Every arm writes results/<ARM>.json through write_result (CONTRACTS S7).

v0.1 arm files are hashed against `bench/STATEMENT-v0.1.md` (byte-identical to v0.1.0's statement). v0.2 arm files
also carry `code_tree` and `dirty: false` (DESIGN-V02 13) and are hashed against `bench/STATEMENT.md`; a v0.2 arm
refuses to write from a dirty tree.
"""

from __future__ import annotations

import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

from ams_gate import parity

ROOT = Path(__file__).resolve().parent.parent
STATEMENT = ROOT / "bench" / "STATEMENT.md"
STATEMENT_V01 = ROOT / "bench" / "STATEMENT-v0.1.md"
STATEMENT_V03 = ROOT / "bench" / "STATEMENT-V03.md"
RESULTS = ROOT / "results"
ARMS_V01 = ("N0", "K1", "S1", "CF1", "R1", "R2", "H1")
SIM_ARMS_V02 = ("N0v2", "K1v2", "S1v2", "G2", "H1v2")  # rerun on the exit tree: code_tree must match (J1)
LIVE_ARMS_V02 = ("CF2", "R2v2")  # replayed from their logs: 0 changed, 0 undetermined (J2)
ARMS_V02 = (*SIM_ARMS_V02, *LIVE_ARMS_V02)
ARMS_V03 = ("AC", "S0G1", "S0G2", "S0G3", "S0G4", "S0G5", "S0G8")
SIM_ARMS_V03 = ("S0G1", "S0G8")  # rerun on the exit tree: code_tree must match
ARMS = (*ARMS_V01, *ARMS_V02, *ARMS_V03)


def statement_sha256(statement: Path | None = None) -> str:
    """Hash of a pre-registration statement (v0.2 by default)."""
    return hashlib.sha256(Path(statement or STATEMENT).read_bytes()).hexdigest()


def is_v02(doc: dict) -> bool:
    """A v0.2 results file is told apart by its parity fields; v0.1.0 files have none."""
    return "code_tree" in doc


def expected_statement_sha(doc: dict) -> str:
    """The statement a results file must match: STATEMENT.md for v0.2 files, STATEMENT-v0.1.md for v0.1 files."""
    statement = STATEMENT_V03 if doc.get("arm") in ARMS_V03 else STATEMENT if is_v02(doc) else STATEMENT_V01
    return hashlib.sha256(statement.read_bytes()).hexdigest()


def require_clean() -> None:
    """Call before a v0.2 arm spends anything: refuses uncommitted changes under ams_gate/ and bench/."""
    parity.require_clean(ROOT)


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
                 pass_bar: str, passed: bool | None, logs: str | None = None, command: str | None = None,
                 allow_dirty: bool = False, statement: Path | None = None) -> Path:
    """`allow_dirty` is for dry runs to a scratch directory: the file records `dirty: true` and fails parity."""
    if arm not in ARMS:
        raise ValueError(f"unknown arm {arm}")
    stm = statement or (STATEMENT if arm in ARMS_V02 else STATEMENT_V03 if arm in ARMS_V03 else STATEMENT_V01)
    stamped = parity.stamp(ROOT, stm, allow_dirty=allow_dirty) if arm in (*ARMS_V02, *ARMS_V03) else {}
    doc = {
        "arm": arm,
        "statement_sha256": hashlib.sha256(stm.read_bytes()).hexdigest(),
        **stamped,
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
