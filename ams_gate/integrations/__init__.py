"""Host hooks (DESIGN 5.1). Each hook replaces exactly one accept step of its host (I5) and nothing else."""

from __future__ import annotations

import sys
from collections.abc import Callable
from typing import Any

from ams_gate.contracts import Verdict

OnVerdict = Callable[[str, Verdict], None]


def auto_extras(gate_kwargs: dict[str, Any], *, parent_id: str, eval_fn: Any, stream_seed: int,
                eval_tag: str = "") -> dict[str, Any]:
    """Keyword arguments a hook adds in mode auto (DESIGN-V02 6, 11.2): the parent-score cache (used only when the
    gate routes EXACT), the incumbent's stream id, the eval identity, a fresh row permutation per gate. The host
    still sees one bit per gate (hooked: inside the section 6 contract). `eval_tag` adds what the callable's name
    does not identify (the confirm split's content) to the eval identity (I7 c). Explicit v0.1 modes get nothing."""
    if gate_kwargs.get("mode", "auto") != "auto":
        return {}
    from ams_gate.auto.cache import callable_id

    eid = gate_kwargs.get("eval_id") or callable_id(eval_fn)
    if eid is None:  # an eval its name and code do not identify gets no cache (I7 c)
        return {k: v for k, v in {"stream_seed": stream_seed, "hooked": True}.items() if k not in gate_kwargs}
    eid += f"#{eval_tag}" if eval_tag else ""
    out = {"cache": True, "parent_id": parent_id, "eval_id": eid, "stream_seed": stream_seed, "hooked": True}
    # a tagged eval_id replaces the caller's own (the caller drops its eval_id): the split stays in the identity
    return {k: v for k, v in out.items() if k not in gate_kwargs or (k == "eval_id" and eval_tag)}


def stderr_verdict(host: str) -> OnVerdict:
    """Default verdict sink: one human line per gated candidate on stderr."""

    def _print(label: str, v: Verdict) -> None:
        print(f"ams-gate[{host}] {label}: {v.summary()}", file=sys.stderr, flush=True)

    return _print
