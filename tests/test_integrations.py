"""S6 host hooks against the real hosts: GEPA 0.1.4 end to end through `gepa.optimize` with a scripted proposer, and
Harness²'s own demo through its adopt step. Claim IDs from .design-gate/CLAIMS.lock.md."""

from __future__ import annotations

import hashlib
import importlib
import importlib.util
import inspect
import json
import math
import os
from typing import Any

import gepa
import pytest
from gepa.core.adapter import EvaluationBatch

from ams_gate.contracts import EvalRecord
from ams_gate.integrations import gepa as gepa_hook
from ams_gate.integrations import hillclimb

TRAIN = [{"id": i} for i in range(6)]
VAL = [{"id": 100 + i} for i in range(6)]
CONFIRM = [{"id": 1000 + i} for i in range(40)]


def noise(*key) -> float:
    """Deterministic noise in [-0.1, 0.1] per key."""
    h = int(hashlib.sha256(repr(key).encode()).hexdigest()[:8], 16)
    return (h / 0xFFFFFFFF - 0.5) * 0.2


def true_score(text: str, ex: dict) -> float:
    """base: 0.5. lucky: 1.0 on training examples only (a minibatch winner with no real gain). good: 0.8."""
    if text == "lucky":
        return 1.0 if ex["id"] < 100 else 0.5
    return {"base": 0.5, "good": 0.8}[text]


def confirm_eval(candidate: dict, ex: dict, seed: int) -> float:
    return true_score(candidate["prompt"], ex) + noise(candidate["prompt"], ex["id"], seed)


class Adapter:
    propose_new_texts = None

    def evaluate(self, batch, candidate, capture_traces=False):
        scores = [true_score(candidate["prompt"], ex) for ex in batch]
        return EvaluationBatch(outputs=[None] * len(batch), scores=scores,
                               trajectories=[{}] * len(batch) if capture_traces else None)

    def make_reflective_dataset(self, candidate, eval_batch, components_to_update):
        return {c: [{"Inputs": "x", "Generated Outputs": "y", "Feedback": "z"}] for c in components_to_update}


class Proposer:
    def __init__(self, edit: str):
        self.edit = edit

    def __call__(self, candidate, reflective_dataset, components_to_update) -> dict[str, str]:
        return {"prompt": self.edit}


def optimize(edit: str, seed: int = 0, **kw):
    return gepa.optimize(seed_candidate={"prompt": "base"}, trainset=TRAIN, valset=VAL, adapter=Adapter(),
                         custom_candidate_proposer=Proposer(edit),
                         reflection_minibatch_size=3, max_metric_calls=24, seed=seed, **kw)


def texts(result) -> list[str]:
    return [c["prompt"] for c in result.candidates]


@pytest.fixture
def unpatched():
    yield
    gepa_hook.unpatch()
    importlib.import_module("ams_gate.integrations.harness2").unpatch()


GATE: dict[str, Any] = {"mode": "sequential", "max_pairs": 80, "min_pairs": 20}


def test_gepa_stock_accepts_a_minibatch_winner(unpatched):
    assert texts(optimize("lucky")) == ["base", "lucky"]  # the failure the hook exists to stop


# Claims: C19, C57
def test_gepa_patch_rejects_minibatch_winner_c19_c57(unpatched):
    gepa_hook.patch(evaluate=confirm_eval, confirm=CONFIRM, **GATE)
    result = optimize("lucky")
    assert texts(result) == ["base"]
    assert gepa_hook.verdicts and all(v.verdict != "ACCEPT" for v in gepa_hook.verdicts)
    v = gepa_hook.verdicts[0]
    assert v.selection_gain == pytest.approx(0.5)  # minibatch gain, recorded, never deciding
    assert abs(v.paired_gain) < 0.1 and v.evals == 2 * v.n
    assert set(v.fresh_seeds).isdisjoint(v.selection_seeds)


# Claims: C19, C57
def test_gepa_patch_accepts_a_real_gain_c19_c57(unpatched):
    gepa_hook.patch(evaluate=confirm_eval, confirm=CONFIRM, **GATE)
    result = optimize("good")
    assert texts(result) == ["base", "good"]
    v = gepa_hook.verdicts[0]
    assert v.verdict == "ACCEPT" and v.paired_gain == pytest.approx(0.3, abs=0.05)
    # C57: the pool stores GEPA's full-valset score for the accepted child, never the minibatch score.
    assert result.val_aggregate_scores[1] == pytest.approx(0.8)


# Claims: C92
def test_gepa_verdicts_go_to_on_verdict_and_list_labeled_c92(unpatched):
    seen: list[tuple[str, object]] = []
    gepa_hook.patch(evaluate=confirm_eval, confirm=CONFIRM, on_verdict=lambda label, v: seen.append((label, v)), **GATE)
    result = optimize("good")
    assert [v for _, v in seen] == gepa_hook.verdicts and len(seen) >= 1
    label, v = seen[0]
    assert label.startswith("iteration ") and " parent " in label
    assert v.paired_gain == pytest.approx(0.3, abs=0.05)  # the fresh gain travels with the verdict
    assert result.val_aggregate_scores[1] == pytest.approx(0.8)  # GEPA's own pool score, untouched


def test_gepa_criterion_without_patch(unpatched):
    crit = gepa_hook.AmsGateAcceptance(confirm_eval, CONFIRM, on_verdict=lambda label, v: None, **GATE)
    assert texts(optimize("lucky", acceptance_criterion=crit)) == ["base"]
    assert crit.verdicts and crit.verdicts[0].verdict != "ACCEPT"


# Claims: C19, C3 (open R6: selection records carry GEPA's run seed and its trainset example ids)
def test_gepa_selection_records_carry_run_seed_and_example_ids_c19(unpatched, monkeypatch):
    calls: list[dict] = []
    real = gepa_hook.gate

    def spy(*args, **kw):
        calls.append(kw)
        return real(*args, **kw)

    monkeypatch.setattr(gepa_hook, "gate", spy)
    gepa_hook.patch(evaluate=confirm_eval, confirm=CONFIRM, **GATE)
    optimize("lucky", seed=7)
    assert calls
    for kw in calls:
        sel = kw["selection"]
        assert sel and {r.seed for r in sel} == {7}
        assert {r.case for r in sel} <= {str(i) for i in range(len(TRAIN))}
        assert not {r.case for r in sel} & set(kw["cases"])
    v = gepa_hook.verdicts[0]
    assert v.selection_seeds == [7] and 7 not in v.fresh_seeds
    crit = gepa_hook.AmsGateAcceptance(confirm_eval, CONFIRM, seed=7, on_verdict=lambda label, v: None, **GATE)
    optimize("lucky", seed=7, acceptance_criterion=crit)
    assert crit.verdicts[0].selection_seeds == [7]


# Claims: C19, C3 (design-gate open R3: every gated iteration of one run draws its own fresh seeds)
def test_gepa_iterations_draw_disjoint_fresh_seeds_c19(unpatched):
    gepa_hook.patch(evaluate=confirm_eval, confirm=CONFIRM, on_verdict=lambda label, v: None, **GATE)
    optimize("lucky", seed=3)
    fresh = [set(v.fresh_seeds) for v in gepa_hook.verdicts]
    assert len(fresh) >= 2 and all(a.isdisjoint(b) for i, a in enumerate(fresh) for b in fresh[i + 1:])
    assert all(3 not in f for f in fresh)
    crit = gepa_hook.AmsGateAcceptance(confirm_eval, CONFIRM, seed=3, on_verdict=lambda label, v: None, **GATE)
    optimize("lucky", seed=3, acceptance_criterion=crit)
    fresh = [set(v.fresh_seeds) for v in crit.verdicts]
    assert len(fresh) >= 2 and all(a.isdisjoint(b) for i, a in enumerate(fresh) for b in fresh[i + 1:])
    with pytest.raises(ValueError, match="seeds"):
        gepa_hook.AmsGateAcceptance(confirm_eval, CONFIRM, seeds=[1, 2])


# Claims: C21, C67
def test_gepa_patch_is_idempotent_and_unpatch_restores_c21_c67(unpatched):
    from gepa.core.engine import GEPAEngine

    original = vars(GEPAEngine)["_run_reflective_batch"]
    gepa_hook.patch(evaluate=confirm_eval, confirm=CONFIRM)
    wrapped = vars(GEPAEngine)["_run_reflective_batch"]
    gepa_hook.patch(evaluate=confirm_eval, confirm=CONFIRM, max_pairs=40)
    assert vars(GEPAEngine)["_run_reflective_batch"] is wrapped and inspect.unwrap(wrapped) is original
    gepa_hook.unpatch()
    gepa_hook.unpatch()
    assert vars(GEPAEngine)["_run_reflective_batch"] is original
    assert texts(optimize("lucky")) == ["base", "lucky"]  # stock behaviour is back


def test_gepa_patch_without_eval_refuses_loudly(unpatched):
    gepa_hook.patch()
    with pytest.raises(RuntimeError, match="patch\\(evaluate"):
        optimize("lucky")


# Claims: C20
def test_gepa_patch_changes_only_accept_step_c20():
    """C20 is I5 for gepa: tests/test_invariants.py::test_i5_integrations_change_only_accept_step[gepa]."""
    assert gepa_hook.ACCEPT_STEP == "gepa.core.engine.GEPAEngine._run_reflective_batch"


# --------------------------------------------------------------------------------------------- Harness²



def need_harness2() -> None:
    if importlib.util.find_spec("harness2") is None:
        if os.environ.get("AMS_GATE_REQUIRE_HOSTS"):
            pytest.fail("harness2 not installed and AMS_GATE_REQUIRE_HOSTS is set")
        pytest.skip("harness2 not installed")


# Claims: C22
def test_harness2_demo_gated_adopts_the_fix_c22(tmp_path, unpatched):
    need_harness2()
    from bench import h1

    rc, demo, verdicts, _ = h1.run_demo(tmp_path, signed=True)
    assert rc == 0 and demo["failed"] == 0 and demo["done"] == 2
    assert len(verdicts) == 4 and all(v.verdict == "ACCEPT" for _, v in verdicts)
    assert all(v.paired_gain > 0.5 for _, v in verdicts)
    lib = tmp_path / "demo" / "library" / "k2"
    assert sorted(p.parent.name for p in lib.glob("*/accounting/harnesses/*")) == ["harnesses"] * 4


# Claims: C22 (open R2: a refusal keeps the base harness, the task does not fail, selection.json agrees)
def test_harness2_gate_refuses_a_harness_with_no_confirmed_gain_c22(tmp_path, unpatched, monkeypatch):
    need_harness2()
    from bench import h1

    monkeypatch.setitem(h1.GATE, "max_pairs", 40)
    rc, demo, verdicts, _ = h1.run_demo(tmp_path, signed=False)
    assert verdicts and all(v.verdict == "NOISE" for _, v in verdicts)
    assert rc == 0 and demo["failed"] == 0 and demo["done"] == 2  # the base harness stays; the task delivers
    assert not list((tmp_path / "demo" / "library").glob("**/harnesses/*"))  # nothing adopted
    files = sorted(tmp_path.glob("demo/**/selection/*/selection.json"))
    assert len(files) == len(verdicts)
    for f in files:
        rec = json.loads(f.read_text())
        assert rec["ok"] is True and rec["experience"] == {} and rec["ams_gate"]["verdict"] == "NOISE"


# Claims: C22 (open R1: Harness² delivers a k=1 final through trivial_selection; its adoption is gated too)
def test_harness2_k1_adoption_is_gated_c22(tmp_path, unpatched, monkeypatch):
    need_harness2()
    from bench import h1

    # The eval scores 0 or 1 and a fix often wins every pair: zero variance, on which sequential mode never decides
    # (C16, C18). Bounded scores take the betting mode, valid for any bounded scores.
    monkeypatch.setattr(h1, "GATE", {**h1.GATE, "max_pairs": 40, "mode": "betting", "bounds": (0.0, 1.0)})
    rc, demo, verdicts, _ = h1.run_demo(tmp_path / "primary", signed=True, k=1)
    assert rc == 0 and demo["failed"] == 0
    assert len(verdicts) == 4 and all(v.verdict == "ACCEPT" for _, v in verdicts)
    assert len(list((tmp_path / "primary" / "demo" / "library" / "k1").glob("*/accounting/harnesses/*"))) == 4
    rc, demo, verdicts, _ = h1.run_demo(tmp_path / "control", signed=False, k=1)
    assert rc == 0 and demo["failed"] == 0
    assert len(verdicts) == 4 and not any(v.verdict == "ACCEPT" for _, v in verdicts)
    assert not list((tmp_path / "control" / "demo" / "library").glob("**/harnesses/*"))


# Claims: C22, C1, C3 (plain #5 and open R5: the selection task never confirms, each selection draws fresh seeds)
def test_harness2_hook_excludes_the_selection_task_and_draws_fresh_seeds(tmp_path, unpatched):
    need_harness2()
    from harness2.cli.demo import main as demo_main

    from ams_gate.integrations import harness2 as hook
    from bench import h1

    base_eval = h1.make_eval(tmp_path / "confirm")
    seen: list[tuple[str, int]] = []
    groups: list[tuple[str, set[str]]] = []

    def evaluate(harness_dir, case, seed):
        seen.append((case, seed))
        return base_eval(harness_dir, case, seed)

    def on_verdict(label, v):
        groups.append((label.split()[0], {c for c, _ in seen}))
        seen.clear()

    hook.patch(evaluate=evaluate, cases=["ledger-1", "ledger-2", *h1.CASES], on_verdict=on_verdict, **h1.GATE)
    assert demo_main(["--output", str(tmp_path / "demo")]) == 0
    assert len(groups) == 4
    for task_id, cases in groups:
        assert task_id in ("ledger-1", "ledger-2") and task_id not in cases
    fresh = [set(v.fresh_seeds) for _, v in hook.verdicts]
    assert all(a.isdisjoint(b) for i, a in enumerate(fresh) for b in fresh[i + 1:])
    with pytest.raises(ValueError, match="seeds"):
        hook.patch(evaluate=evaluate, cases=h1.CASES, seeds=[1, 2])


# Claims: C3 (design-gate open R4, plain #8: concurrent adoptions, as under run_sweep(domain_parallel > 1), and an
# adoption whose evaluation raised, never hand their seeds to another adoption)
def test_harness2_concurrent_adoptions_reserve_disjoint_seeds(tmp_path, unpatched):
    import threading
    import time
    from types import SimpleNamespace

    from ams_gate.integrations import harness2 as hook

    calls = {"n": 0}

    def evaluate(harness_dir, case, seed):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("first adoption's harness crashed")
        time.sleep(0.0005)
        return 1.0 if harness_dir.name == "c1" else 0.0

    hook.verdicts.clear()
    hook._next_seed = 0
    hook._config.update(evaluate=evaluate, cases=[f"q{i}" for i in range(10)], on_verdict=lambda label, v: None,
                        gate_kwargs={"max_pairs": 40, "min_pairs": 20})
    wrapped = hook._gated(lambda *a, **k: {"cue": "x"})
    adapter = SimpleNamespace(base_harness=lambda: tmp_path / "base")

    def adopt(i: int):
        sel = SimpleNamespace(ok=True, chosen_is_base=False, chosen_label="c1", mode="agg", k=i, experience={})
        # Real refusals persist a selection, including in a worker thread.
        sel.to_dict = lambda: {"ams_gate": sel.ams_gate, "experience": sel.experience}
        (tmp_path / "selection" / f"agg{i}").mkdir(parents=True)
        cands = {"c1": SimpleNamespace(run_dir=tmp_path)}
        try:
            wrapped(f"t{i}", sel, cands, adapter=adapter, prop=None, work_dir=tmp_path)
        except OSError:
            pass

    adopt(0)  # raises inside the gate; its seeds stay spent
    threads = [threading.Thread(target=adopt, args=(i,)) for i in range(1, 5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    fresh = [set(v.fresh_seeds) for _, v in hook.verdicts]
    assert len(fresh) == 4 and all(a.isdisjoint(b) for i, a in enumerate(fresh) for b in fresh[i + 1:])
    assert all(0 not in f for f in fresh)


# Claims: C23, C24, C67
def test_harness2_patch_is_idempotent_and_unpatch_restores_c23_c24_c67(unpatched):
    need_harness2()
    from harness2.core import selection

    from ams_gate.integrations import harness2 as hook

    original = selection.reflect_adoption
    hook.patch()
    wrapped = selection.reflect_adoption
    hook.patch(cases=["a"])
    assert selection.reflect_adoption is wrapped and inspect.unwrap(wrapped) is original
    hook.unpatch()
    hook.unpatch()
    assert selection.reflect_adoption is original
    assert hook.ACCEPT_STEP == "harness2.core.selection.reflect_adoption"


# --------------------------------------------------------------------------------------------- hill-climb


# Claims: C68, C57
def test_hillclimb_confirm_win_routes_selection_to_gate_c68_c57():
    cases = [f"c{i}" for i in range(30)]
    selection = [EvalRecord("parent", "c0", 7, "selection", 0.1), EvalRecord("child", "c0", 7, "selection", 0.9)]

    def evaluate(cand, case, seed):
        return 0.5 + noise(cand, case, seed)

    v = hillclimb.confirm_win(evaluate, cases, selection, max_pairs=60)
    assert v.selection_gain == pytest.approx(0.8) and v.selection_seeds == [7]
    assert 7 not in v.fresh_seeds and v.verdict != "ACCEPT"
    assert abs(v.paired_gain) < 0.1  # the fresh gain a loop stores, never the 0.8 it selected on
    with pytest.raises(ValueError):
        hillclimb.confirm_win(evaluate, cases, selection, seeds=[7, 8])


# Claims: C68
def test_hillclimb_confirm_win_takes_candidate_objects_c68():
    """Live install run 1 (results/logs/install/): a loop that re-proposed its incumbent made the gate raise
    'parent and child must differ'. Candidates are objects now; the gate sees only labels."""
    cases = [f"c{i}" for i in range(30)]
    seen: set[str] = set()

    def evaluate(prompt: str, case: str, seed: int) -> float:
        seen.add(prompt)
        return {"short": 0.5, "long": 0.8}[prompt] + noise(prompt, case, seed)

    same = hillclimb.confirm_win(evaluate, cases, parent="short", child="short", max_pairs=40)
    assert same.verdict != "ACCEPT" and same.paired_gain == 0.0 and seen == {"short"}
    sel = [EvalRecord("short", "c0", 3, "selection", 0.4), EvalRecord("long", "c0", 3, "selection", 0.9)]
    win = hillclimb.confirm_win(evaluate, cases, sel, parent="short", child="long", max_pairs=40)
    assert win.verdict == "ACCEPT" and win.selection_gain == pytest.approx(0.5) and 3 not in win.fresh_seeds
    with pytest.raises(ValueError, match="both parent and child"):
        hillclimb.confirm_win(evaluate, cases, parent="short")


# Claims: C68, C1, C3 (open R3: the printed one-line patch hands the loop's selection to the gate)
def test_hillclimb_confirm_win_takes_the_loop_selection_c68():
    cases = [f"c{i}" for i in range(30)]
    seen: list[tuple[str, int]] = []

    def evaluate(prompt: str, case: str, seed: int) -> float:
        seen.append((case, seed))
        return {"short": 0.5, "long": 0.8}[prompt] + noise(prompt, case, seed)

    v = hillclimb.confirm_win(evaluate, cases, parent="short", child="long", selected_on=(["c0", "c1"], 4),
                              selection_score=(0.4, 0.9), max_pairs=40)
    assert v.verdict == "ACCEPT" and v.selection_gain == pytest.approx(0.5)
    assert v.selection_seeds == [4] and 4 not in v.fresh_seeds
    assert not {("c0", 4), ("c1", 4)} & set(seen)
    with pytest.raises(ValueError, match="selected_on"):
        hillclimb.confirm_win(evaluate, cases, parent="short", child="long", selection_score=(0.4, 0.9))
    with pytest.raises(ValueError, match="selected_on"):
        hillclimb.confirm_win(evaluate, cases, parent="short", child="long", selected_on=(["c0"], 4))


# Claims: C57, C68 (design-gate open R1, plain #6: the one-line patch stores the fresh gain, never the selection score)
def test_hillclimb_confirmed_score_stores_the_fresh_gain_c57():
    cases = [f"c{i}" for i in range(30)]

    def evaluate(prompt: str, case: str, seed: int) -> float:
        return {"short": 0.5, "long": 0.8, "lucky": 0.5}[prompt] + noise(prompt, case, seed)

    stored = hillclimb.confirmed_score(evaluate, cases, 0.5, 0.95, parent="short", child="long",
                                       selected_on=(["c0", "c1"], 4), max_pairs=40)
    assert stored is not None and stored == pytest.approx(0.8, abs=0.05)  # 0.5 + fresh gain, not the 0.95 selected
    assert hillclimb.confirmed_score(evaluate, cases, 0.5, 0.99, parent="short", child="lucky",
                                     selected_on=(["c0"], 4), max_pairs=40) is None
    best, best_score = "short", 0.5
    for child, score in (("lucky", 0.99), ("long", 0.95)):  # the patched loop line, as doctor prints it
        if score > best_score and (score := hillclimb.confirmed_score(
                evaluate, cases, best_score, score, parent=best, child=child, selected_on=(["c0"], 4),
                max_pairs=40)) is not None:
            best, best_score = child, score
    assert best == "long" and best_score == pytest.approx(0.8, abs=0.05)


# Claims: C77, C78 (the H1 arm only; the other six arms are other packets')
def test_h1_result_has_the_s7_schema_c77_c78():
    import json
    from pathlib import Path

    from bench.common import expected_statement_sha

    d = json.loads((Path(__file__).resolve().parents[1] / "results" / "H1.json").read_text())
    required = {"arm", "statement_sha256", "git_commit", "command", "config", "seeds", "n", "metrics", "pass_bar",
                "passed", "logs"}
    assert required <= d.keys() and d["arm"] == "H1"
    assert d["statement_sha256"] == expected_statement_sha(d)
    assert isinstance(d["passed"], bool) and d["metrics"]
    for m in d["metrics"].values():
        assert {"value", "ci_low", "ci_high", "n"} <= m.keys()
        assert (m["ci_low"] is None) == (m["ci_high"] is None)


# Claims: C3, C4, C68, C57 (I2: a step-indexed loop's confirm seeds stay fresh across calls and later steps)
def test_hillclimb_confirm_seeds_advance_across_calls_and_avoid_later_selection_seeds():
    cases = [f"c{i}" for i in range(10)]
    confirm_pairs: list[set[tuple[str, int]]] = []

    def evaluate(prompt: str, case: str, seed: int) -> float:
        confirm_pairs[-1].add((case, seed))
        return {"a": 0.5, "b": 0.8}[prompt] + noise(prompt, case, seed)

    steps = 6
    for step in range(steps):  # the doctor-printed line: selected_on=(batch, step)
        confirm_pairs.append(set())
        v = hillclimb.confirm_win(evaluate, cases, parent="a", child="b", selected_on=(cases[:3], step),
                                  selection_score=(0.5, 0.9), max_pairs=40, mode="sequential")
        assert v.selection_seeds == [step]
    for i, pi in enumerate(confirm_pairs):
        assert not {s for _, s in pi} & set(range(steps)), f"step {i} confirmed on a loop selection seed"
        for pj in confirm_pairs[i + 1:]:
            assert not pi & pj, "two confirmations shared a (case, seed) pair"
    with pytest.raises(ValueError, match="case"):
        hillclimb.confirm_win(evaluate, cases, parent="a", child="b", selected_on=([], 3), selection_score=(0.5, 0.9))


# Claims: C57, C68 (a loop that starts from best_score = -inf: no crash, and the stored best is a fresh score)
def test_hillclimb_confirmed_score_from_minus_inf_stores_a_fresh_score():
    cases = [f"c{i}" for i in range(30)]

    def evaluate(prompt: str, case: str, seed: int) -> float:
        return {"a": 0.5, "b": 0.8}[prompt] + noise(prompt, case, seed)

    stored = hillclimb.confirmed_score(evaluate, cases, -math.inf, 0.95, parent="a", child="b",
                                       selected_on=(["c0"], 0), max_pairs=40, on_verdict=lambda v: None)
    assert stored is not None and math.isfinite(stored) and stored == pytest.approx(0.8, abs=0.05)
