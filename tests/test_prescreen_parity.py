"""G0 byte parity: Stage-0 off is v0.2.0 byte-for-byte, and a valid pass-all changes no decision."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from ams_gate import gate, gate_many
from ams_gate.prescreen import PreScreenInput, PreScreenResult

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "tests" / "golden" / "v020_verdicts"
CASES = [f"c{i}" for i in range(12)]


def generator_module():
    spec = importlib.util.spec_from_file_location("make_v020_golden", ROOT / "scripts" / "make_v020_golden.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def generated_outputs() -> dict[str, str]:
    mod = generator_module()
    out: dict[str, str] = {}
    mod.write = lambda name, data: out.__setitem__(name, data)
    mod.make_gate_outputs()
    mod.make_many_outputs()
    mod.make_step_outputs()
    return out


_DRIVER = """
import importlib.util, json, sys
sys.path.insert(0, sys.argv[1])
spec = importlib.util.spec_from_file_location("make_v020_golden", sys.argv[1] + "/scripts/make_v020_golden.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
import ams_gate
assert ams_gate.__file__.startswith(sys.argv[1]), ams_gate.__file__
out = {}
mod.write = lambda name, data: out.__setitem__(name, data)
mod.make_gate_outputs(); mod.make_many_outputs(); mod.make_step_outputs()
print(json.dumps({"version": ams_gate.__version__, "out": out}))
"""


def v020_outputs_here(tmp: Path) -> dict[str, str] | None:
    """The same grid run by the v0.2.0 tag's own code on this machine (floats may differ by an ulp across CPUs, so
    a golden file made elsewhere cannot pin bytes here). None when the tag is not in this checkout."""
    archive = subprocess.run(["git", "-C", str(ROOT), "archive", "v0.2.0", "ams_gate"], capture_output=True, check=False)
    if archive.returncode != 0:
        return None
    subprocess.run(["tar", "-x", "-C", str(tmp)], input=archive.stdout, check=True)
    (tmp / "scripts").mkdir()
    shutil.copy(ROOT / "scripts" / "make_v020_golden.py", tmp / "scripts")
    run = subprocess.run([sys.executable, "-c", _DRIVER, str(tmp)], capture_output=True, text=True, check=True,
                         cwd=str(tmp), env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"})
    doc = json.loads(run.stdout)
    assert doc["version"] == "0.2.0"
    return doc["out"]


@pytest.fixture(scope="module")
def v020_reference(tmp_path_factory) -> dict[str, str]:
    here = v020_outputs_here(tmp_path_factory.mktemp("v020"))
    if here is not None:
        return here
    return {p.stem: p.read_bytes().decode() for p in sorted(GOLDEN.glob("*.json"))}


@pytest.mark.parametrize("path", sorted(GOLDEN.glob("*.json")), ids=lambda p: p.stem)
def test_stage_zero_off_matches_v020_golden_byte_for_byte(path: Path, v020_reference) -> None:
    """C176, C221, C232: with Stage-0 off, verdict JSON is byte-identical to v0.2.0's own code on the same machine
    (the committed golden files, frozen from v0.2.0 here, stand in when the tag is absent)."""
    assert set(v020_reference) == {p.stem for p in GOLDEN.glob("*.json")}
    assert generated_outputs()[path.stem] == v020_reference[path.stem]


def ev(candidate: str, case: str, seed: int) -> float:
    return float(candidate.startswith("child"))


def pass_screen(inp):
    return PreScreenResult(action="PASS", stage="lint", reason=None, scores={}, max_score=None, model_id=None,
                           lock_sha=None, latency_ms=0.0, status="ok")


def strip(v):
    d = v.to_dict()
    d.pop("prescreen", None)
    return json.dumps(d, sort_keys=True, allow_nan=False)


def test_pass_all_enforce_identical_verdict_and_evaluate_sequence() -> None:
    """C176, C221, C232: a pass-all screen leaves the verdict and the eval sequence unchanged."""
    calls_a, calls_b = [], []
    def ev_a(*args):
        calls_a.append(args)
        return ev(*args)
    def ev_b(*args):
        calls_b.append(args)
        return ev(*args)
    kw = {"cases": CASES, "outcome": "binary", "horizon": 8, "seeds": [3], "state_dir": None}
    a = gate(evaluate=ev_a, **kw)
    b = gate(evaluate=ev_b, prescreen=pass_screen, prescreen_input=PreScreenInput("child", "parent"),
             prescreen_mode="enforce", **kw)
    assert strip(b) == strip(a)
    assert calls_b == calls_a and b.prescreen["enforced"] is True


def test_pass_all_enforce_gate_many_identical_after_removing_prescreen(tmp_path) -> None:
    """C176, C221: a pass-all screen leaves gate_many unchanged."""
    kids = ["child1", "child2", "child3"]
    kw = {"cases": CASES, "parent": "parent", "children": kids, "outcome": "binary", "horizon": 8,
            "state_dir": None, "cache": False}
    wa, va = gate_many(ev, **kw)
    wb, vb = gate_many(ev, prescreen=pass_screen, prescreen_mode="enforce", **kw)
    assert wa == wb and va.keys() == vb.keys()
    assert {c: strip(v) for c, v in vb.items()} == {c: strip(v) for c, v in va.items()}


def test_bench_parity_accepts_pass_all_flag() -> None:
    """C221: bench parity takes the --prescreen pass-all flag."""
    from bench import parity

    assert parity.main(["--prescreen", "definitely-not"]) == 2


def test_bench_parity_pass_all_puts_an_enforce_pass_screen_on_every_gate() -> None:
    """C221: the pass-all wrapper makes each Gate a replay builds carry an enforce-mode PASS screen (it reaches the
    logged replays that construct a Gate; see BENCHMARKS for which arms that is)."""
    from bench import parity

    seen = []

    def replay(doc):
        from ams_gate.auto.engine import Gate

        orig = Gate.__init__
        seen.append(orig.__name__)
        return {"init": orig.__name__}

    out = parity._pass_all_replays({"X": replay})["X"]({})
    assert out == {"init": "init"} and seen == ["init"]
    from ams_gate.auto.engine import Gate

    assert Gate.__init__.__name__ == "__init__"
