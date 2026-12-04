"""Gate-side helpers for the Stage-0 seam: resolve inputs, fail open, attach verdict blocks and make SCREENED."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import replace
from typing import Any, cast

from ams_gate.contracts import EvalRecord, Mode, Verdict
from ams_gate.prescreen import make_screen, run_screen
from ams_gate.prescreen.types import PreScreenInput, PreScreenResult, Screen


def resolve_screen(prescreen: Screen | str | None, *, mode: str, state_dir: str | None) -> Screen | None:
    """The screen object for one gate run, or None when Stage-0 is off. Bad startup configuration raises."""
    if prescreen is None or prescreen == "none":
        return None
    if mode not in ("shadow", "enforce"):
        raise ValueError(f"prescreen_mode must be shadow or enforce, got {mode!r}")
    if isinstance(prescreen, str):
        return make_screen(prescreen, mode=mode, state_dir=state_dir or ".ams-gate")
    if callable(prescreen):
        return prescreen
    raise ValueError(f"prescreen must be a screen, one of none, lint, jev, or None, got {type(prescreen).__name__}")


def input_or_default(inp: PreScreenInput | None, *, parent: str, child: str,
                     selection: Sequence[EvalRecord] = ()) -> PreScreenInput:
    """A host that does not supply text gets the candidate labels as text; real adapters pass the real text."""
    if inp is not None:
        if not isinstance(inp, PreScreenInput):
            raise ValueError(f"prescreen_input must be a PreScreenInput, got {type(inp).__name__}")
        return inp
    return PreScreenInput(candidate_text=str(child), parent_text=str(parent), selection=tuple(selection))


def run_prescreen(screen: Screen, inp: PreScreenInput, *, mode: str) -> PreScreenResult:
    """One fail-open screen call stamped with the run's enforcement mode."""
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
