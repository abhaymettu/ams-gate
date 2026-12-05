"""Gate-side helpers for the Stage-0 seam: resolve inputs, fail open, attach verdict blocks and make SCREENED."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import replace
from typing import Any, cast

from ams_gate.contracts import EvalRecord, Mode, Verdict
from ams_gate.prescreen import make_screen, run_screen
from ams_gate.prescreen.types import PreScreenInput, PreScreenResult, Screen


def resolve_screen(prescreen: Screen | str | None, *, mode: str, state_dir: str | None,
                   allow_egress: str | None = None) -> Screen | None:
    """The screen object for one gate run, or None when Stage-0 is off. Bad startup configuration raises.
    `allow_egress` is the per-invocation Stage-0b acknowledgement for a built-in name; a screen object carries its own."""
    if prescreen is None or prescreen == "none":
        return None
    if mode not in ("shadow", "enforce"):
        raise ValueError(f"prescreen_mode must be shadow or enforce, got {mode!r}")
    if isinstance(prescreen, str):
        return make_screen(prescreen, mode=mode, state_dir=state_dir or ".ams-gate", allow_egress=allow_egress)
    if callable(prescreen):
        return prescreen
    raise ValueError(f"prescreen must be a screen, one of none, lint, jev, or None, got {type(prescreen).__name__}")


def switch_dir(screen: Screen | None, fallback: str | None) -> str:
    """The kill-switch state an audited outcome belongs to: the one the screen reads, else the gate's own."""
    return str(getattr(screen, "state_dir", None) or fallback or ".ams-gate")


def fold_audited(result: PreScreenResult | None, status: str, state_dir: str, *, fold_now: bool = True) -> bool:
    """Record an audited drop's final Stage-1 outcome (I14); fold at once when the gate has no parent stream.
    True when an outcome was recorded. A state write that fails is skipped (fail-open)."""
    if result is None or not getattr(result, "audited", False) or status not in ("ACCEPT", "REJECT", "NOISE", "FUTILE"):
        return False
    from ams_gate.prescreen.killswitch import on_rotation, record_outcome

    try:
        record_outcome(state_dir, status == "ACCEPT")
        if fold_now:
            on_rotation(state_dir)
    except OSError:
        return False
    return True


def input_or_default(inp: PreScreenInput | None, *, parent: str, child: str,
                     selection: Sequence[EvalRecord] = ()) -> PreScreenInput | None:
    """The host's text, or None when it gave none. Candidate labels are never judged as text: a label pair such as
    "Prompt A" and "prompt a" would read as a noop. `parent`, `child` and `selection` are kept for the call sites."""
    if inp is None:
        return None
    if not isinstance(inp, PreScreenInput):
        raise TypeError(f"prescreen_input must be a PreScreenInput, got {type(inp).__name__}")
    return inp


def run_prescreen(screen: Screen, inp: PreScreenInput | None, *, mode: str) -> PreScreenResult:
    """One fail-open screen call stamped with the run's enforcement mode. No input: the screen is not called and the
    result is PASS `unavailable:no_input` (I13), so the gate runs exactly as v0.2.0."""
    if inp is None:
        return PreScreenResult(action="PASS", stage="none", reason=None, scores={}, max_score=None, model_id=None,
                               lock_sha=None, latency_ms=None, status="unavailable:no_input",
                               enforced=mode == "enforce")
    return replace(run_screen(screen, inp), enforced=mode == "enforce")


def should_drop(result: PreScreenResult, mode: str) -> bool:
    """Drop-only (I12) and fail-open (I13): only a valid ok DROP in enforce mode stops the gate."""
    return mode == "enforce" and result.action == "DROP" and result.status == "ok"


def with_prescreen(v: Verdict, result: PreScreenResult | None) -> Verdict:
    if result is None:
        return v
    return replace(v, prescreen=result.to_dict())


def screened_verdict(result: PreScreenResult, *, mode: Mode, alpha: float, min_gain: float,
                     selection_seeds: Sequence[int] = (), selection_gain: float | None = None,
                     outcome: str | None = None, type_source: str | None = None, route: str | None = None,
                     horizon: int | None = None) -> Verdict:
    """The terminal SCREENED verdict: zero rows and zero eval calls; non-finite report fields serialize as null."""
    nan = math.nan
    auto = mode == "auto"
    return Verdict(
        verdict="SCREENED", n=0, paired_gain=nan, se=nan, ci_low=nan, ci_high=nan, reliability=nan,
        reliability_source="self", shrunk_gain=nan, stop_reason="prescreen", mode=mode, alpha=float(alpha),
        min_gain=float(min_gain), evals=0, fresh_seeds=[], selection_seeds=list(selection_seeds),
        selection_gain=selection_gain, outcome=cast(Any, outcome) if auto else None,
        type_source=type_source if auto else None, route=cast(Any, route) if auto else None,
        guarantee=("asymptotic" if route == "T" else "finite") if auto and route else None,
        horizon=horizon if auto else None, min_effect=None, min_effect_source=None, alpha_f=None, futility_e=None,
        calls=0, cached_parent_calls=0, stored_gain=None, selection_shrinkage=None, stratum_gains=None,
        plan_source=None, realized_over_planned_se=None,
        counterfactual={"flip": "not_run", "placebo": "not_run"} if auto else None, cases_used=0 if auto else None,
        prescreen=result.to_dict(),
    )
