"""Regression tests for design-gate check 3: each test names the claim it guards and fails on the code before the fix."""

from __future__ import annotations

import json
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from ams_gate import gate
from ams_gate.auto import cache as cache_mod
from ams_gate.auto.engine import Core, EvalError, Gate, GateMeta, check_score
from ams_gate.auto.many import LEDGER, report
from ams_gate.contracts import ContractError, EvalRecord
from ams_gate.stats import gtheory

pytestmark = pytest.mark.filterwarnings("ignore::ams_gate.auto.tpath.AsymptoticContractWarning")
CASES = [f"q{i:03d}" for i in range(300)]


def binary_eval(p_parent: float, p_child: float, salt: int = 0, counter: dict | None = None, as_bool: bool = False):
    def ev(cand: str, case: str, seed: int):
        if counter is not None:
            counter[cand] = counter.get(cand, 0) + 1
        h = cache_mod.H(salt, cand, case, seed) / 2**63
        x = h < (p_child if cand.startswith("child") else p_parent)
        return bool(x) if as_bool else float(x)

    return ev


def normal_eval(gain: float, counter: dict | None = None, seen: list | None = None):
    def ev(cand: str, case: str, seed: int) -> float:
        if counter is not None:
            counter[cand] = counter.get(cand, 0) + 1
        if seen is not None:
            seen.append(seed)
        rng = np.random.default_rng(cache_mod.H(cand, case, seed))
        return float(rng.normal() + (gain if cand.startswith("child") else 0.0))

    return ev


# Claims: C155, C154
def test_c155_sniff_scores_the_parent_live_even_with_a_warm_cache(tmp_path: Path) -> None:
    root = str(tmp_path)
    v1 = gate(binary_eval(0.5, 0.5, as_bool=True), child="c1", cases=CASES[:100], cache=True, parent_id="P",
              cache_root=root, eval_id="e")
    assert v1.route == "EXACT" and v1.cached_parent_calls == 0 and v1.verdict != "ACCEPT"
    cnt: dict = {}

    def ev(cand: str, case: str, seed: int):
        cnt[cand] = cnt.get(cand, 0) + 1
        return True if cand == "parent" else {"score": 0.5, "type": "bounded", "bounds": [0, 1]}

    v2 = gate(ev, child="c2", cases=CASES[:100], cache=True, parent_id="P", cache_root=root, eval_id="e")
    assert cnt.get("parent") == 1 and v2.verdict == "ERROR" and v2.stop_reason == "contract_error"


# Claims: C157, C122
def test_c157_undeclared_t_route_with_cache_uses_caller_seeds_and_wastes_nothing(tmp_path: Path) -> None:
    seen: list = []
    v = gate(normal_eval(0.0, seen=seen), cases=CASES[:60], seeds=[10], cache=True, cache_root=str(tmp_path))
    assert v.route == "T" and v.fresh_seeds == [10] and set(seen) == {10} and v.calls == 2 * v.n
    v = gate(normal_eval(0.0), cases=CASES[:60], cache=True, cache_root=str(tmp_path / "b"))
    assert v.fresh_seeds == [0] and v.calls == 2 * v.n


# Claims: C157, C155, C121
def test_c157_cached_exact_route_opens_with_the_sniff_row_then_stream_labels(tmp_path: Path) -> None:
    root = str(tmp_path)
    gate(binary_eval(0.5, 0.5, as_bool=True), child="c1", cases=CASES[:100], seeds=[7], cache=True, parent_id="P",
         cache_root=root, eval_id="e")
    cnt: dict = {}
    v = gate(binary_eval(0.5, 0.5, salt=1, counter=cnt, as_bool=True), child="c2", cases=CASES[:100], seeds=[7],
             cache=True, parent_id="P", cache_root=root, eval_id="e")
    assert v.route == "EXACT" and v.cached_parent_calls > 0
    assert 7 in v.fresh_seeds and v.calls == 2 * v.n - v.cached_parent_calls
    assert cnt["parent"] == v.n - v.cached_parent_calls  # the sniff row's parent is scored live, never read cached


# Claims: C154, C103
@pytest.mark.parametrize("decl", [{"score": 0.5, "type": "weird"}, {"score": 0.5, "type": "bounded"},
                                  {"score": 0.5, "type": "bounded", "bounds": [1, 0]}])
def test_c154_malformed_declaration_ends_error(decl: dict) -> None:
    v = gate(lambda c, k, s: decl, cases=CASES[:60])
    assert v.verdict == "ERROR" and v.stop_reason == "contract_error"


# Claims: C154, C103
def test_c154_sniff_errors_end_error_on_a_small_pool() -> None:
    def conflict(cand: str, case: str, seed: int):
        return True if cand == "parent" else {"score": 0.5, "type": "bounded", "bounds": [0, 1]}

    v = gate(conflict, cases=CASES[:5])
    assert v.verdict == "ERROR" and v.stop_reason == "contract_error"

    def broken(cand: str, case: str, seed: int):
        raise EvalError("executor down")

    v = gate(broken, cases=CASES[:5])
    assert v.verdict == "ERROR" and v.stop_reason == "eval_error"


# Claims: C103
def test_c103_bool_score_outside_a_binary_gate_is_a_contract_error() -> None:
    with pytest.raises(ContractError):
        check_score(True, "unbounded", None)
    with pytest.raises(ContractError):
        check_score(False, "bounded", (0.0, 1.0))
    assert check_score(True, "binary", None) == 1.0


# Claims: C161, C135
def test_c135_strata_are_checked_before_any_call_and_never_crash_a_verdict() -> None:
    cnt: dict = {}
    with pytest.raises(ValueError):
        gate(binary_eval(0.5, 0.5, counter=cnt), cases=CASES[:10], outcome="binary", strata={"q000": "a"})
    assert cnt == {}
    with pytest.raises(ValueError):
        gate(binary_eval(0.5, 0.5, counter=cnt), cases=CASES[:10], outcome="binary",
             strata={c: "a" for c in CASES[:10]}, strata_weights={"a": 0.0})
    assert cnt == {}
    g = Gate(Core("EXACT", 10, 1), schedule=None, meta=GateMeta(outcome="binary"), strata={"q000": "a"})
    st = g.step([EvalRecord("parent", "q001", 0, "confirm", 1.0), EvalRecord("child", "q001", 0, "confirm", 1.0)])
    assert st.status == "ERROR" and st.verdict.stop_reason == "contract_error"


# Claims: C130, C132
def test_c130_report_bound_sums_each_gates_alpha(tmp_path: Path) -> None:
    p = tmp_path / LEDGER
    p.parent.mkdir(parents=True)
    lines = [{"in_contract": True, "verdict": {"alpha": a, "verdict": "REJECT"}} for a in (0.025, 0.025, 0.05)]
    p.write_text("".join(json.dumps(x) + "\n" for x in lines))
    assert report(str(tmp_path))["false_keep_bound"] == pytest.approx(0.1)
    lines.append({"in_contract": False, "proposals": 4, "verdict": {"alpha": 0.05, "verdict": "REJECT"}})
    p.write_text("".join(json.dumps(x) + "\n" for x in lines))
    assert report(str(tmp_path))["false_keep_bound"] == pytest.approx(0.1 + 0.2)


# Claims: C160, C120, C121
def test_c120_cached_score_outside_0_1_fails_i7(tmp_path: Path) -> None:
    s = cache_mod.ParentStream("P", CASES[:20], "sha", tmp_path)
    case, seed = s.row(1)
    s.dir.mkdir(parents=True, exist_ok=True)
    with open(s.path, "a", encoding="utf-8") as f:
        f.write(json.dumps({"stream": s.stream_id, "j": 1, "case": case, "seed": seed, "score": 0.5, "sha": "sha",
                            "drawn_by": "stream"}) + "\n")
    assert cache_mod.ParentStream("P", CASES[:20], "sha", tmp_path).cached(1) is None


# Claims: C145, C146
def test_c146_allocate_rounds_up_within_float_residue() -> None:
    target = math.sqrt(1.0 / (2 + 5e-10))
    a = gtheory.allocate({"a": {"pc": 0.5, "ps:c,e": 0.0}}, target, seed_grid=(1,))
    assert a.se <= target * (1 + 1e-12) and a.n_cases["a"] == 3


# Claims: C3, C100
def test_c3_offline_case_list_may_reuse_a_selection_seed_label_on_new_cases() -> None:
    from ams_gate.auto.engine import _offline_labels

    train, conf = CASES[:20], CASES[100:160]
    sel = [EvalRecord(k, c, 0, "selection", 1.0 if k == "child" else 0.0) for c in train for k in ("parent", "child")]
    rec = [EvalRecord(k, c, 0, "confirm", 1.0 if k == "child" else 0.0) for c in conf
           for k in ("parent", "child")]
    a = gate(records=sel + rec, outcome="binary", horizon=15)
    b = gate(records=sel + rec, cases=conf, outcome="binary", horizon=15)
    assert a.verdict == "ACCEPT" and (b.verdict, b.n) == (a.verdict, a.n)
    assert _offline_labels([3], [0], 2) == [3, 4] and _offline_labels([], [0], 1) == [1]


# Claims: C144 (bench/STATEMENT.md N0-v2 K5)
def test_k5_law_fixes_the_difference_per_case() -> None:
    from bench import n0v2

    rng = np.random.default_rng(5)
    d = np.stack([n0v2.law("K5", rng, 0.1) for _ in range(400)])
    assert (d == d[:, :, :1]).all()  # every seed of a case repeats its difference
    assert d[:, :, 0].mean() == pytest.approx(0.1, abs=0.02)


# Claims: C156, C142
def test_c156_live_logger_reads_the_hooks_own_cache_and_replays(tmp_path: Path) -> None:
    from bench.r1r2.executor import CallLog
    from bench.r2v2 import live, replay

    confirm = [f"ex{i}" for i in range(60)]

    def evaluate(cand: dict, example: str, seed: int) -> bool:
        s = cache_mod.H(cand["t"], example, seed) / 2**63 < (0.6 if cand["t"].startswith("c") else 0.5)
        role = "child" if getattr(live._ctx, "child", None) is cand else "parent"
        live._ctx.rows.append((role, f"confirm:{confirm.index(example)}", int(seed), float(s)))
        return bool(s)

    crit = live.LoggedAcceptance(evaluate, confirm, seed=1, root=tmp_path / "ams", vlog=CallLog(tmp_path / "v.jsonl"),
                                 inner=SimpleNamespace(should_accept=lambda p, s: True), eval_id="ev")
    parent = {"t": "p"}
    state = SimpleNamespace(program_candidates=[parent], i=0)
    for k in range(2):
        prop = SimpleNamespace(candidate={"t": f"c{k}"}, parent_program_ids=[0], subsample_scores_before=[0.0],
                               subsample_scores_after=[1.0], subsample_indices=[0])
        live._ctx.child = prop.candidate
        crit.should_accept(prop, state)
    logs = [json.loads(x) for x in (tmp_path / "v.jsonl").read_text().splitlines()]
    assert crit.verdicts[1].cached_parent_calls > 0
    assert all(r[2] is not None for r in logs[1]["rows"])  # every row carries the parent score the gate used
    d = tmp_path / "logs" / "m" / "t" / "v0.2-run1"
    d.mkdir(parents=True)
    (d / "verdicts.jsonl").write_text("".join(json.dumps(x) + "\n" for x in logs))
    r = replay.replay_units(tmp_path / "logs")
    assert r["n"] == 2 and r["changed"] == 0 and r["undetermined"] == 0, r


# Claims: C25, C150
def test_render_one_sided_interval_keeps_its_bound() -> None:
    from report.render import interval

    assert interval({"value": 0.012, "ci_low": -0.015, "ci_high": None, "n": 18}) == "[-0.015, +inf)"
    assert interval({"value": 0.0, "ci_low": None, "ci_high": None}) == "none"


# Claims: C111
def test_child_eval_error_after_a_live_parent_call_counts_that_call() -> None:
    n = {"rows": 0}

    def ev(cand: str, case: str, seed: int) -> float:
        if cand == "child":
            n["rows"] += 1
            if n["rows"] == 3:
                raise EvalError("child crashed")
        return 1.0

    v = gate(ev, cases=CASES[:60], outcome="binary")
    assert v.verdict == "ERROR" and v.calls == 5  # rows 1-2 (4 calls) plus row 3's parent call


# Claims: C127 (design-gate check 3 minors: open R15, plain 11, plain 21)
def test_history_skips_error_gates_and_exact_plans_validate(tmp_path: Path) -> None:
    from ams_gate.auto import planner

    p = tmp_path / LEDGER
    p.parent.mkdir(parents=True)
    line = {"parent": "A", "stats": {"rows": 10, "sum": 2.0, "sumsq": 4.0, "b": 3, "c": 1},
            "verdict": {"verdict": "ERROR", "alpha": 0.05}}
    p.write_text(json.dumps(line) + "\n")
    assert planner.history_stats(str(tmp_path), "B") is None
    with pytest.raises(ValueError):
        planner.make_plan("EXACT", max_pairs=100, d_hat=0.3, alpha=0.9)
    with pytest.raises(ValueError):
        planner.make_plan("EXACT", max_pairs=100, d_hat=0.3, min_effect=1.5)


# Claims: C102, C103 (check 3 minors: plain 13, 14, 18)
def test_config_pilot_type_source_and_golden_gstudy(tmp_path: Path) -> None:
    from ams_gate.auto import golden

    (tmp_path / "config.json").write_text(json.dumps({"outcome": "binary", "type_source": "pilot"}))
    v = gate(binary_eval(0.5, 0.5), cases=CASES[:60], state_dir=str(tmp_path))
    assert v.outcome == "binary" and v.type_source == "pilot"
    docs = golden.load()
    assert golden.check(docs) == []
    g = golden.gstudy_doc()
    assert g is not None
    g["components"] = {k: v + 1e-6 for k, v in g["components"].items()}
    import unittest.mock as um

    with um.patch.object(golden, "gstudy_doc", return_value=g):
        assert any(b.startswith("gstudy_pxsc") for b in golden.check(docs))
