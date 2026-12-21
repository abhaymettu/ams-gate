"""S7 bench arms (P4): results files match the schema and the frozen STATEMENT; simulation arms replay from their seeds.

Claims: C77 and C78 (results schema, statement hash, passed null for R1 and R2); C14 to C18 and C52 through the
committed N0 and K1 numbers, which the replays below tie to the code at HEAD.
"""

from __future__ import annotations

import json
import math

import numpy as np
import pytest

from bench import k1, n0, s1
from bench.common import RESULTS, expected_statement_sha

ARMS = ("N0", "K1", "S1", "R1", "R2")
SIM_ARMS = ("N0", "K1", "S1")
KEYS = {"arm", "statement_sha256", "git_commit", "command", "config", "seeds", "n", "metrics", "pass_bar", "passed",
        "logs"}


def load(arm: str) -> dict:
    path = RESULTS / f"{arm}.json"
    if not path.is_file():
        pytest.skip(f"results/{arm}.json not written yet")
    return json.loads(path.read_text(encoding="utf-8"))


def finite(x: object) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(float(x))


def test_simulation_workers_respect_cpu_allocation(monkeypatch):
    monkeypatch.setattr(n0.os, "cpu_count", lambda: 12)
    monkeypatch.setenv("HEAVY_CORES", "2")
    assert n0.workers() == 2
    monkeypatch.setenv("HEAVY_CORES", "invalid")
    assert n0.workers() == 8


@pytest.mark.parametrize("arm", ARMS)
def test_c77_c78_schema_and_statement_hash(arm: str) -> None:
    doc = load(arm)
    assert set(doc) == KEYS
    assert doc["arm"] == arm
    assert doc["statement_sha256"] == expected_statement_sha(doc), "the arm's statement changed after it ran: rerun"
    assert isinstance(doc["seeds"], list) and doc["seeds"]
    assert isinstance(doc["n"], int) and doc["n"] > 0
    assert doc["pass_bar"]
    if arm in ("R1", "R2"):
        assert doc["passed"] is None
        assert doc["logs"] == f"results/logs/{arm}/"
    for name, m in doc["metrics"].items():
        assert set(m) == {"value", "ci_low", "ci_high", "n"}, name
        assert finite(m["value"]), name
        assert isinstance(m["n"], int) and m["n"] >= 0, name
        assert (m["ci_low"] is None) == (m["ci_high"] is None), name
        if m["ci_low"] is not None:
            assert m["ci_low"] <= m["value"] <= m["ci_high"], name


def failed_checks(doc: dict) -> list[str]:
    checks = doc["config"].get("checks", doc["config"].get("cell_pass", {}))
    return [k for k, ok in checks.items() if not ok]


@pytest.mark.parametrize("arm", SIM_ARMS)
def test_sim_arm_passed_or_failure_stated(arm: str) -> None:
    doc = load(arm)
    assert isinstance(doc["passed"], bool)
    failed = failed_checks(doc)
    assert doc["passed"] == (not failed), f"passed={doc['passed']} disagrees with failed checks {failed}"


def test_c15_c18_n0_cells_within_bar() -> None:
    doc = load("N0")
    bar = doc["config"]["threshold"]
    assert bar == pytest.approx(0.05 + 2 * math.sqrt(0.05 * 0.95 / 10_000))
    for cell in doc["config"]["cells"]:
        rate = doc["metrics"][f"{cell}.false_accept_rate"]
        assert rate["n"] == 10_000
        assert doc["config"]["cell_pass"][cell] == (rate["value"] <= bar)


def test_n0_replay() -> None:
    doc = load("N0")
    assert doc["seeds"] == [n0.SEED]
    want = doc["config"]["replay"]
    for ci, cell in enumerate(doc["config"]["cells"]):
        _, _, codes, pairs = n0.run_chunk((ci, 0, want["gates"]))
        assert n0.replay_counts(codes, pairs) == want["cells"][cell], cell


@pytest.mark.parametrize("k,sigma", [(0.0, 1.0), (3.0, 1.0), (4.0, 2.0)])
def test_k1_replay(k: float, sigma: float) -> None:
    doc = load("K1")
    want = doc["config"]["replay"]
    ci = k1.cells().index((k, sigma))
    _, _, codes, pairs = k1.run_chunk((ci, 0, want["gates"]))
    for mi, mode in enumerate(k1.MODES):
        assert k1.replay_counts(codes[mi], pairs[mi]) == want["cells"][f"{mode}.k{k:g}.sd{sigma:g}"]


def test_c52_k1_fixed_matches_analytic_power_and_plan_replays() -> None:
    doc = load("K1")
    for k in k1.KS:
        for sigma in k1.SIGMAS:
            key = f"fixed.k{k:g}.sd{sigma:g}"
            assert doc["metrics"][f"{key}.expected_accept_rate"]["value"] == pytest.approx(k1.expected_fixed(k))
    p = k1.plan(k1.pilot_records(), min_effect=3 / math.sqrt(k1.N), alpha=k1.ALPHA)
    pinned = dict(doc["config"]["plan_pilot"]["plan"])
    predicted = pinned.pop("predicted_sequential_pairs")  # a v0.1.0 Plan field, recomputed by bench/k1.py
    assert p.to_dict() == pinned
    sd = math.sqrt(2.0 * (p.components.pc + p.components.ps_c_e))
    assert predicted == k1.v01_predicted_sequential_pairs(sd, 3 / math.sqrt(k1.N), k1.ALPHA, p.max_pairs)
    assert doc["metrics"]["plan.predicted_sequential_pairs"]["value"] == predicted


def test_c88_k1_betting_replay() -> None:
    doc = load("K1")
    betting = doc["config"]["betting"]
    if isinstance(betting, str):
        pytest.skip(betting)
    want = betting["replay"]
    _, _, codes, pairs = k1.run_betting_chunk((0, 0, want["gates"]))
    for mi, mode in enumerate(("betting", "sequential")):
        assert k1.replay_counts(codes[mi], pairs[mi]) == want["cells"][f"{mode}.k0"]


def test_s1_replay() -> None:
    doc = load("S1")
    cfg = doc["config"]
    for arm in s1.ARMS:
        for r, want in enumerate(cfg["replay"]["arms"][arm]):
            assert s1.run_one((s1.SEED, r, arm, cfg["minibatch"][arm])) == pytest.approx(want), (arm, r)


def test_s1_matched_minibatch_from_pilot() -> None:
    doc = load("S1")
    assert doc["config"]["minibatch"]["naive_matched"] == round(doc["metrics"]["pilot.ams-gate.evals"]["value"] / 200)


def test_mean_metric_one_value_has_null_bounds() -> None:
    m = n0.mean_metric(np.array([0.25]))
    assert (m["value"], m["ci_low"], m["ci_high"], m["n"]) == (0.25, None, None, 1)


def test_r1r2_seed_labels_fresh_per_run() -> None:
    from bench.r1r2 import data
    from bench.r1r2.run import R2_RUNS, confirm_seed, heldout_seeds

    runs = [*R2_RUNS, 4, 5, 6]
    held = [set(heldout_seeds(r)) for r in runs]
    gate_labels = [{confirm_seed(r, s) for s in range(r + 1, r + 500)} for r in runs]  # hook seeds of 499 gates
    every = [*held, *gate_labels]
    assert sum(len(s) for s in every) == len(set().union(*every))  # no label shared by two runs, gates or uses
    assert data.PILOT_SEED_LABEL not in set().union(*every)


def test_r1_classify_zero_gain_zero_se_is_noise() -> None:
    from bench.r1r2.report import classify

    assert classify(0.0, 0.0) == "noise"  # an accepted edit identical to its parent
    assert (classify(0.05, 0.02), classify(-0.05, 0.02), classify(0.01, 0.02)) == ("replicate", "worse", "noise")


def test_r1r2_look_audit_counts_zero_se_looks() -> None:
    from ams_gate import EvalRecord
    from bench.r1r2.looks import _summary, gate_module, recording

    def looks_of(diff) -> list[dict]:
        records = [EvalRecord(cand, f"c{i}", 0, "confirm", score)
                   for i in range(60) for cand, score in (("parent", 0.0), ("child", diff(i)))]
        looks: list[dict] = []
        with recording(looks):
            gate_module.gate(records=records, mode="sequential")
        return looks

    constant = _summary([looks_of(lambda i: 1.0)])  # every pair +1: SE 0 with a nonzero mean at every look
    assert constant["looks"] >= 1 and constant["looks_se_zero_mean_nonzero"] == constant["looks"]
    assert constant["stopping_looks_se_zero"] == 1
    varied = _summary([looks_of(lambda i: float(i % 3 == 0) - float(i % 3 == 1))])  # control: SE > 0 at every look
    assert varied["looks"] > 1 and varied["looks_se_zero"] == 0 and varied["min_cases_at_a_look"] == 20
    assert gate_module.clustered_se.__name__ == "clustered_se"  # restored after the block


def test_r2_gepa_run_dir_is_owned(tmp_path, monkeypatch) -> None:
    from bench.r1r2 import run

    monkeypatch.setattr(run, "R2_LOGS", tmp_path / "logs-a")
    run_dir = tmp_path / "gepa" / "naive-run1"
    run._claim_run_dir(run_dir)
    run._claim_run_dir(run_dir)  # the run that made it resumes it
    monkeypatch.setattr(run, "R2_LOGS", tmp_path / "logs-b")  # another log folder (a smoke) must not touch it
    with pytest.raises(SystemExit, match="another run"):
        run._claim_run_dir(run_dir)
    (tmp_path / "gepa" / "naive-run2").mkdir()
    with pytest.raises(SystemExit, match="another run"):  # state with no owner
        run._claim_run_dir(tmp_path / "gepa" / "naive-run2")


def test_r2_resumed_gate_labels_move_past_scored_ones(tmp_path, monkeypatch) -> None:
    from bench.r1r2 import run
    from bench.r1r2.executor import CallLog

    monkeypatch.setattr(run, "R2_LOGS", tmp_path)
    assert run._label_offsets() == {}
    log = CallLog(tmp_path / "confirm.jsonl")
    for arm, r, s in (("ams-gate", 1, 2), ("ams-gate", 1, 11), ("ams-gate", 2, 5), ("naive", 3, 9)):
        log.write(arm=arm, run=r, seed=run.confirm_seed(r, s))
    off = run._label_offsets()
    assert off == {1: 11, 2: 5}
    assert run.confirm_seed(1, 2 + off[1]) > run.confirm_seed(1, 11)  # the resumed hook's first seed is 2
