"""R3: G0 pass-all reaches the v0.2 simulation arms. bench.passall reruns an arm with a pass-all screen on every
gate() call and compares every verdict; bench.parity --prescreen pass-all checks its record."""

from __future__ import annotations

import sys
import types

from bench import common, passall
from bench.parity import check_passall

CASES = [f"c{i}" for i in range(24)]


def ev(candidate: str, case: str, seed: int) -> float:
    return float((hash((candidate, case, seed)) % 7) / 7.0)


def fake_arm(monkeypatch):
    """A stand-in arm that imports gate by name, as the sim arms do, and calls it a few times."""
    from ams_gate.gate import gate

    mod = types.ModuleType("bench.fakearm")
    mod.gate = gate

    def main(argv):
        for i in range(3):
            mod.gate(ev, parent="p", child=f"c{i}", cases=CASES, outcome="bounded", bounds=(0.0, 1.0), stream_seed=i)
        mod.gate(ev, parent="p", child="cx", cases=CASES, mode="sequential")
        return 0

    mod.main = main
    monkeypatch.setitem(sys.modules, "bench.fakearm", mod)
    monkeypatch.setitem(passall.SMOKE, "FakeArm", [])


def run(arm="FakeArm"):
    off, n_off, _ = passall._run(arm, [], pass_all=False)
    on, n_on, und = passall._run(arm, [], pass_all=True)
    return sum((off - on).values()) + sum((on - off).values()), n_off, n_on, und


def test_pass_all_changes_no_verdict(monkeypatch):
    fake_arm(monkeypatch)
    assert run() == (0, 4, 4, 0)


def test_negative_controls_a_dropping_or_failing_screen_is_caught(monkeypatch):
    fake_arm(monkeypatch)
    from ams_gate.prescreen.types import PreScreenResult

    def drop(_inp):
        return PreScreenResult(action="DROP", stage="lint", reason="noop", scores={}, max_score=None, model_id=None,
                               lock_sha=None, latency_ms=0.0, status="ok", enforced=True)

    monkeypatch.setattr(passall, "_pass_screen", drop)
    changed, *_ = run()
    assert changed > 0  # SCREENED verdicts differ from the off run

    def boom(_inp):
        raise RuntimeError("screen failed")

    monkeypatch.setattr(passall, "_pass_screen", boom)
    _changed, _n_off, _n_on, und = run()
    assert und == 4  # fail-open PASS with an error status is not a pass-all run


def test_parity_check_needs_every_arm_on_the_current_tree():
    tree = {"ams_gate": "a", "bench": "b"}
    good = {"smoke": False, "dirty": False, "code_tree": tree,
            "arms": {a: {"verdicts": 5, "verdicts_off": 5, "changed": 0, "undetermined": 0}
                     for a in common.SIM_ARMS_V02}}
    assert check_passall(good, current_tree=tree) == []
    assert check_passall(None, current_tree=tree)
    assert check_passall({**good, "code_tree": {"ams_gate": "x", "bench": "b"}}, current_tree=tree)
    assert check_passall({**good, "smoke": True}, current_tree=tree)
    missing = {**good, "arms": {k: v for k, v in good["arms"].items() if k != "G2"}}
    assert any("G2" in p for p in check_passall(missing, current_tree=tree))
    bad = {**good, "arms": {**good["arms"], "N0v2": {"verdicts": 5, "verdicts_off": 5, "changed": 1,
                                                       "undetermined": 0}}}
    assert check_passall(bad, current_tree=tree)
