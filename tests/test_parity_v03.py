"""bench.parity over the v0.3 arms: sim arms by code tree, live arms recomputed from their recorded logs."""

from __future__ import annotations

from bench import common, parity

SHA = common.statement_sha256(common.STATEMENT_V03)
TREE = {"ams_gate": "a", "bench": "b"}


def doc(arm: str, **kw) -> dict:
    base = {"arm": arm, "dirty": False, "statement_sha256": SHA, "code_tree": dict(TREE),
            "metrics": {"m": {"value": 0.5}}, "passed": True, "command": "python -m bench.s0 g2"}
    return {**base, **kw}


def test_sim_arm_fails_on_a_changed_tree_and_live_arm_on_changed_metrics() -> None:
    docs = {"S0G1": doc("S0G1"), "S0G8": doc("S0G8", code_tree={"ams_gate": "x", "bench": "b"}),
            "S0G2": doc("S0G2"), "S0G3": doc("S0G3"), "S0G4": doc("S0G4")}

    def recompute(arm: str, d: dict) -> dict:
        if arm == "S0G3":
            return {"metrics": {"m": {"value": 0.25}}, "passed": True}
        if arm == "S0G4":
            return {"metrics": d["metrics"], "passed": False}
        return {"metrics": d["metrics"], "passed": d["passed"]}

    out = parity.check_v03(docs, current_tree=TREE, recompute=recompute)
    assert out["S0G1"] == [] and out["S0G2"] == []
    assert "make sims-v03" in out["S0G8"][0]
    assert out["S0G3"] == ["recomputed metrics differ: ['m']"]
    assert out["S0G4"] == ["recomputed passed False != committed True"]


def test_v03_file_from_another_statement_or_dirty_tree_fails_without_replay() -> None:
    docs = {"AC": doc("AC", statement_sha256="0" * 64), "S0G5": doc("S0G5", dirty=True)}
    out = parity.check_v03(docs, current_tree=TREE, replay=False)
    assert out["AC"] == ["statement_sha256 does not match bench/STATEMENT-V03.md"]
    assert out["S0G5"] == ["dirty is True, must be false"]


def test_recompute_refuses_a_command_that_is_not_bench_s0() -> None:
    out = parity.check_v03({"S0G2": doc("S0G2", command="python -m bench.g1")}, current_tree=TREE)
    assert out["S0G2"][0].startswith("recompute failed: command")
