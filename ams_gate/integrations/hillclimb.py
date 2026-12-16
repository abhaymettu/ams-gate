"""Hill-climb style loops: no upstream package, so the hook is the one line a loop changes at its WIN.

    if score > best_score and (score := confirmed_score(evaluate, cases, best_score, score, parent=best,
                                                        child=child, selected_on=(batch, step))) is not None:
        best, best_score = child, score

`confirmed_score` re-tests the WIN with `confirm_win` and returns the incumbent's score plus the verdict's fresh
`paired_gain` on ACCEPT, else None, so the loop body stores the fresh gain and never the score it selected on (C57).
`selected_on` names the (cases, seed or seeds) the loop scored the child on: the gate never re-uses those pairs (I1),
and the verdict reports the selection gain beside the fresh one. Confirm seeds come from one counter per process
that starts at `CONFIRM_SEED_BASE` and only moves up, so successive confirmations never share a (case, seed) and a
step-indexed loop (seed = step) never reaches them with a later selection seed (I2).
"""

from __future__ import annotations

import math
import threading
import weakref
from collections.abc import Callable, Iterable, Sequence
from typing import Any

from ams_gate.contracts import EvalRecord, Verdict
from ams_gate.gate import gate
from ams_gate.integrations import auto_extras
from ams_gate.integrations.family import Family, Unavailable, automatic, keys

# One default spend per evaluator, not per new incumbent. Use Family(journal=...)
# when the process or evaluator may be recreated during a search.
_defaults: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()
_opaque = automatic(0.05)
_UNSET: Any = object()
CONFIRM_SEED_BASE = 1_000_000_000  # above any step index a loop uses as its selection seed
_next_seed = CONFIRM_SEED_BASE  # first seed the next confirmation may use
_seed_lock = threading.Lock()


def _reserve_seeds(n_cases: int, selection: Sequence[EvalRecord], gate_kwargs: dict[str, Any]) -> range:
    """Fresh seeds for one confirmation: enough for max_pairs over the cases, above every seed reserved before and
    above this call's selection seeds."""
    global _next_seed
    n_seeds = max(math.ceil(gate_kwargs.get("max_pairs", 200) / max(1, n_cases)),
                  int(getattr(gate_kwargs.get("plan"), "n_seeds", 1) or 1))
    with _seed_lock:
        first = max(_next_seed, max((r.seed for r in selection), default=-1) + 1)
        _next_seed = first + n_seeds
    return range(first, first + n_seeds)


def _loop_selection(selected_on: tuple[Iterable[Any], int | Iterable[int]],
                    selection_score: tuple[float, float]) -> list[EvalRecord]:
    """Selection records for a loop that kept only aggregate scores: every (case, seed) it scored on carries the
    incumbent's and the child's aggregate score, so the mean per-pair gain is the loop's own selection gain."""
    cases, seeds = selected_on
    cases = list(cases)
    seed_list = [int(seeds)] if isinstance(seeds, int) else [int(s) for s in seeds]
    if not cases or not seed_list:
        raise ValueError("selected_on needs at least one case and one seed: the (cases, seed) the loop scored on")
    p_score, c_score = (float(x) for x in selection_score)
    # A score that is not finite (a loop's -inf starting best) names no measurement: its records are left out.
    return [EvalRecord(name, str(case), seed, "selection", score)
            for case in cases for seed in seed_list for name, score in (("parent", p_score), ("child", c_score))
            if math.isfinite(score)]


def confirm_win(evaluate: Callable[[Any, str, int], float], cases: Sequence[str], selection: Iterable[EvalRecord] = (),
                *, parent: Any = _UNSET, child: Any = _UNSET, selected_on: Any = None,
                selection_score: tuple[float, float] | None = None, **gate_kwargs: Any) -> Verdict:
    """Re-test a hill-climb WIN on fresh (case, seed) pairs.

    `parent` and `child` are the incumbent and the candidate, any objects: `evaluate(candidate, case, seed)` receives
    them, and the gate itself sees only the labels "parent" and "child", so a loop that re-proposes its incumbent
    gets a verdict (never ACCEPT for a true gain of zero) instead of an error. Omit both and `evaluate` receives the
    labels. `selection` holds the records that picked the child; a record naming `parent` or `child` by its str() is
    relabelled. A loop that kept only scores passes `selected_on=(cases, seed or seeds)` and
    `selection_score=(parent_score, child_score)` together instead. Selection records set `selection_gain` and
    exclude their (case, seed) pairs; they never decide (I1).
    """
    sel = list(selection)
    if (selected_on is None) != (selection_score is None):
        raise ValueError("confirm_win: pass selected_on=(cases, seed) and selection_score=(parent, child) together")
    if selected_on is not None and selection_score is not None:
        sel += _loop_selection(selected_on, selection_score)
    if "seeds" not in gate_kwargs:
        gate_kwargs["seeds"] = _reserve_seeds(len(cases), sel, gate_kwargs)
    ps_parent = None if parent is _UNSET else parent
    ps_child = None if child is _UNSET else child
    if callable(gate_kwargs.get("prescreen_input")):
        from ams_gate.prescreen.types import PreScreenInput

        inp = gate_kwargs["prescreen_input"](ps_parent, ps_child)
        if not isinstance(inp, PreScreenInput):
            raise TypeError("prescreen_input(parent, child) must return a PreScreenInput")
        gate_kwargs["prescreen_input"] = inp
    if parent is _UNSET and child is _UNSET:
        # labels only: the incumbent has an identity only when the loop names it (parent_id=); without one a cache
        # would mix different incumbents' scores under one stream, so it stays off (DESIGN-V02 6)
        if "parent_id" in gate_kwargs:
            first = min(gate_kwargs["seeds"]) if gate_kwargs.get("seeds") else 0
            pid = gate_kwargs.pop("parent_id")
            extra = auto_extras(gate_kwargs, parent_id=f"hill-climb:{pid}", eval_fn=evaluate, stream_seed=first)
            return gate(evaluate, cases=list(cases), selection=sel, **gate_kwargs, **extra)
        return gate(evaluate, cases=list(cases), selection=sel, **gate_kwargs)
    if parent is _UNSET or child is _UNSET:
        raise ValueError("confirm_win: pass both parent and child, or neither")
    objs = {"parent": parent, "child": child}
    if str(parent) != str(child):
        names = {str(parent): "parent", str(child): "child"}
        sel = [EvalRecord(names.get(r.candidate, r.candidate), r.case, r.seed, r.split, r.score) for r in sel]

    def labelled(name: str, case: str, seed: int) -> float:
        return evaluate(objs[name], case, seed)

    first = min(gate_kwargs["seeds"]) if gate_kwargs.get("seeds") else 0
    extra = auto_extras(gate_kwargs, parent_id=f"hill-climb:{parent}", eval_fn=evaluate, stream_seed=first)
    return gate(labelled, cases=list(cases), selection=sel, **gate_kwargs, **extra)


def confirmed_score(evaluate: Callable[[Any, str, int], float], cases: Sequence[str], best_score: float,
                    score: float, *, parent: Any, child: Any, selected_on: Any,
                    on_verdict: Callable[[Verdict], None] | None = None, **gate_kwargs: Any) -> float | None:
    """`best_score + paired_gain` when the gate ACCEPTs `child` over `parent` on fresh pairs, else None.

    `best_score` and `score` are the loop's own scores for the incumbent and the candidate on `selected_on`; they
    give `selection_gain` only. A loop that starts from a non-finite `best_score` (such as -inf) has no incumbent
    score to add the gain to: an ACCEPT then returns the child's mean score on the fresh pairs, which equals the
    incumbent's fresh mean plus `paired_gain`. The verdict goes to `on_verdict` (default: one line on stderr)."""
    # confirm_win is also the public fixed-panel noise diagnostic. Only this
    # adoption step makes a new decision on the strength of the remeasurement.
    chosen, selected_seeds = selected_on
    selected = list(chosen)
    family = gate_kwargs.pop("family", None)
    cases = list(cases)
    legacy = family is None
    if legacy:
        # Old one-line integrations supplied the complete pool. Avoid using
        # their own selection rows. Use confirm_win to retest those rows.
        unavailable = {key for c in selected for key in keys(c)}
        cases = [c for c in cases if not keys(c) & unavailable]
        if not cases:
            return None
        with _seed_lock:
            try:
                family = _defaults.setdefault(evaluate, automatic(gate_kwargs.get("alpha", 0.05)))
            except TypeError:
                family = _opaque
    if not isinstance(family, Family):
        raise TypeError("family must be a shared Family")
    selected_on = (selected, selected_seeds if isinstance(selected_seeds, int) else list(selected_seeds))
    sel = _loop_selection(selected_on, (best_score, score))
    if "seeds" not in gate_kwargs:
        gate_kwargs["seeds"] = _reserve_seeds(len(cases), sel, gate_kwargs)
    cache_setting = gate_kwargs.get("cache")
    try:
        gate_kwargs = family.options(gate_kwargs, cases, selected, gate_kwargs["seeds"])
    except Unavailable:
        return None
    if legacy:
        # Preserve the original EXACT stream contract for legacy callers.
        if cache_setting is None:
            gate_kwargs.pop("cache", None)
        else:
            gate_kwargs["cache"] = cache_setting
    child_fresh: list[float] = []

    def scored(candidate: Any, case: str, seed: int) -> float:
        x = evaluate(candidate, case, seed)
        if candidate is child:  # a typed-dict return ({"score": v, "type": ...}, DESIGN-V02 4.1) carries its score
            child_fresh.append(float(x["score"] if isinstance(x, dict) else x))
        return x

    if gate_kwargs.get("mode", "auto") == "auto" and "eval_id" not in gate_kwargs:
        from ams_gate.auto.cache import callable_id

        eid = callable_id(evaluate)  # the caller's eval, not this wrapper, names the cache (I7 c)
        if eid is not None:
            gate_kwargs["eval_id"] = eid

    v = confirm_win(scored, cases, parent=parent, child=child, selected_on=selected_on,
                    selection_score=(best_score, score), **gate_kwargs)
    if on_verdict is None:
        import sys

        print(f"ams-gate[hill-climb] {v.summary()}", file=sys.stderr, flush=True)
    else:
        on_verdict(v)
    if v.verdict != "ACCEPT":
        return None
    if not math.isfinite(best_score):
        return sum(child_fresh) / len(child_fresh)
    gain = v.stored_gain if v.stored_gain is not None else v.paired_gain  # auto: median-unbiased (C57)
    return float(best_score) + gain
