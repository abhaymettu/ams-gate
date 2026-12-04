"""Stage-0 prescreen seam: the fail-open wrapper and the built-in screen factory."""

from __future__ import annotations

import math
from dataclasses import replace
from pathlib import Path
from typing import Any

from ams_gate.prescreen.lint import LINT_VERSION, lint
from ams_gate.prescreen.lock import write_lock
from ams_gate.prescreen.types import PreScreenInput, PreScreenResult, Screen

__all__ = ["LINT_VERSION", "PreScreenInput", "PreScreenResult", "Screen", "lint", "make_screen", "run_screen"]


def _error_pass(status: str) -> PreScreenResult:
    return PreScreenResult(action="PASS", stage="none", reason=None, scores={}, max_score=None, model_id=None,
                           lock_sha=None, latency_ms=None, status=status)


def _valid_result(res: PreScreenResult) -> bool:
    if res.action not in ("PASS", "DROP") or res.stage not in ("lint", "jev", "none"):
        return False
    if not isinstance(res.status, str) or not res.status:
        return False
    if not isinstance(res.scores, dict) or not all(isinstance(k, str) for k in res.scores):
        return False
    for x in res.scores.values():
        if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(float(x)):
            return False
    return all(isinstance(getattr(res, k), bool) for k in ("trace_truncated", "audited", "enforced"))


def run_screen(screen: Screen, inp: PreScreenInput) -> PreScreenResult:
    """Fail-open at runtime (I13): exceptions and malformed results become PASS.

    KeyboardInterrupt is deliberately not caught: it inherits BaseInterrupt outside Exception and still interrupts the
    host run. A DROP is meaningful only when the result itself is valid and carries status ok; a DROP with any other
    status is the failure it describes, so it passes.
    """
    try:
        res = screen(inp)
    except Exception as e:  # noqa: BLE001 - fail-open is the contract; BaseException is not caught
        return _error_pass(f"error:{type(e).__name__}")
    if res is None or not isinstance(res, PreScreenResult):
        return _error_pass(f"error:{type(res).__name__}")
    if not _valid_result(res):
        return _error_pass("error:malformed")
    if res.action == "DROP" and res.status != "ok":
        return replace(res, action="PASS")
    return res


def make_screen(name: str, *, mode: str = "shadow", state_dir: str | Path = ".ams-gate",
                **jev_kwargs: Any) -> Screen | None:
    """Build a frozen built-in screen. `none` means no screen at all, so the v0.2 path stays byte-identical.

    Slice 1 has no network stage: `jev` runs the local lint first, then a placeholder PASS with status
    unavailable:not_built. The lock is written when the screen is made, before any confirm row can be drawn.
    """
    if name not in ("none", "lint", "jev"):
        raise ValueError(f"prescreen must be one of none, lint, jev, got {name!r}")
    if mode not in ("shadow", "enforce"):
        raise ValueError(f"prescreen_mode must be shadow or enforce, got {mode!r}")
    if name == "none":
        return None
    try:
        sha, _path, _doc = write_lock(state_dir, name, mode, **jev_kwargs)
        lock_error = False
    except (OSError, ValueError):
        sha, lock_error = None, True

    def screen(inp: PreScreenInput) -> PreScreenResult:
        if lock_error:
            return PreScreenResult(action="PASS", stage="lint", reason="lock", scores={}, max_score=None,
                                   model_id=None, lock_sha=None, latency_ms=None, status="error:io",
                                   enforced=mode == "enforce")
        first = lint(inp)
        if name == "lint" or first.action == "DROP":
            out = first
        else:
            out = PreScreenResult(action="PASS", stage="jev", reason=first.reason, scores={}, max_score=None,
                                  model_id=None, lock_sha=sha, latency_ms=first.latency_ms,
                                  status="unavailable:not_built")
        return replace(out, lock_sha=sha, enforced=mode == "enforce")

    return screen
