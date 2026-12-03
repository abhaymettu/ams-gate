"""Seam types shared by every packet. Owner: lead. Workers ask for changes in RESULT.md; they never edit this file."""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

Split = Literal["selection", "confirm", "pilot", "heldout"]
VerdictName = Literal["ACCEPT", "REJECT", "NOISE", "UNDISCRIMINATED"]
StopReason = Literal[
    "lcb_above_min_gain",
    "ucb_below_min_gain",
    "budget_exhausted",
    "flip_failed",
    "placebo_matched",
]
ReliabilitySource = Literal["prior", "plan", "self"]
Mode = Literal["sequential", "fixed", "betting"]

VERDICTS: tuple[str, ...] = ("ACCEPT", "REJECT", "NOISE", "UNDISCRIMINATED")
STOP_REASONS: tuple[str, ...] = (
    "lcb_above_min_gain",
    "ucb_below_min_gain",
    "budget_exhausted",
    "flip_failed",
    "placebo_matched",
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

    def to_dict(self) -> dict[str, Any]:
        """JSON-safe: a non-finite float (the unbounded CI of a no-decision look) becomes None (null)."""
        return {k: (None if isinstance(v, float) and not math.isfinite(v) else v) for k, v in asdict(self).items()}

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, allow_nan=False)

    def summary(self) -> str:
        """One human line for stderr; stdout carries the JSON."""
        return (
            f"{self.verdict}: gain {self.paired_gain:+.4g} +- {self.se:.2g}, CI [{self.ci_low:+.4g}, {self.ci_high:+.4g}], "
            f"reliability {self.reliability:.2f} ({self.reliability_source}), shrunk gain {self.shrunk_gain:+.4g}, "
            f"n {self.n}, stop {self.stop_reason} [{self.mode}, alpha {self.alpha:g}]"
        )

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
    predicted_sequential_pairs: int  # deterministic boundary crossing at min_effect

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def summary(self) -> str:
        """One human line for stderr; stdout carries the JSON."""
        return (
            f"plan: {self.n_cases} cases x {self.n_seeds} seed(s) = {self.max_pairs} pairs for SE {self.expected_se:.3g}"
            f" (detect {self.min_effect:g} at power {self.power:g}, alpha {self.alpha:g}); sequential stops near"
            f" {self.predicted_sequential_pairs} pairs at that effect; G {self.g_coefficient:.2f}"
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
