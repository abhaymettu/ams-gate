"""GEPA (`gepa==0.1.4`) hook. The accept step is `GEPAEngine._run_reflective_batch`, which admits reflective proposals
that beat their parent on the minibatch. The patched step runs the engine's own criterion first (cheap minibatch
pre-filter), then the gate on fresh pairs from a confirm split the caller supplies, never GEPA's minibatch.

Two equivalent uses:

    gepa.optimize(..., seed=s, acceptance_criterion=AmsGateAcceptance(evaluate, confirm, seed=s))  # no patch
    ams_gate.integrations.gepa.patch(evaluate=evaluate, confirm=confirm)               # every engine in the process

`evaluate(candidate: dict[str, str], example, seed: int) -> float` scores one candidate on one confirm example.
Selection records name GEPA's trainset example ids and its run seed (`seed=`, the engine's own under `patch()`), so the
gate's fresh seeds start above it (I2); confirm cases are named `confirm:<i>` and never share a name with them (I1).
Each gated iteration of a run draws seeds no earlier iteration used, so no two verdicts share a (case, seed) pair.
Merge proposals keep GEPA's own merge rule: they do not pass through `_run_reflective_batch`.
"""

from __future__ import annotations

import functools
import hashlib
import math
import weakref
from collections.abc import Callable, Sequence
from typing import Any

from ams_gate.contracts import EvalRecord, Verdict
from ams_gate.gate import gate
from ams_gate.integrations import OnVerdict, auto_extras, stderr_verdict
from ams_gate.integrations.family import Unavailable, automatic, distinct

UPSTREAM_MODULES: list[str] = ["gepa.core.engine"]
ACCEPT_STEP = "gepa.core.engine.GEPAEngine._run_reflective_batch"
_CLASS, _METHOD = "GEPAEngine", "_run_reflective_batch"

CandidateEval = Callable[[dict[str, str], Any, int], float]

verdicts: list[Verdict] = []  # every verdict the patched step produced since the last patch()
_original: Callable | None = None
_config: dict[str, Any] = {}
_criteria: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()  # engine -> its criterion, kept across iterations


def _n_seeds(gate_kwargs: dict[str, Any], n_cases: int) -> int:
    """Seeds to reserve for one gate: enough for max_pairs over the cases, and at least a passed plan's n_seeds."""
    n = math.ceil(gate_kwargs.get("max_pairs", 200) / max(1, n_cases))
    return max(n, int(getattr(gate_kwargs.get("plan"), "n_seeds", 1) or 1))


class AmsGateAcceptance:
    """A GEPA `AcceptanceCriterion`: `inner` (default: GEPA's strict minibatch improvement) must pass first, then the
    gate must return ACCEPT on fresh pairs from `confirm`. The minibatch scores enter as selection records under
    their trainset ids and `seed` (pass the `seed` given to `gepa.optimize`): they give `selection_gain` only."""

    def __init__(self, evaluate: CandidateEval, confirm: Sequence[Any], *, seed: int = 0, inner: Any = None,
                 on_verdict: OnVerdict | None = None, **gate_kwargs: Any):
        if not confirm:
            raise ValueError("AmsGateAcceptance needs a non-empty confirm split")
        if "seeds" in gate_kwargs or "selection" in gate_kwargs:
            raise ValueError("AmsGateAcceptance sets seeds= and selection= itself (fresh seeds per iteration, the "
                             "minibatch as selection)")
        if inner is None:
            from gepa.strategies.acceptance import StrictImprovementAcceptance

            inner = StrictImprovementAcceptance()
        self.evaluate, self.confirm, self.inner, self.seed = evaluate, list(confirm), inner, int(seed)
        import json as _json

        # the confirm split's content enters the eval identity: two splits of one length never share a cache (I7 c)
        self._confirm_tag = "confirm:" + hashlib.sha256(
            _json.dumps(self.confirm, sort_keys=True, default=repr).encode()).hexdigest()[:16]
        self.on_verdict = on_verdict if on_verdict is not None else stderr_verdict("gepa")
        self.legacy = "family" not in gate_kwargs
        self.family = gate_kwargs.pop("family", None) or automatic(gate_kwargs.get("alpha", 0.05))
        self.selection_examples = gate_kwargs.pop("selection_examples", None)
        self.gate_kwargs = gate_kwargs
        self.refusals: dict[int, str] = {}
        self.verdicts: list[Verdict] = []
        self._next_seed = self.seed + 1  # first fresh seed the next gated iteration may use
        self._by_proposal: dict[int, Verdict | None] = {}

    def should_accept(self, proposal: Any, state: Any) -> bool:
        self.refusals.pop(id(proposal), None)
        if not self.inner.should_accept(proposal, state):
            self._by_proposal[id(proposal)] = None
            return False
        parent = state.program_candidates[proposal.parent_program_ids[0]]
        child = proposal.candidate
        before = proposal.subsample_scores_before or []
        after = proposal.subsample_scores_after or []
        ids = list(proposal.subsample_indices or range(len(before)))
        selection = [EvalRecord(name, str(i), self.seed, "selection", float(s))
                     for name, scores in (("parent", before), ("child", after)) for i, s in zip(ids, scores)]

        def evaluate(candidate: str, case: str, seed: int) -> Any:
            example = self.confirm[int(case.removeprefix("confirm:"))]
            # the raw value: a bool or {"type": ...} return declares the outcome type (DESIGN-V02 4.1)
            return self.evaluate(child if candidate == "child" else parent, example, seed)

        cases = [f"confirm:{i}" for i in range(len(self.confirm))]
        n_seeds = _n_seeds(self.gate_kwargs, len(cases))
        first, self._next_seed = self._next_seed, self._next_seed + n_seeds
        import json as _json

        selected = self.selection_examples
        if selected is None:
            if self.family.target == "cases":
                self.refusals[id(proposal)] = "selection examples required for fresh-case confirmation"
                return False
            selected = ids
        try:
            # Split labels are not identities. Compare payloads before renaming.
            if self.family.target == "seeds":
                distinct(self.confirm, selected, self.family.group)
            options = self.family.options(self.gate_kwargs, self.confirm, selected, range(first, first + n_seeds))
        except Unavailable as exc:
            self.refusals[id(proposal)] = str(exc)
            return False
        if self.legacy:
            if "cache" not in self.gate_kwargs:
                options.pop("cache", None)
            else:
                options["cache"] = self.gate_kwargs["cache"]
        pid = "gepa:" + hashlib.sha256(_json.dumps(parent, sort_keys=True, default=str).encode()).hexdigest()[:16]
        extra = auto_extras(options, parent_id=pid, eval_fn=self.evaluate, stream_seed=first,
                            eval_tag=self._confirm_tag)
        gk = {k: v for k, v in options.items() if k not in extra}
        if gk.get("prescreen") is not None:
            from ams_gate.prescreen.types import PreScreenInput

            builder = gk.get("prescreen_input")
            inp = (builder(parent, child) if callable(builder) else
                   PreScreenInput(candidate_text=_json.dumps(child, sort_keys=True, default=str),
                                  parent_text=_json.dumps(parent, sort_keys=True, default=str),
                                  selection=tuple(selection)))
            if not isinstance(inp, PreScreenInput):
                raise TypeError("prescreen_input(parent, child) must return a PreScreenInput")
            gk["prescreen_input"] = inp
        v = gate(evaluate, cases=cases, seeds=range(first, first + n_seeds), selection=selection, **gk,
                 **extra)
        self._by_proposal[id(proposal)] = v
        self.verdicts.append(v)
        self.on_verdict(f"iteration {state.i + 1} parent {proposal.parent_program_ids[0]}", v)
        return v.verdict == "ACCEPT"

    def reject_reason(self, proposal: Any, state: Any) -> str:
        if id(proposal) in self.refusals:
            return "ams-gate: " + self.refusals[id(proposal)]
        v = self._by_proposal.get(id(proposal))
        if v is None:
            return (f"minibatch: subsample score {sum(proposal.subsample_scores_after or [])} not better than "
                    f"{sum(proposal.subsample_scores_before or [])}")
        return f"ams-gate {v.summary()}"


def patch(*, evaluate: CandidateEval | None = None, confirm: Sequence[Any] = (), on_verdict: OnVerdict | None = None,
          **gate_kwargs: Any) -> None:
    """Gate every GEPA engine's accept step. Idempotent; a second call only replaces the configuration."""
    global _original
    from gepa.core import engine

    _config.clear()
    _config.update(evaluate=evaluate, confirm=list(confirm), on_verdict=on_verdict, gate_kwargs=gate_kwargs)
    verdicts.clear()
    _criteria.clear()
    if _original is not None:
        return
    cls = getattr(engine, _CLASS)
    original = vars(cls)[_METHOD]

    @functools.wraps(original)
    def _run_reflective_batch(self, proposals, state):
        own = self.acceptance_criterion
        if isinstance(own, AmsGateAcceptance):
            return original(self, proposals, state)
        if _config.get("evaluate") is None or not _config.get("confirm"):
            raise RuntimeError("ams_gate.integrations.gepa: call patch(evaluate=..., confirm=[...]) before optimizing")
        sink = _config["on_verdict"] or stderr_verdict("gepa")

        def record(label: str, v: Verdict) -> None:
            verdicts.append(v)
            sink(label, v)

        crit = _criteria.get(self)
        if crit is None or crit.inner is not own:
            crit = _criteria[self] = AmsGateAcceptance(_config["evaluate"], _config["confirm"], seed=self.seed,
                                                       inner=own, on_verdict=record, **_config["gate_kwargs"])
        # Read only in-memory data. Never fetch a remote dataset to run a check.
        if "selection_examples" not in _config["gate_kwargs"]:
            loaders = [self.reflective_proposer.trainset, self.valset]
            if all(hasattr(loader, "items") and isinstance(loader.items, list)
                   for loader in loaders if loader is not None):
                crit.selection_examples = [item for loader in loaders if loader is not None for item in loader.items]
            else:
                crit.selection_examples = None
        self.acceptance_criterion = crit
        try:
            return original(self, proposals, state)
        finally:
            self.acceptance_criterion = own

    setattr(cls, _METHOD, _run_reflective_batch)
    _original = original


def unpatch() -> None:
    """Restore GEPA's original accept step. Idempotent."""
    global _original
    if _original is None:
        return
    from gepa.core import engine

    setattr(getattr(engine, _CLASS), _METHOD, _original)
    _original = None
