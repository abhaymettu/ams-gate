"""Stage-0 prescreen seam: the fail-open wrapper and the built-in screen factory."""

from __future__ import annotations

import math
from dataclasses import replace
from pathlib import Path
from typing import Any

from ams_gate.prescreen.killswitch import on_rotation
from ams_gate.prescreen.lint import LINT_VERSION, lint
from ams_gate.prescreen.lock import SHIP_DECISION_FILE, lock_document, lock_sha256, ship_decision, write_lock
from ams_gate.prescreen.types import PreScreenInput, PreScreenResult, Screen

__all__ = ["LINT_VERSION", "PreScreenInput", "PreScreenResult", "Screen", "input_digest", "lint", "make_screen",
           "on_rotation", "run_screen"]


def input_digest(inp: PreScreenInput) -> str:
    """Audit key of a Stage-0a drop (I14): sha256 over the canonical text fields the lint reads. A Stage-0a drop has
    no Jev request, so this stands in for the request hash in H(lock_sha, key)."""
    import hashlib

    from ams_gate.prescreen.lock import canonical_json

    doc = {"candidate_text": inp.candidate_text, "parent_text": inp.parent_text, "diff": inp.diff,
           "task_brief": inp.task_brief, "kind": inp.kind,
           "case_targets": list(inp.case_targets) if inp.case_targets is not None else None}
    return hashlib.sha256(canonical_json(doc).encode("utf-8")).hexdigest()


def _error_pass(status: str) -> PreScreenResult:
    return PreScreenResult(action="PASS", stage="none", reason=None, scores={}, max_score=None, model_id=None,
                           lock_sha=None, latency_ms=None, status=status)


def _valid_result(res: PreScreenResult) -> bool:
    if res.action not in ("PASS", "DROP") or res.stage not in ("lint", "jev", "none"):
        return False
    if not isinstance(res.status, str) or not res.status:
        return False
    if any(getattr(res, k) is not None and not isinstance(getattr(res, k), str) for k in ("reason", "model_id", "lock_sha")):
        return False
    if not isinstance(res.scores, dict) or not all(isinstance(k, str) for k in res.scores):
        return False
    for x in res.scores.values():
        if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(float(x)):
            return False
    return all(isinstance(getattr(res, k), bool) for k in ("trace_truncated", "audited", "enforced", "cached"))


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


# I13 circuit state per run: one entry per (state dir, lock), shared by every screen this process builds for it, so
# the documented prescreen="jev" path (a fresh screen per gate call) still opens after 3 consecutive errors in a loop
_CIRCUITS: dict[tuple[str, str | None], dict[str, Any]] = {}


def _run_circuit(state_dir: str | Path, sha: str | None) -> dict[str, Any]:
    key = (str(Path(state_dir).resolve()), sha)
    return _CIRCUITS.setdefault(key, {"open": False, "errors": 0})


def make_screen(name: str, *, mode: str = "shadow", state_dir: str | Path = ".ams-gate",
                allow_egress: str | None = None, no_traces: bool = False, _replay_failed_ship_lock: bool = False,
                **jev_kwargs: Any) -> Screen | None:
    """Build a frozen built-in screen. `none` means no screen at all, so the v0.2 path stays byte-identical.

    Stage-0b egress is acknowledged per invocation with ``allow_egress="typesafe"`` only. Private test transports and
    loopback base URLs are keyword-only implementation details; neither is written to the lock.
    Jev enforce needs ship-decision.json in state_dir recording ship rule passed for this lock's sha.
    ``_replay_failed_ship_lock`` skips that check for the bench's replay of enforce runs recorded under a lock whose
    ship decision failed (bench.ac.enforce.replay_recorded checks that decision); no public path sets it.
    """
    if name not in ("none", "lint", "jev"):
        raise ValueError(f"prescreen must be one of none, lint, jev, got {name!r}")
    if mode not in ("shadow", "enforce"):
        raise ValueError(f"prescreen_mode must be shadow or enforce, got {mode!r}")
    if allow_egress not in (None, "typesafe"):
        raise ValueError("allow_egress must be None or 'typesafe'")
    if name == "none":
        return None

    base_url = jev_kwargs.pop("_base_url", None)
    transport = jev_kwargs.pop("_transport", None)
    if base_url is not None:
        from ams_gate.prescreen.jev import validate_base_url

        validate_base_url(base_url)
    if name == "jev" and mode == "enforce" and not jev_kwargs:
        from ams_gate.prescreen.lock import frozen_enforce_fields

        jev_kwargs = frozen_enforce_fields(state_dir)  # the enforce lock already frozen here, if any
    doc = lock_document(name, mode, **jev_kwargs)
    if name == "jev" and mode == "enforce" and int(doc["shadow_evidence"]["n_good"]) < 29:
        raise ValueError("prescreen jev enforce requires lock shadow_evidence.n_good >= 29")
    if _replay_failed_ship_lock:
        if (name, mode) != ("jev", "enforce"):
            raise ValueError("a failed-ship replay replays a jev enforce lock")
    elif name == "jev" and mode == "enforce" and ship_decision(state_dir, lock_sha256(doc)) != "passed":
        # STATEMENT-V03 ship rule: Stage 0b enforce only after G2, G3 and G4 pass on the shadow corpus
        raise ValueError(f"prescreen jev enforce requires {SHIP_DECISION_FILE} in the state dir recording ship rule "
                         f"passed for lock {lock_sha256(doc)}")
    try:
        sha, _path, doc = write_lock(state_dir, name, mode, **jev_kwargs)
        lock_error = False
    except OSError:
        sha, lock_error = None, True

    warned: set[str] = set()
    circuit = _run_circuit(state_dir, sha)

    def warn_once(status: str) -> None:
        if status not in warned:
            warned.add(status)
            from ams_gate.prescreen.jev import stderr_warning

            stderr_warning(status)

    def screen(inp: PreScreenInput) -> PreScreenResult:
        if lock_error:
            return PreScreenResult(action="PASS", stage="lint", reason="lock", scores={}, max_score=None,
                                   model_id=None, lock_sha=None, latency_ms=None, status="error:io",
                                   enforced=mode == "enforce")
        stage = "jev" if name == "jev" else "lint"
        if mode == "enforce":
            try:
                from ams_gate.prescreen.killswitch import ensure_state, is_tripped

                ensure_state(state_dir, float(doc["eps_drop"]), lock_sha=sha)
                if is_tripped(state_dir):
                    return PreScreenResult(action="PASS", stage=stage, reason=None, scores={}, max_score=None,
                                           model_id=None, lock_sha=sha, latency_ms=0.0,
                                           status="disabled:shadow_revert", enforced=True)
            except OSError:
                return PreScreenResult(action="PASS", stage=stage, reason=None, scores={}, max_score=None,
                                       model_id=None, lock_sha=sha, latency_ms=None, status="error:io",
                                       enforced=True)
        first = lint(inp)
        if first.action == "DROP" and first.status == "ok" and mode == "enforce" and sha:
            from ams_gate.prescreen.jev import audit_selected

            if audit_selected(sha, input_digest(inp), float(doc["rho"])):
                # I14 covers every would-be drop: a Stage-0a drop is audited like a Stage-0b one
                return replace(first, action="PASS", audited=True, lock_sha=sha, enforced=True)
        if name == "lint" or first.action == "DROP":
            return replace(first, lock_sha=sha, enforced=mode == "enforce")
        if circuit["open"]:
            out = PreScreenResult(action="PASS", stage="jev", reason=None, scores={}, max_score=None,
                                  model_id=None, lock_sha=sha, latency_ms=first.latency_ms,
                                  status="disabled:circuit", enforced=mode == "enforce")
            return out
        from ams_gate.prescreen.jev import screen_jev

        out = screen_jev(inp, state_dir=state_dir, lock_sha=sha or "", lock_doc=doc, allow_egress=allow_egress,
                         no_traces=no_traces, enforce=mode == "enforce", _base_url=base_url,
                         _transport=transport, warn=warn_once)
        if out.status.startswith("error:"):
            circuit["errors"] += 1
            if circuit["errors"] >= 3:
                circuit["open"] = True
        elif out.status == "ok":
            circuit["errors"] = 0
        return replace(out, lock_sha=sha, enforced=mode == "enforce")

    screen.state_dir = str(state_dir)  # type: ignore[attr-defined]  # where its kill switch lives (I14)
    return screen
