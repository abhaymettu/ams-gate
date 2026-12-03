"""Host hooks (DESIGN 5.1). Each hook replaces exactly one accept step of its host (I5) and nothing else."""

from __future__ import annotations

import sys
from collections.abc import Callable

from ams_gate.contracts import Verdict

OnVerdict = Callable[[str, Verdict], None]


def stderr_verdict(host: str) -> OnVerdict:
    """Default verdict sink: one human line per gated candidate on stderr."""

    def _print(label: str, v: Verdict) -> None:
        print(f"ams-gate[{host}] {label}: {v.summary()}", file=sys.stderr, flush=True)

    return _print
