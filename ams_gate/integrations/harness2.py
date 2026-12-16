"""Harness² (`google-research/harness2`) hook. The adopt step is `harness2.core.selection.reflect_adoption`: after a
selection (the selector's `run_selection`, or `trivial_selection` for a k=1 final) Harness² reflects on the chosen
harness and adds it to the mode's library. The patched step first gates the chosen harness (child) against the base
harness (parent) on fresh pairs from a confirm split the caller supplies. On ACCEPT it adopts as before. On any other
verdict it adopts nothing: the library keeps the base, the task still delivers its selected output, and
`selection.json` records the verdict under `ams_gate` with an empty experience.

    ams_gate.integrations.harness2.patch(evaluate=evaluate, cases=confirm_cases)

`evaluate(harness_dir: pathlib.Path, case: str, seed: int) -> float` runs one harness on one confirm case.

A Harness² selection is a blind choice on the task's own deliverable and yields no scores, so there are no selection
records: the selecting task is the selection case, and the hook drops it from the confirm cases (I1). Each gated
adoption draws seeds no earlier adoption since `patch()` used, so no two verdicts share a (case, seed) pair (I2): seeds are reserved under a lock
before the gate runs, so concurrent adoptions and one that raised mid-gate never hand them on.
"""

from __future__ import annotations

import functools
import math
import threading
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from ams_gate.contracts import Verdict
from ams_gate.gate import gate
from ams_gate.integrations import OnVerdict, auto_extras, stderr_verdict
from ams_gate.integrations.family import Unavailable, automatic, keys

UPSTREAM_MODULES: list[str] = ["harness2.core.selection"]
ACCEPT_STEP = "harness2.core.selection.reflect_adoption"
_MODULE, _ATTR = "harness2.core.selection", "reflect_adoption"

HarnessEval = Callable[[Path, str, int], float]

verdicts: list[tuple[str, Verdict]] = []  # (task/mode/label, verdict) since the last patch()
_original: Callable | None = None
_config: dict[str, Any] = {}
_next_seed = 0  # first seed the next gated adoption may use
_seed_lock = threading.Lock()  # adoptions run concurrently under run_sweep(domain_parallel > 1)


def screen_input_for(builder: Any, parent: Path, child: Path) -> Any:
    """The Stage-0 input for one adoption: `builder(parent_dir, child_dir)`, a fixed PreScreenInput, or None. With
    no builder the screen gets no input (PASS unavailable:no_input): directory paths are not candidate text."""
    from ams_gate.prescreen.types import PreScreenInput

    if builder is None or isinstance(builder, PreScreenInput):
        return builder
    if not callable(builder):
        raise TypeError("prescreen_input must be a PreScreenInput or a callable(parent_dir, child_dir)")
    inp = builder(parent, child)
    if not isinstance(inp, PreScreenInput):
        raise TypeError("prescreen_input(parent, child) must return a PreScreenInput")
    return inp


def _gated(original: Callable) -> Callable:
    @functools.wraps(original)
    def reflect_adoption(task_id, sel, candidates, *, adapter, prop, work_dir, **kwargs):
        global _next_seed
        if not sel.ok or sel.chosen_is_base or sel.chosen_label not in candidates:
            return original(task_id, sel, candidates, adapter=adapter, prop=prop, work_dir=work_dir, **kwargs)
        evaluate_dir: HarnessEval | None = _config.get("evaluate")
        if evaluate_dir is None or not _config.get("cases"):
            raise RuntimeError("ams_gate.integrations.harness2: call patch(evaluate=..., cases=[...]) before running")
        family = _config.get("family")
        group = family.group if family else None
        excluded = {key for item in [str(task_id), *_config.get("selection_examples", ())]
                    for key in keys(item, group)}
        cases = [c for c in _config["cases"] if not keys(c, group) & excluded]
        dirs = {"parent": Path(adapter.base_harness()), "child": Path(work_dir) / "harnesses" / sel.chosen_label}

        def evaluate(candidate: str, case: str, seed: int) -> Any:
            return evaluate_dir(dirs[candidate], case, seed)  # raw: a bool or {"type": ...} declares the type (4.1)

        kw = _config["gate_kwargs"]
        n_seeds = max(math.ceil(kw.get("max_pairs", 200) / max(1, len(cases))),
                      int(getattr(kw.get("plan"), "n_seeds", 1) or 1))
        with _seed_lock:
            first, _next_seed = _next_seed, _next_seed + n_seeds
        if family is not None:
            try:
                kw = family.options(kw, cases, [str(task_id)], range(first, first + n_seeds))
            except Unavailable as exc:
                # Refusing an adoption must not abort the task or reflect it into the library.
                import importlib

                sel.ams_gate = {"verdict": "NOISE", "n": 0, "stop_reason": str(exc)}
                sel.experience = {}
                importlib.import_module(_MODULE)._persist(
                    sel, Path(work_dir) / "selection" / f"{sel.mode}{sel.k}",
                    str(candidates[sel.chosen_label].run_dir))
                return {}
        extra = auto_extras(kw, parent_id=f"harness2:{dirs['parent']}", eval_fn=evaluate_dir, stream_seed=first)
        # selection.json carries the full verdict to the host: more than one bit, so the cache stays off (6)
        extra.pop("cache", None)
        extra.pop("hooked", None)
        kw = {k: v for k, v in kw.items() if k != "cache"}
        if kw.get("mode", "auto") == "auto":
            kw["cache"] = False
        if kw.get("prescreen") is not None:
            kw = {**kw, "prescreen_input": screen_input_for(kw.get("prescreen_input"), dirs["parent"], dirs["child"])}
        v = gate(evaluate, cases=cases, seeds=range(first, first + n_seeds), **kw, **extra)
        label = f"{task_id} {sel.mode}{sel.k} {sel.chosen_label}"
        verdicts.append((label, v))
        (_config["on_verdict"] or stderr_verdict("harness2"))(label, v)
        sel.ams_gate = v.to_dict()  # Selection.to_dict() carries it into selection.json and the task summary
        if v.verdict == "ACCEPT":
            return original(task_id, sel, candidates, adapter=adapter, prop=prop, work_dir=work_dir, **kwargs)
        import importlib

        sel.experience = {}
        persist = importlib.import_module(_MODULE)._persist
        persist(sel, Path(work_dir) / "selection" / f"{sel.mode}{sel.k}", str(candidates[sel.chosen_label].run_dir))
        return {}

    return reflect_adoption


def patch(*, evaluate: HarnessEval | None = None, cases: Sequence[str] = (), on_verdict: OnVerdict | None = None,
          **gate_kwargs: Any) -> None:
    """Gate Harness²'s adopt step. Idempotent; a second call only replaces the configuration. The hook draws the
    fresh seeds itself and Harness² has no selection records, so `seeds` and `selection` are refused."""
    global _original, _next_seed
    import importlib

    for key in ("seeds", "selection", "records"):
        if key in gate_kwargs:
            raise ValueError(f"ams_gate.integrations.harness2.patch: {key}= is set by the hook (fresh seeds per "
                             "adoption, the selecting task excluded)")
    _config.clear()
    family = gate_kwargs.pop("family", None) or automatic(gate_kwargs.get("alpha", 0.05))
    _config.update(family=family, selection_examples=list(gate_kwargs.pop("selection_examples", ())),
                   evaluate=evaluate, cases=[str(c) for c in cases], on_verdict=on_verdict, gate_kwargs=gate_kwargs)
    verdicts.clear()
    _next_seed = 0
    if _original is not None:
        return
    module = importlib.import_module(_MODULE)
    original = getattr(module, _ATTR)
    setattr(module, _ATTR, _gated(original))
    _original = original


def unpatch() -> None:
    """Restore Harness²'s original adopt step. Idempotent."""
    global _original
    if _original is None:
        return
    import importlib

    setattr(importlib.import_module(_MODULE), _ATTR, _original)
    _original = None
    _config.clear()
