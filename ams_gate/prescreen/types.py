"""Stage-0 prescreen seam types (DESIGN-V03 2): input, result and the drop-only Screen protocol."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal, Protocol

from ams_gate.contracts import EvalRecord

PreScreenAction = Literal["PASS", "DROP"]
PreScreenStage = Literal["lint", "jev", "none"]
PreScreenKind = Literal["prompt", "code", "spec"]


@dataclass(frozen=True)
class PreScreenInput:
    """Everything Stage-0 may read (I10): the child and parent text, optional host context and selection records."""

    candidate_text: str
    parent_text: str
    diff: str | None = None
    task_brief: str | None = None
    kind: PreScreenKind | None = None
    case_targets: tuple[str, ...] | None = None
    selection: tuple[EvalRecord, ...] = ()
    traces: tuple[str, ...] = ()


@dataclass(frozen=True)
class PreScreenResult:
    """One screen answer. Stage-0 is drop-only: PASS means the v0.2 gate runs unchanged, never an accept signal."""

    action: PreScreenAction
    stage: PreScreenStage
    reason: str | None
    scores: dict[str, float]
    max_score: float | None
    model_id: str | None
    lock_sha: str | None
    latency_ms: float | None
    status: str
    trace_truncated: bool = False
    audited: bool = False
    enforced: bool = False
    cached: bool = False
    egress: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class Screen(Protocol):
    """A stage-0 screen: a function of PreScreenInput only, never of rows, cache, ledger or verdicts."""

    def __call__(self, inp: PreScreenInput) -> PreScreenResult:
        ...
