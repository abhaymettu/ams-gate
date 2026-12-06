"""Regression tests for design-gate check 2: each test names the claim it guards and fails on the code before the fix."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest

from ams_gate import gate
from ams_gate.auto import cache as cache_mod
from ams_gate.auto import planner
from ams_gate.auto.engine import Core
from ams_gate.auto.many import gate_many, read_ledger, report
from ams_gate.contracts import EvalRecord

pytestmark = pytest.mark.filterwarnings("ignore::ams_gate.auto.tpath.AsymptoticContractWarning")
CASES = [f"q{i:03d}" for i in range(300)]


def binary_eval(p_parent: float, p_child: float, salt: int = 0, counter: dict | None = None):
    def ev(cand: str, case: str, seed: int) -> float:
        if counter is not None:
            counter[cand] = counter.get(cand, 0) + 1
        h = cache_mod.H(salt, cand, case, seed) / 2**63
        return float(h < (p_child if cand.startswith("child") else p_parent))

    return ev


def normal_eval(gain: float, sd: float = 1.0, salt: int = 0, counter: dict | None = None):
    def ev(cand: str, case: str, seed: int) -> float:
        if counter is not None:
            counter[cand] = counter.get(cand, 0) + 1
        rng = np.random.default_rng(cache_mod.H(salt, cand, case, seed))
        return float(rng.normal() * sd + (gain if cand.startswith("child") else 0.0))

    return ev


# Claims: C122, C121, C155
def test_c122_bet_fixed_after_exact_never_reads_the_cache(tmp_path: Path) -> None:
    root = str(tmp_path)
    ev = binary_eval(0.5, 0.5)
    v1 = gate(ev, child="c1", cases=CASES[:100], outcome="binary", cache=True, parent_id="P", cache_root=root,
              eval_id="e")
    assert v1.route == "EXACT" and v1.cached_parent_calls == 0
    cnt: dict = {}
    v2 = gate(binary_eval(0.5, 0.5, counter=cnt), child="c2", cases=CASES[:100], outcome="binary", min_gain=0.05,
              cache=True, parent_id="P", cache_root=root, eval_id="e")
    assert v2.route == "BET-FIXED" and v2.cached_parent_calls == 0
    assert cnt["parent"] == v2.n and v2.calls == 2 * v2.n  # every parent row scored fresh, none read from the cache


# Claims: C122, C157
def test_c122_t_route_with_cache_and_seeds_uses_caller_seeds(tmp_path: Path) -> None:
    v = gate(normal_eval(0.0), cases=CASES[:60], seeds=[42], outcome="unbounded", cache=True, cache_root=str(tmp_path))
    assert v.route == "T" and v.fresh_seeds == [42] and v.calls == 2 * v.n


# Claims: C100, C102, C154
def test_c100_sniff_counts_against_budget() -> None:
    cnt: dict = {}
    v = gate(binary_eval(0.5, 0.5, counter=cnt), cases=CASES, outcome="binary", budget=1)
    assert sum(cnt.values()) <= 1 and v.calls <= 1 and v.verdict == "NOISE" and v.stop_reason == "host_budget"


# Claims: C119, C112, C154
def test_c119_declared_t_with_few_cases_fails_before_any_call() -> None:
    cnt: dict = {}
    with pytest.raises(ValueError):
        gate(normal_eval(0.0, counter=cnt), cases=CASES[:5], outcome="unbounded")
    assert cnt == {}


# Claims: C102, C103, C154
def test_c102_conflicting_declared_types_end_error_not_raise() -> None:
    def ev(cand: str, case: str, seed: int):
        return True if cand == "parent" else {"score": 0.5, "type": "bounded", "bounds": [0, 1]}

    v = gate(ev, cases=CASES)
    assert v.verdict == "ERROR" and v.stop_reason == "contract_error"


# Claims: C102, C127, C131, C159
def test_c127_gate_many_reads_state_dir_config_and_logs_stats(tmp_path: Path) -> None:
    sd = str(tmp_path)
    (tmp_path / "config.json").write_text(json.dumps({"outcome": "binary"}))
    _, out = gate_many(binary_eval(0.5, 0.5), parent="P", children=["child1", "child2"], cases=CASES[:100],
                       state_dir=sd, cache=False)
    assert all(v.route == "EXACT" and v.type_source == "config" for v in out.values())
    led = read_ledger(sd)
    assert len(led) == 2 and all(e["stats"] and e["stats"]["rows"] > 0 for e in led)
    assert all(e["cache"] is False for e in led)
    assert planner.history_stats(sd, "Q") is not None  # gate_many gates feed later parents' history plans


# Claims: C131, C159
@pytest.mark.parametrize("outcome,min_gain", [("unbounded", 0.0), ("binary", 0.05)])
def test_c131_gate_many_one_parent_call_per_row_on_every_route(tmp_path: Path, outcome: str, min_gain: float) -> None:
    cnt: dict = {}
    ev = normal_eval(0.0, counter=cnt) if outcome == "unbounded" else binary_eval(0.5, 0.5, counter=cnt)
    _, out = gate_many(ev, parent="P", children=["child1", "child2", "child3"], cases=CASES[:200], state_dir=None,
                       outcome=outcome, min_gain=min_gain, max_pairs=20, cache=False)
    assert cnt["P"] == max(v.n for v in out.values())  # the parent is scored once per row, shared by every child


# Claims: C132, C158
def test_c132_direct_cached_gate_is_out_of_contract(tmp_path: Path) -> None:
    sd = str(tmp_path)
    gate(binary_eval(0.5, 0.5), cases=CASES[:100], outcome="binary", cache=True, state_dir=sd, parent_id="P",
         eval_id="ev")
    gate(binary_eval(0.5, 0.5), child="c2", cases=CASES[:100], outcome="binary", cache=False, state_dir=sd)
    led = read_ledger(sd)
    assert [e["in_contract"] for e in led] == [False, True]
    assert "proposals scheduled" in report(sd)["false_keep_basis"]


# Claims: C132, C158
def test_c132_hooked_cached_gate_is_in_contract(tmp_path: Path) -> None:
    sd = str(tmp_path)
    gate(binary_eval(0.5, 0.5), cases=CASES[:100], outcome="binary", cache=True, state_dir=sd, parent_id="P",
         hooked=True, eval_id="ev")
    assert read_ledger(sd)[0]["in_contract"] is True and read_ledger(sd)[0]["cache"] is True


# Claims: C132
def test_c132_placebo_match_reads_fail() -> None:
    import inspect

    from ams_gate.auto import output

    src = inspect.getsource(output.run_flip)
    assert '"match"' not in src and '"fail" if any(placebo_known)' in src


# Claims: C135
def test_c135_verdict_lists_stratum_gains_decision_unchanged() -> None:
    strata = {c: ("A" if i % 2 else "B") for i, c in enumerate(CASES)}
    ev = normal_eval(0.3)
    plain = gate(ev, cases=CASES[:120], outcome="unbounded", max_pairs=100)
    v = gate(ev, cases=CASES[:120], outcome="unbounded", max_pairs=100, strata=strata)
    assert v.verdict == plain.verdict and v.paired_gain == plain.paired_gain and plain.stratum_gains is None
    sg = v.stratum_gains
    assert set(sg["strata"]) == {"A", "B"}
    for h in ("A", "B"):
        assert {"gain", "se", "shrunk", "reliability"} <= set(sg["strata"][h])
    json.dumps(v.to_dict(), allow_nan=False)


# Claims: C118, C117
def test_c118_t_stats_no_cancellation_at_large_mean() -> None:
    rng = np.random.default_rng(1)
    d = 1e8 + rng.normal(size=50)
    core = Core("T", 50)
    st = core.init(1)
    for x in d:
        core.observe(st, np.array([x]))
    mean, se = core.t_stats(st)
    assert se[0] == pytest.approx(d.std(ddof=1) / math.sqrt(50), rel=1e-6)
    assert mean[0] == pytest.approx(d.mean(), rel=1e-12)


# Claims: C124, C153
def test_c124_t_plan_is_standard_json(tmp_path: Path) -> None:
    pl = planner.make_plan("T", sd=1.0, max_pairs=200)
    json.dumps(pl.to_dict(), allow_nan=False)
    assert planner.AutoPlan.from_dict(pl.to_dict()).r == math.inf
    with pytest.raises(ValueError):
        planner.make_plan("T", sd=1.0, min_effect=0.0, min_gain=0.0)


# Claims: C127
def test_c127_frozen_plan_file_is_standard_json(tmp_path: Path) -> None:
    sd = str(tmp_path)
    for i in range(3):
        gate(normal_eval(0.0, salt=i), cases=CASES[:60], outcome="unbounded", state_dir=sd, parent_id=f"old{i}")
    pl = planner.frozen_plan(sd, "P", "T", max_pairs=60, pool=60, r=math.inf)
    assert pl is not None
    json.loads((tmp_path / "plans" / "P.json").read_text(), parse_constant=lambda c: pytest.fail(c))


# Claims: C140, C121
def test_c140_hillclimb_confirmed_score_dict_scores_and_eval_identity(tmp_path: Path) -> None:
    from ams_gate.integrations import hillclimb

    def ev_a(cand, case, seed):
        return {"score": float(cache_mod.H("a", cand, case, seed) / 2**63 < (0.9 if cand == "kid" else 0.2)),
                "type": "binary"}

    seen: list = []
    hillclimb.confirmed_score(ev_a, CASES[:100], 0.5, 0.6, parent="inc", child="kid", selected_on=(["s0"], 0),
                              on_verdict=seen.append, cache_root=str(tmp_path))
    assert seen and seen[0].route == "EXACT"
    shas = {p.name for p in (tmp_path / "cache").iterdir()}
    assert shas == {cache_mod.eval_config_sha(cache_mod.callable_id(ev_a), CASES[:100])}


def _plain_eval(c: str, k: str, s: int) -> float:
    return float(cache_mod.H(c, k, s) % 7)


# Claims: C121, C140, C156
def test_c121_gepa_confirm_content_enters_the_eval_identity() -> None:
    from ams_gate.integrations import auto_extras

    a = auto_extras({}, parent_id="p", eval_fn=_plain_eval, stream_seed=1, eval_tag="confirm:aaa")
    b = auto_extras({}, parent_id="p", eval_fn=_plain_eval, stream_seed=1, eval_tag="confirm:bbb")
    assert a["eval_id"] != b["eval_id"] and a["hooked"] is True
    src = Path(__file__).resolve().parents[1] / "ams_gate" / "integrations" / "gepa.py"
    assert "eval_tag=self._confirm_tag" in src.read_text()


# Claims: C121
def test_c121_non_finite_cache_entry_is_rejected(tmp_path: Path) -> None:
    s = cache_mod.ParentStream("P", CASES[:10], "sha", tmp_path)
    case, seed = s.row(1)
    s.dir.mkdir(parents=True, exist_ok=True)
    s.path.write_text(json.dumps({"stream": s.stream_id, "j": 1, "case": case, "seed": seed, "score": float("nan"),
                                  "sha": "sha", "drawn_by": "stream"}) + "\n")
    assert cache_mod.ParentStream("P", CASES[:10], "sha", tmp_path).cached(1) is None


# Claims: C138, C152
def test_c138_offline_case_list_takes_the_records_seed_labels() -> None:
    ev = binary_eval(0.5, 0.5)
    cases = CASES[:80]
    recs = [EvalRecord(c, k, 7, "confirm", ev(c, k, 7)) for k in cases for c in ("parent", "child")]
    v = gate(records=recs, cases=cases, outcome="binary")
    assert v.verdict != "KEEP_SAMPLING" and v.n > 0 and v.fresh_seeds == [7]


# Claims: C104, C138
@pytest.mark.parametrize("bad", ["cases", "pilot"])
def test_c104_init_bad_input_writes_nothing(tmp_path: Path, bad: str) -> None:
    import subprocess
    import sys

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "CLAUDE.md").write_text("# project\n")
    (tmp_path / "dup.txt").write_text("a\na\n")
    before = sorted(str(p.relative_to(repo)) for p in repo.rglob("*"))
    arg = ["--cases", str(tmp_path / "dup.txt")] if bad == "cases" else ["--pilot", str(tmp_path / "missing.jsonl")]
    out = subprocess.run([sys.executable, "-m", "ams_gate.cli", "init", str(repo), *arg], check=False,
                         capture_output=True,
                         text=True)
    assert out.returncode == 1 and "Traceback" not in out.stderr
    assert sorted(str(p.relative_to(repo)) for p in repo.rglob("*")) == before


# Claims: C142
def test_c142_s1v2_nocache_draws_the_parent_fresh_every_gate() -> None:
    import bench.s1v2 as s1

    seen: list = []
    orig = s1.BinaryWorld.score

    def spy(self, cand, case, seed):
        seen.append((len(self.u), cand))
        return orig(self, cand, case, seed)

    s1.BinaryWorld.score = spy  # type: ignore[method-assign]
    try:
        s1.run_one(("binary", "v0.2-nocache", 0, 20))
    finally:
        s1.BinaryWorld.score = orig  # type: ignore[method-assign]
    assert seen and min(n for n, _ in seen) == 0 and sum(n == 0 for n, _ in seen) > 1  # u cleared per gate


# Claims: C120
def test_c120_cache_share_counts_saved_calls_over_all_calls() -> None:
    from bench import n0v2

    metrics: dict = {}
    checks: dict = {}
    gates = [[{"j": 1, "v": "REJECT", "n": 10, "calls": 20, "cached": 0, "gain": 0.0},
              {"j": 2, "v": "REJECT", "n": 10, "calls": 10, "cached": 10, "gain": 0.0}]]
    n0v2.cache_metrics("L1", gates, None, metrics, checks)
    assert metrics["L1.cached_parent_share"]["value"] == pytest.approx(10 / 40)
    assert "L1.pr_accept_jge2_le_bar" in checks and not any(k.startswith("L1.pr_accept_j2_le") for k in checks)
