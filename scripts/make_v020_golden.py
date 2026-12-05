"""Freeze v0.2.0 verdict JSON bytes for the Stage-0 parity grid.

Run once from the v0.2.0 tree before the prescreen seam changes:

    .venv/bin/python scripts/make_v020_golden.py

Each file under tests/golden/v020_verdicts is exactly one Verdict.to_json() byte string. The grid covers the EXACT,
BET-FIXED and T routes through gate, gate_many with three children and the cache on, and Gate.step.
"""

from __future__ import annotations

import hashlib
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ams_gate import gate, gate_many
from ams_gate.auto.engine import Core, Gate, GateMeta
from ams_gate.contracts import EvalRecord, Row

OUT = ROOT / "tests" / "golden" / "v020_verdicts"
CASES = [f"case-{i:02d}" for i in range(30)]
CHILDREN = ["child1", "child2", "child3"]


def digest(*parts: object) -> int:
    return int.from_bytes(hashlib.sha256("\x1f".join(map(str, parts)).encode()).digest()[:8], "big")


def binary_eval(candidate: str, case: str, seed: int) -> float:
    threshold = 45 if candidate == "parent" else 60
    return float(digest("binary", candidate, case, seed) % 100 < threshold)


def bounded_eval(candidate: str, case: str, seed: int) -> float:
    base = (digest("bounded", case, seed) % 1000) / 1000.0
    if candidate == "parent":
        return 0.1 + 0.7 * base
    lift = 0.03 + 0.01 * (CHILDREN.index(candidate) + 1) if candidate in CHILDREN else 0.06
    return min(0.95, 0.1 + 0.7 * base + lift)


def unbounded_eval(candidate: str, case: str, seed: int) -> float:
    center = (digest("unbounded", case, seed) % 2000 - 1000) / 500.0
    gain = 0.0 if candidate == "parent" else 0.2
    spread = (digest("unbounded", candidate, case, seed) % 1000) / 1000.0
    return center + gain + 0.1 * spread


ROUTES = {
    "exact_binary": ("binary", binary_eval, None),
    "bet_fixed_bounded": ("bounded", bounded_eval, (0.0, 1.0)),
    "t_unbounded": ("unbounded", unbounded_eval, None),
}


def write(name: str, data: str) -> None:
    (OUT / f"{name}.json").write_bytes(data.encode())


def make_gate_outputs() -> None:
    for label, (outcome, ev, bounds) in ROUTES.items():
        kwargs = {"outcome": outcome, "horizon": 24, "seeds": [11], "state_dir": None}
        if bounds is not None:
            kwargs["bounds"] = bounds
        v = gate(ev, cases=CASES[:24], **kwargs)
        write(f"{label}_gate", v.to_json())


def make_many_outputs() -> None:
    for label, (outcome, ev, bounds) in ROUTES.items():
        with tempfile.TemporaryDirectory(prefix="ams-gate-v020-golden-") as tmp:
            kwargs = {"outcome": outcome, "horizon": 24, "state_dir": tmp, "cache": True}
            if bounds is not None:
                kwargs["bounds"] = bounds
            _winner, verdicts = gate_many(ev, parent="parent", children=CHILDREN, cases=CASES[:24], **kwargs)
            for child in CHILDREN:
                write(f"{label}_gate_many_{child}", verdicts[child].to_json())


def make_step_outputs() -> None:
    for label, (outcome, ev, bounds) in ROUTES.items():
        core = Core({"binary": "EXACT", "bounded": "BET-FIXED", "unbounded": "T"}[outcome], 20)
        schedule = [Row(c, 7) for c in CASES[:20]]
        g = Gate(core, schedule=schedule, bounds=bounds, meta=GateMeta(outcome=outcome))
        records = [EvalRecord(cand, case, 7, "confirm", ev(cand, case, 7))
                   for case in CASES[:20] for cand in ("parent", "child")]
        st = g.step(records)
        if st.verdict is None:
            raise RuntimeError(f"{label} Gate.step grid did not terminate")
        write(f"{label}_gate_step", st.verdict.to_json())


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.json"):
        old.unlink()
    make_gate_outputs()
    make_many_outputs()
    make_step_outputs()
    print(f"wrote {len(list(OUT.glob('*.json')))} golden verdict files to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
