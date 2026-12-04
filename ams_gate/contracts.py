"""Seam types shared by every packet. Owner: lead. Workers ask for changes in RESULT.md; they never edit this file."""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

Split = Literal["selection", "confirm", "pilot", "heldout"]
VerdictName = Literal["ACCEPT", "REJECT", "NOISE", "UNDISCRIMINATED", "FUTILE", "ERROR", "SCREENED"]
Status = Literal["KEEP_SAMPLING", "ACCEPT", "REJECT", "NOISE", "FUTILE", "ERROR", "SCREENED"]
Route = Literal["EXACT", "BET-FIXED", "T"]
Outcome = Literal["binary", "bounded", "unbounded"]
StopReason = Literal[
    "lcb_above_min_gain",
    "ucb_below_min_gain",
    "budget_exhausted",
    "flip_failed",
    "placebo_matched",
    "horizon_reached",
    "certificate",
    "futility_e",
    "host_budget",
    "contract_error",
    "eval_error",
    "prescreen",
]
ReliabilitySource = Literal["prior", "plan", "self"]
Mode = Literal["sequential", "fixed", "betting", "auto"]
V01_MODES: tuple[str, ...] = ("sequential", "fixed", "betting")

VERDICTS: tuple[str, ...] = ("ACCEPT", "REJECT", "NOISE", "UNDISCRIMINATED", "FUTILE", "ERROR", "SCREENED")
STOP_REASONS: tuple[str, ...] = (
    "lcb_above_min_gain",
    "ucb_below_min_gain",
    "budget_exhausted",
    "flip_failed",
    "placebo_matched",
    "horizon_reached",
    "certificate",
    "futility_e",
    "host_budget",
    "contract_error",
    "eval_error",
    "prescreen",
)


@dataclass(frozen=True)
class EvalRecord:
    """One score of one candidate on one (case, seed). One JSON object per line in a .jsonl file."""

    candidate: str
    case: str
    seed: int
    split: Split
    score: float

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> EvalRecord:
        return cls(str(d["candidate"]), str(d["case"]), int(d["seed"]), d["split"], float(d["score"]))


@dataclass(frozen=True)
class Verdict:
    """The gate's answer. I3: every field below is always present."""

    verdict: VerdictName
    n: int  # fresh paired observations used
    paired_gain: float  # mean of child - parent over fresh pairs
    se: float  # case-clustered standard error of paired_gain
    ci_low: float
    ci_high: float
    reliability: float  # tau2 / (tau2 + se^2)
    reliability_source: ReliabilitySource
    shrunk_gain: float  # Kelley: mu0 + reliability * (paired_gain - mu0)
    stop_reason: StopReason
    mode: Mode
    alpha: float
    min_gain: float
    evals: int  # evaluate() calls spent (0 in offline mode)
    fresh_seeds: list[int] = field(default_factory=list)
    selection_seeds: list[int] = field(default_factory=list)
    selection_gain: float | None = None  # mean paired gain on selection records, never used to decide
    # v0.2.0 fields (DESIGN-V02 11.3). Set only in mode "auto"; a v0.1-mode verdict omits them from its JSON.
    outcome: Outcome | None = None
    type_source: str | None = None  # bool | eval | adapter | config | pilot | default
    route: Route | None = None
    guarantee: Literal["finite", "asymptotic"] | None = None
    horizon: int | None = None
    min_effect: float | None = None
    min_effect_source: Literal["user", "mde", "cold"] | None = None
    alpha_f: float | None = None
    futility_e: float | None = None  # futility e-value at the stop (EXACT, BET-FIXED); None on T
    calls: int | None = None  # evaluate() calls this gate spent (cached parent scores cost 0)
    cached_parent_calls: int | None = None  # parent scores read from the cache
    stored_gain: float | None = None  # DESIGN-V02 8: what a host adds to the stored score on ACCEPT
    selection_shrinkage: float | None = None  # paired_gain / selection_gain
    stratum_gains: dict[str, Any] | None = None
    plan_source: Literal["pilot", "history", "cold", "user"] | None = None
    realized_over_planned_se: float | None = None
    # {"flip": pass|fail|not_run, "placebo": pass|fail|not_run}; flip pass = the flip changed the output as the
    # claimed rule predicts; placebo fail = a placebo flip also changed it (placebo_matched); not_run also covers a
    # probe that ran but could not discriminate
    counterfactual: dict[str, str] | None = None
    cases_used: int | None = None  # distinct confirm cases read
    prescreen: dict[str, Any] | None = None  # Stage-0 result; omitted from JSON when None

    def to_dict(self) -> dict[str, Any]:
        """JSON-safe: a non-finite float (the unbounded CI of a no-decision look) becomes None (null).
        A v0.1-mode verdict keeps its v0.1.0 key set exactly (DESIGN-V02 claim A3)."""
        d = asdict(self)
        if self.prescreen is None:
            d.pop("prescreen")
        if self.mode in V01_MODES:
            for k in V02_FIELDS:
                d.pop(k)
        return {k: _json_safe(v) for k, v in d.items()}

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, allow_nan=False)

    def summary(self) -> str:
        """One human line for stderr; stdout carries the JSON."""
        if self.verdict == "SCREENED":
            return f"SCREENED: Stage 0 dropped the child before any confirm row, n 0 [{self.mode}, alpha {self.alpha:g}]"
        return (
            f"{self.verdict}: gain {self.paired_gain:+.4g} +- {self.se:.2g}, CI [{self.ci_low:+.4g}, {self.ci_high:+.4g}], "
            f"reliability {self.reliability:.2f} ({self.reliability_source}), shrunk gain {self.shrunk_gain:+.4g}, "
            f"n {self.n}, stop {self.stop_reason} [{self.mode}, alpha {self.alpha:g}]"
        )

V02_FIELDS: tuple[str, ...] = (
    "outcome", "type_source", "route", "guarantee", "horizon", "min_effect", "min_effect_source", "alpha_f",
    "futility_e", "calls", "cached_parent_calls", "stored_gain", "selection_shrinkage", "stratum_gains",
    "plan_source", "realized_over_planned_se", "counterfactual", "cases_used",
)


def _json_safe(v: Any) -> Any:
    if isinstance(v, float) and not math.isfinite(v):
        return None
    if isinstance(v, dict):
        return {k: _json_safe(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_json_safe(x) for x in v]
    return v


class ContractError(ValueError):
    """A score outside the gate's declared outcome type or bounds (DESIGN-V02 4.1). The gate ends ERROR."""


@dataclass(frozen=True)
class Row:
    """One scheduled confirm row: a distinct case and its seed label (DESIGN-V02 4.2, 6)."""

    case: str
    seed: int
    parent_cached: bool = False  # the parent score comes from the parent-stream cache (I7)


@dataclass(frozen=True)
class State:
    """Result of one `Gate.step(records)`: KEEP_SAMPLING with the next rows to score, or terminal with a Verdict."""

    status: Status
    t: int  # completed rows so far
    horizon: int
    verdict: Verdict | None = None  # set once status is terminal
    pending: tuple[Row, ...] = ()  # the next rows the gate wants, in order

    def next_rows(self, k: int) -> list[Row]:
        return list(self.pending[:k])


@dataclass(frozen=True)
class VarianceComponents:
    """G-study for a p x (s:c) design. Raw estimates may be negative; use the clipped ones."""

    p: float
    c: float
    s_c: float
    pc: float
    ps_c_e: float
    raw: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class Plan:
    """G-study components plus the D-study answer: how many cases and seeds the next gate needs."""

    components: VarianceComponents
    n_candidates: int
    n_cases_pilot: int
    n_seeds_pilot: int
    min_effect: float
    alpha: float
    power: float
    n_cases: int  # D-study: cases needed
    n_seeds: int  # D-study: seeds per case
    expected_se: float
    g_coefficient: float
    max_pairs: int  # n_cases * n_seeds, the fixed-n budget

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def summary(self) -> str:
        """One human line for stderr; stdout carries the JSON."""
        if self.verdict == "SCREENED":
            return f"SCREENED: Stage 0 dropped the child before any confirm row, n 0 [{self.mode}, alpha {self.alpha:g}]"
        return (
            f"plan: {self.n_cases} cases x {self.n_seeds} seed(s) = {self.max_pairs} pairs for SE {self.expected_se:.3g}"
            f" (detect {self.min_effect:g} at power {self.power:g}, alpha {self.alpha:g}); G {self.g_coefficient:.2f}"
        )


@dataclass(frozen=True)
class CounterfactualSpec:
    """One flip-one-fact probe. `base_case` is a dict of facts; flipping `flip_fact` makes rule and rival disagree;
    flipping `placebo_fact` changes a fact both rules treat the same (the placebo-flip control)."""

    task_id: str
    rule: str
    rival: str
    base_case: dict[str, Any]
    flip_fact: str
    placebo_fact: str | None = None
    oracle_cmd: str | None = None  # shell command reading a case JSON on stdin, printing the expected output


@dataclass(frozen=True)
class CounterfactualResult:
    task_id: str
    discriminates: bool  # rule and rival predict different outputs on the flipped case
    flip_passed: bool  # the edited agent matched the oracle on the flipped case
    # Set when spec.placebo_fact is set. True when the placebo also passed the check the edit passed: flipping only
    # the placebo fact (one neither rule uses) moved the agent's output just as the real flip did, so the probe cannot
    # tell the mechanism from the surface.
    placebo_passed: bool | None


@dataclass(frozen=True)
class InstalledFile:
    path: str  # relative to the install root
    action: Literal["create", "modify"]
    sha256_after: str
    backup_path: str | None  # set when action == "modify"


@dataclass(frozen=True)
class InstallManifest:
    """Written by `ams-gate init` to <root>/.ams-gate/manifest.json; `ams-gate uninstall` reverses it byte for byte."""

    ams_gate_version: str
    host: Literal["claude-code", "codex", "opencode", "cursor", "generic"]
    root: str
    files: list[InstalledFile]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def read_jsonl(path: str) -> list[EvalRecord]:
    with open(path, encoding="utf-8") as f:
        return [EvalRecord.from_dict(json.loads(line)) for line in f if line.strip()]
