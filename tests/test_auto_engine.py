"""Auto routing, Gate/State, T route, parent cache, planner, estimates, gate_many, CLI, hooks (DESIGN-V02 3 to 9, 11)."""

from __future__ import annotations

import inspect
import itertools
import json
import math
import subprocess
import sys
import warnings
from pathlib import Path

import numpy as np
import pytest

from ams_gate import gate
from ams_gate.auto import cache as cache_mod
from ams_gate.auto import engine, estimates, planner, tpath
from ams_gate.auto.engine import ACCEPT, FUTILE, NOISE, Core, Gate, GateMeta, route, run_batch
from ams_gate.auto.many import gate_many, read_ledger, report
from ams_gate.auto.output import human_line, parse_human_line
from ams_gate.contracts import V02_FIELDS, EvalRecord, Row, State
from ams_gate.stats.bounds import student_t

pytestmark = pytest.mark.filterwarnings("ignore::ams_gate.auto.tpath.AsymptoticContractWarning")
CASES = [f"q{i:03d}" for i in range(300)]


def binary_eval(p_parent: float, p_child: float, salt: int = 0):
    """Deterministic per (candidate, case, seed): independent Bernoulli scores, returned as floats."""

    def ev(cand: str, case: str, seed: int) -> float:
        h = cache_mod.H(salt, cand, case, seed) / 2**63
        return float(h < (p_child if cand == "child" else p_parent))

    return ev


def normal_eval(gain: float, sd: float = 1.0, salt: int = 0):
    def ev(cand: str, case: str, seed: int) -> float:
        rng = np.random.default_rng(cache_mod.H(salt, cand, case, seed))
        return float(rng.normal() * sd + (gain if cand == "child" else 0.0))

    return ev


# Claims: C97
def test_c97_module_layout() -> None:
    import importlib

    for mod in ("exact", "emix", "tpath", "engine", "cache", "planner", "estimates", "many"):
        importlib.import_module(f"ams_gate.auto.{mod}")
    assert callable(engine.route) and inspect.isclass(engine.Gate) and engine.State is State


# Claims: C98
def test_c98_route_pure_function() -> None:
    assert list(inspect.signature(route).parameters) == ["outcome", "min_gain", "mode"]
    assert route("binary", 0.0) == "EXACT"
    assert route("binary", 0.05) == "BET-FIXED"
    assert route("bounded", 0.0) == "BET-FIXED"
    assert route("unbounded", 0.0) == "T" and route(None, 0.0) == "T"
    assert route("binary", 0.0, "sequential") == "sequential"
    with pytest.raises(ValueError):
        route("weird", 0.0)


# Claims: C96
def test_c96_v01_modes_keep_key_set_and_golden_verdicts() -> None:
    from ams_gate.install import selftest_report

    recs = [EvalRecord(c, f"k{i}", 1, "confirm", float(i % 3) * (0.1 if c == "child" else 0.0))
            for i in range(40) for c in ("parent", "child")]
    for mode in ("sequential", "fixed"):
        d = gate(records=recs, mode=mode, max_pairs=40).to_dict()
        assert not set(V02_FIELDS) & set(d)
    rows = {r["name"]: r for r in selftest_report()}
    assert all(r["ok"] for r in rows.values()), rows


# Claims: C99
def test_c99_offline_step_equals_live_on_same_rows() -> None:
    ev = binary_eval(0.5, 0.65)
    scored: list[EvalRecord] = []

    def rec(c: str, k: str, s: int) -> float:
        v = ev(c, k, s)
        scored.append(EvalRecord(c, k, s, "confirm", v))
        return v

    live = gate(rec, cases=CASES, outcome="binary", seeds=[7], min_effect=0.1)
    off = gate(records=scored, cases=CASES, outcome="binary", seeds=[7], min_effect=0.1)
    assert live.to_dict() | {"evals": 0, "calls": 0} == off.to_dict() | {"evals": 0, "calls": 0}
    core = Core("EXACT", 50)
    g = Gate(core, schedule=[Row(c, 1) for c in CASES[:50]], meta=GateMeta(outcome="binary"))
    st = g.step([])
    assert st.status == "KEEP_SAMPLING" and st.next_rows(2) == [Row(CASES[0], 1), Row(CASES[1], 1)]
    assert st.verdict is None


# Claims: C100
def test_c100_precedence_and_host_budget() -> None:
    core = Core("EXACT", 20, min_effect=0.9, alpha_f=0.2)
    st = core.init(1)
    for _ in range(15):
        core.observe(st, np.array([1.0]))
    st["F"] = st["F"] + 50.0  # futility far above 1/alpha_f at the same look
    code, _why = core.decide(st, 15)
    assert code[0] == ACCEPT  # FUTILE never overrides a certain ACCEPT
    v = gate(binary_eval(0.2, 0.9), cases=CASES, outcome="binary", budget=20)
    assert v.verdict == "NOISE" and v.stop_reason == "host_budget" and v.calls <= 20
    v2 = gate(normal_eval(3.0), cases=CASES, budget=30)
    assert v2.verdict == "NOISE" and v2.stop_reason == "host_budget"


# Claims: C101
def test_c101_horizon_fixed_before_rows_never_extended() -> None:
    hs = {gate(binary_eval(0.5, p, s), cases=CASES[:150], outcome="binary").horizon for p, s in ((0.5, 1), (0.9, 2))}
    assert hs == {150}
    core = Core("EXACT", 30)
    g = Gate(core, schedule=[Row(c, 1) for c in CASES[:30]], meta=GateMeta(outcome="binary"))
    for c in CASES[:10]:
        g.step([EvalRecord("parent", c, 1, "confirm", 0.0), EvalRecord("child", c, 1, "confirm", 0.0)])
        assert g.core.horizon == 30 and g.state.horizon == 30


# Claims: C102
def test_c102_type_source_precedence(tmp_path: Path) -> None:
    def as_bool(c: str, k: str, s: int):
        return bool(binary_eval(0.5, 0.6)(c, k, s))

    def as_dict(c: str, k: str, s: int):
        return {"score": binary_eval(0.5, 0.6)(c, k, s), "type": "binary"}

    assert gate(as_bool, cases=CASES).route == "EXACT" and gate(as_bool, cases=CASES).type_source == "bool"
    assert gate(as_dict, cases=CASES).type_source == "eval"
    (tmp_path / "config.json").write_text(json.dumps({"outcome": "binary"}))
    v = gate(binary_eval(0.5, 0.6), cases=CASES, state_dir=str(tmp_path))
    assert v.route == "EXACT" and v.type_source == "config"
    assert gate(binary_eval(0.5, 0.6), cases=CASES).route == "T"  # undeclared numeric scores: T


# Claims: C103
def test_c103_k6_never_infer_binary_and_contract_error() -> None:
    v = gate(binary_eval(0.5, 0.6), cases=CASES)  # numeric 0/1 floats, undeclared
    assert v.route == "T" and v.outcome == "unbounded"

    bad = gate(lambda c, k, s: 0.5 if c == "child" else 1.0, cases=CASES, outcome="binary")
    assert bad.verdict == "ERROR" and bad.stop_reason == "contract_error" and bad.route == "EXACT"
    g = Gate(Core("EXACT", 20), schedule=[Row(c, 1) for c in CASES[:20]], meta=GateMeta(outcome="binary"))
    st = g.step([EvalRecord("parent", CASES[0], 1, "confirm", 0.0), EvalRecord("child", CASES[0], 1, "confirm", 0.5)])
    assert st.status == "ERROR" and st.verdict.verdict == "ERROR" and st.verdict.stop_reason == "contract_error"
    assert st.verdict.route == "EXACT"  # no switch to another test


# Claims: C104
def test_c104_plan_writes_outcome_once(tmp_path: Path) -> None:
    pilot = tmp_path / "pilot.jsonl"
    rows = [{"candidate": c, "case": f"k{i}", "seed": s, "split": "pilot", "score": float((i + s + (c == "b")) % 2)}
            for i in range(13) for s in (1, 2) for c in ("a", "b")]
    pilot.write_text("\n".join(json.dumps(r) for r in rows))
    sd = tmp_path / "st"
    out = subprocess.run([sys.executable, "-m", "ams_gate.cli", "plan", str(pilot), "--state-dir", str(sd)],
                         capture_output=True, text=True, check=False)
    assert out.returncode == 0, out.stderr
    cfg = json.loads((sd / "config.json").read_text())
    assert cfg == {"outcome": "binary", "type_source": "pilot"}
    assert not planner.write_outcome_config(str(sd), "unbounded")  # written once
    few = planner.pilot_stats([EvalRecord.from_dict(r) for r in rows[:49]])
    assert planner.propose_outcome(few) is None
    nonbin = planner.pilot_stats([EvalRecord("a", "k", 1, "pilot", 0.5), *[EvalRecord.from_dict(r) for r in rows]])
    assert planner.propose_outcome(nonbin) is None


# Claims: C105
def test_c105_k1_exact_rows_distinct_cases_permuted_selection_excluded() -> None:
    """C105, C244: EXACT rows are distinct cases, and the plan caps n at the eligible pool."""
    sel = [EvalRecord(c, CASES[5], 99, "selection", 1.0) for c in ("parent", "child")]
    seen: list[str] = []

    def ev(c: str, k: str, s: int) -> float:
        if c == "parent":
            seen.append(k)
        return binary_eval(0.5, 0.5)(c, k, s)

    v = gate(ev, cases=CASES[:40], outcome="binary", selection=sel)
    assert len(seen) == len(set(seen)) and CASES[5] not in seen
    assert v.horizon == 39  # n <= eligible pool
    assert seen != sorted(seen)
    with pytest.raises(ValueError, match="selection"):
        gate(records=[EvalRecord(c, CASES[5], 1, "confirm", 1.0) for c in ("parent", "child")] + sel,
             outcome="binary")


# Claims: C117
def test_c117_t_endpoint_equals_student_t_and_batch() -> None:
    rng = np.random.default_rng(4)
    core = Core("T", 60, n_seeds=3)
    x = rng.normal(0.2, 1.0, size=(400, 20, 3))
    res = run_batch(core, x)
    for i in range(400):
        d = x[i].ravel()
        idx = np.repeat(np.arange(20), 3)
        lo, hi = student_t(d, idx, alpha=0.05, t_star=60)
        want = ACCEPT if lo > 0 else (engine.REJECT if hi < 0 else NOISE)
        assert res.code[i] == want
    v = gate(normal_eval(0.3), cases=CASES[:120])
    assert v.route == "T" and v.stop_reason == "horizon_reached" and v.guarantee == "asymptotic"


# Claims: C118
def test_c118_t_futility_prop_b1_and_looks() -> None:
    t, a, n = 50, 0.2, 200
    r2 = tpath.rho2(a, n)
    want = math.sqrt(2 * (t * r2 + 1) / (t * t * r2) * math.log((1 + math.sqrt(t * r2 + 1)) / (2 * a)))
    assert tpath.ucb_factor(t, a, n) == pytest.approx(want, rel=1e-14)
    assert r2 == pytest.approx((-2 * math.log(0.4) + math.log(-2 * math.log(0.4) + 1)) / n)
    assert not tpath.futile(-5.0, 0.1, 50, 19, a, n, 0.1)  # no look before 20 rows
    assert not tpath.futile(-5.0, 0.1, 9, 40, a, n, 0.1)  # nor with C < 10
    assert tpath.futile(-5.0, 0.1, 50, 50, a, n, 0.1)
    warnings.simplefilter("always")
    with pytest.warns(tpath.AsymptoticContractWarning, match="finite variance"):
        v = gate(normal_eval(-1.0), cases=CASES, min_effect=0.3)
    assert v.verdict == "FUTILE" and v.guarantee == "asymptotic" and v.futility_e is None


# Claims: C119
def test_c119_t_min_cases_and_ties() -> None:
    with pytest.raises(ValueError, match="C >= 10"):
        gate(normal_eval(0.1), cases=CASES[:9])
    tie = gate(lambda c, k, s: 1.0, cases=CASES[:50])
    assert tie.verdict == "NOISE" and tie.se == 0.0
    # se == 0 carries no variance information: futility never fires on it (audit 2026-12-05 P1-5), the endpoint is NOISE
    tie_f = gate(lambda c, k, s: 1.0, cases=CASES[:50], min_effect=0.1)
    assert tie_f.verdict == "NOISE" and tie_f.se == 0.0


def _cached_pair(tmp_path: Path, salt: int = 3, n: int = 120):
    ev = binary_eval(0.5, 0.5, salt)
    calls = {"parent": 0, "child": 0}

    def counted(c: str, k: str, s: int) -> float:
        calls[c] += 1
        return ev(c, k, s)

    kw = {"cases": CASES[:n], "outcome": "binary", "cache": True, "state_dir": None, "parent_id": "P1", "eval_id": "ev",
              "cache_root": str(tmp_path)}
    return counted, calls, kw


# Claims: C120
def test_c120_e3_parent_stream_and_cache_reuse(tmp_path: Path) -> None:
    counted, calls, kw = _cached_pair(tmp_path)
    v1 = gate(counted, **kw)
    p1 = calls["parent"]
    v2 = gate(counted, **kw)
    assert v1.cached_parent_calls == 0 and v2.cached_parent_calls > 0
    assert calls["parent"] - p1 == v2.n - v2.cached_parent_calls  # the parent is never re-scored on cached rows
    assert v2.calls == 2 * v2.n - v2.cached_parent_calls  # E3: calls count
    sha = cache_mod.eval_config_sha("ev", CASES[:120])
    path = tmp_path / "cache" / sha / "P1.jsonl"
    entries = [json.loads(ln) for ln in path.read_text().splitlines()]
    s = cache_mod.ParentStream("P1", CASES[:120], sha, tmp_path)
    for e in entries:
        assert e["seed"] == cache_mod.H("P1#0", e["j"]) < 2**63 and e["stream"] == "P1#0"
    assert s.cached(entries[0]["j"]) is not None


# Claims: C121
def test_c121_i7_each_condition_enforced(tmp_path: Path) -> None:
    sha = cache_mod.eval_config_sha("ev", CASES[:50])
    s = cache_mod.ParentStream("P", CASES[:50], sha, tmp_path)
    case, seed = s.row(1)
    good = {"stream": "P#0", "j": 1, "case": case, "seed": seed, "score": 1.0, "sha": sha, "drawn_by": "stream"}
    bad_b = good | {"stream": "Q#0", "j": 2, "case": s.row(2)[0], "seed": s.row(2)[1]}  # another parent's stream
    bad_c = good | {"sha": "0" * 16, "j": 3, "case": s.row(3)[0], "seed": s.row(3)[1]}  # eval config differs
    bad_d = good | {"drawn_by": "score", "j": 4, "case": s.row(4)[0], "seed": s.row(4)[1]}  # chosen by score
    bad_d2 = good | {"j": 5, "case": "not-the-stream-case", "seed": s.row(5)[1]}
    s.dir.mkdir(parents=True, exist_ok=True)
    s.path.write_text("\n".join(json.dumps(e) for e in (good, bad_b, bad_c, bad_d, bad_d2)) + "\n")
    s2 = cache_mod.ParentStream("P", CASES[:50], sha, tmp_path)
    assert s2.cached(1) == 1.0 and all(s2.cached(j) is None for j in (2, 3, 4, 5))
    # (a): a row whose case is in a selection record is not eligible, at the case level
    assert 1 not in s2.eligible({case}, set())
    # (c): another confirm pool or eval identity gives another sha
    assert cache_mod.eval_config_sha("ev", CASES[:49]) != sha and cache_mod.eval_config_sha("ev2", CASES[:50]) != sha


# Claims: C122
def test_c122_k3_e2_scope_rotation_and_law(tmp_path: Path) -> None:
    counted, _calls, kw = _cached_pair(tmp_path)
    t_kw = {k: v for k, v in kw.items() if k != "outcome"}
    assert gate(counted, **t_kw).cached_parent_calls == 0  # T route: cache off
    assert not (tmp_path / "cache").exists()
    v1 = gate(counted, **kw)
    v2 = gate(counted, **kw)
    # E2: with the cache the gate sees the same rows and scores as without it, so the same verdict and estimates
    fresh_root = tmp_path / "fresh"
    v2_nocache = gate(counted, **(kw | {"cache_root": str(fresh_root)}))
    assert (v2.verdict, v2.n, v2.paired_gain, v2.fresh_seeds) == (
        v2_nocache.verdict, v2_nocache.n, v2_nocache.paired_gain, v2_nocache.fresh_seeds)
    del v1
    # rotation after an ACCEPT
    _win, _, kw2 = _cached_pair(tmp_path, salt=5)
    acc = gate(binary_eval(0.2, 0.9, 5), **kw2)
    assert acc.verdict == "ACCEPT"
    sha = cache_mod.eval_config_sha("ev", CASES[:120])
    assert cache_mod.ParentStream("P1", CASES[:120], sha, tmp_path).generation == 1
    # ams-gate run never turns the cache on
    src = Path(inspect.getsourcefile(engine)).with_name("output.py").read_text()
    assert '"cache": False' in src


# Claims: C123
def test_c123_f4_predicted_sequential_pairs_removed() -> None:
    from ams_gate.contracts import Plan
    from ams_gate.stats import gstudy

    assert "predicted_sequential_pairs" not in Plan.__dataclass_fields__
    assert not hasattr(gstudy, "predicted_sequential_pairs")
    assert "predicted_sequential_pairs" not in planner.make_plan("EXACT", d_hat=0.3).to_dict()


# Claims: C124
def test_c124_horizon_and_power() -> None:
    from fractions import Fraction

    from ams_gate.auto import exact

    n, d, dl = 12, 0.4, 0.2
    theta = (d + dl) / (2 * d)
    brute = sum(math.comb(n, m) * d**m * (1 - d) ** (n - m)
                * sum(math.comb(m, r) * theta**r * (1 - theta) ** (m - r) for r in range(exact.k_alpha(m), m + 1))
                for m in range(n + 1))
    assert exact.pi_n(n, dl, d) == pytest.approx(brute, rel=1e-12)
    n_star, pw = exact.horizon_for(0.15, 0.3, 0.8, Fraction(1, 20), 400)
    assert pw >= 0.8 and all(exact.pi_n(m, 0.15, 0.3) < 0.8 for m in range(10, n_star))
    capped = planner.make_plan("EXACT", d_hat=0.3, min_effect=0.02, max_pairs=100)
    assert capped.horizon == 100 and capped.achieved_power < 0.8
    t_plan = planner.make_plan("T", sd=1.0, min_effect=0.5, min_gain=0.1)
    z = 1.6448536269514722 + 0.8416212335729143
    assert t_plan.horizon == math.ceil((z / 0.4) ** 2)
    bf = planner.make_plan("BET-FIXED", d_hat=0.4, min_gain=0.05, sims=200)
    assert bf.power_cost_vs_t is not None


# Claims: C125
def test_c125_f1_f2_predict_runs_the_gate_core(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = {"n": 0}
    real = planner.run_batch

    def spy(core, x):
        calls["n"] += 1
        return real(core, x)

    monkeypatch.setattr(planner, "run_batch", spy)
    pl = planner.make_plan("EXACT", d_hat=0.3, max_pairs=150)
    out = planner.predict(pl, R=1000, seed=1)
    assert calls["n"] == 4 and len(out["deltas"]) == 4
    row = next(iter(out["deltas"].values()))
    for k in ("p_accept", "p_reject", "p_futile", "p_noise", "e_pairs", "e_calls", "q_pairs", "cdf_pairs_given_accept"):
        assert k in row
    from ams_gate.auto import exact

    nofut = planner.AutoPlan("EXACT", 150, 1, None, "cold", "user", d_hat=0.3)
    sim = planner.predict(nofut, deltas=[0.1], R=6000, seed=2)["deltas"]["0.1"]["p_accept"]
    want = exact.pi_n(150, 0.1, 0.3)
    assert abs(sim - want) <= 4 * math.sqrt(want * (1 - want) / 6000)


# Claims: C126
def test_c126_f3_mde_monotone() -> None:
    from ams_gate.auto import exact

    m = [exact.mde(n, 0.3) for n in (50, 100, 200)]
    assert m[0] > m[1] > m[2]
    assert all(exact.pi_n(100, a, 0.3) <= exact.pi_n(100, b, 0.3) for a, b in ((0.0, 0.05), (0.05, 0.1), (0.1, 0.2)))
    t = planner.make_plan("T", sd=2.0, max_pairs=100)
    assert t.min_effect == pytest.approx((1.6448536269514722 + 0.8416212335729143) * 2.0 / 10.0)


# Claims: C127, C128
def test_c127_history_earlier_parents_frozen_cold(tmp_path: Path) -> None:
    sd = str(tmp_path)
    for i in range(25):
        gate(binary_eval(0.5, 0.5, i), cases=CASES[:60], outcome="binary", state_dir=sd, parent_id=f"old{i}")
    gate(binary_eval(0.5, 0.5, 99), cases=CASES[:60], outcome="binary", state_dir=sd, parent_id="P")
    hist = planner.history_stats(sd, "P")
    assert hist["gates"] == 20 and "P" not in hist["parents"]
    pl = planner.frozen_plan(sd, "P", "EXACT", max_pairs=60, pool=60)
    assert pl.plan_source == "history" and planner.frozen_plan(sd, "P", "EXACT") == pl
    cold = gate(binary_eval(0.5, 0.5), cases=CASES[:60], outcome="binary")
    assert cold.plan_source == "cold" and cold.horizon == 60 and cold.min_effect is None


# Claims: C129
def test_c129_k4_stored_gain() -> None:
    assert estimates.stored_gain(0.3, 0.0, 0.1, 0.0) == 0.3
    deep = estimates.stored_gain(10.0, 1.0, 1.0, 0.0)  # z = 9 above the threshold: no 0/0 underflow
    assert math.isfinite(deep) and 9.0 < deep < 10.0
    assert estimates.stored_gain(0.11, 0.1, 0.1, 0.05) >= 0.05  # the floor
    assert estimates.stored_gain(0.1, 0.05, 0.1, 0.0) == 0.0  # g == c: no root, floor
    g = Gate(Core("EXACT", 100), schedule=[Row(c, 1) for c in CASES[:100]], meta=GateMeta(outcome="binary"))
    g.st["b"][0], g.st["c"][0] = 30, 10
    assert g.accept_threshold(100, 100, 0.05) == (2 * 26 - 1 - 40) / 100  # k_alpha(40) = 26, continuity corrected
    rng = np.random.default_rng(1)
    delta, se = 0.1, 0.05
    c = 1.6448536269514722 * se
    gs = rng.normal(delta, se, 40000)
    acc = gs[gs > c]
    stored = np.array([estimates.stored_gain(x, se, c, 0.0) for x in acc[:6000]])
    assert abs(np.mean(stored >= delta) - 0.5) < 0.03


# Claims: C130
def test_c130_g2_selection_shrinkage_and_kelley_never_decides() -> None:
    sel = [EvalRecord(c, f"s{i}", 5, "selection", 1.0 if c == "child" else 0.0) for i in range(5)
           for c in ("parent", "child")]
    v = gate(binary_eval(0.5, 0.7), cases=CASES, outcome="binary", selection=sel)
    assert v.selection_gain == 1.0 and v.selection_shrinkage == pytest.approx(v.paired_gain)
    a = gate(binary_eval(0.5, 0.6), cases=CASES, outcome="binary", prior=(0.0, 1e-9))
    b = gate(binary_eval(0.5, 0.6), cases=CASES, outcome="binary", prior=(5.0, 100.0))
    assert (a.verdict, a.n) == (b.verdict, b.n) and a.shrunk_gain != b.shrunk_gain


# Claims: C131
def test_c131_gate_many(tmp_path: Path) -> None:
    calls = {"parent": 0}

    def ev(c: str, k: str, s: int) -> float:
        if c == "P":
            calls["parent"] += 1
        p = {"P": 0.5, "A": 0.5, "B": 0.85, "C": 0.75}[c]
        return float(cache_mod.H(c, k, s) / 2**63 < p)

    win, vs = gate_many(ev, parent="P", children=["A", "B", "C"], cases=CASES, outcome="binary", min_effect=0.1,
                        state_dir=str(tmp_path))
    assert all(v.alpha == pytest.approx(0.05 / 3) and v.alpha_f == 0.2 for v in vs.values())
    rows = max(v.n for v in vs.values())
    assert calls["parent"] <= rows  # one parent call per row of the shared stream
    acc = [c for c, v in vs.items() if v.verdict == "ACCEPT"]
    assert win == max(acc, key=lambda c: vs[c].stored_gain)
    assert len(read_ledger(str(tmp_path))) == 3


# Claims: C132
def test_c132_ledger_and_report(tmp_path: Path) -> None:
    sd = str(tmp_path)
    for i in range(3):
        gate(binary_eval(0.5, 0.6, i), cases=CASES[:80], outcome="binary", state_dir=sd)
    doc = report(sd)
    assert doc["gates"] == 3 and "alpha * gates" in doc["false_keep_basis"]
    with open(tmp_path / "log" / "verdicts.jsonl", "a") as f:
        f.write(json.dumps({"parent": "x", "cache": True, "in_contract": False, "verdict": {"alpha": 0.05}}) + "\n")
    doc = report(sd)
    assert "proposals scheduled" in doc["false_keep_basis"] and doc["false_keep_bound"] == pytest.approx(0.2)
    out = subprocess.run([sys.executable, "-m", "ams_gate.cli", "report", "--state-dir", sd], capture_output=True,
                         text=True, check=False)
    assert out.returncode == 0 and "gates 4" in out.stdout and "selection_shrinkage" in out.stdout


def _run(*args: str, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "ams_gate.cli", *args], capture_output=True, text=True, cwd=cwd,
                          check=False)


# Claims: C138
def test_c138_cli_run_eval_retry_offline_keep_sampling(tmp_path: Path) -> None:
    cases = tmp_path / "cases.txt"
    cases.write_text("\n".join(CASES[:60]))
    script = tmp_path / "ev.py"
    script.write_text(
        "import sys, json, os, hashlib\n"
        "cand, case, seed = sys.argv[1:4]\n"
        "flag = os.path.join(sys.argv[4], case + cand)\n"
        "if case == 'q001' and cand == 'child' and not os.path.exists(flag):\n"
        "    open(flag, 'w').close(); sys.exit(3)\n"
        "h = int(hashlib.sha256((cand + case + seed).encode()).hexdigest(), 16) % 100\n"
        "print(json.dumps(h < (70 if cand == 'child' else 50)))\n")
    tmpl = f"{sys.executable} {script} {{candidate}} {{case}} {{seed}} {tmp_path}"
    p = _run("run", "--eval", tmpl, "--cases", str(cases), "--state-dir", str(tmp_path / "s"), cwd=tmp_path)
    assert p.returncode in (0, 10, 11, 13), p.stderr
    _line, js = p.stdout.splitlines()[:2]
    v = json.loads(js)
    assert v["route"] == "EXACT" and v["type_source"] == "bool"
    led = read_ledger(str(tmp_path / "s"))
    assert led[-1]["retries"] == 1
    bad = tmp_path / "bad.py"
    bad.write_text("print('nope')\n")
    p = _run("run", "--eval", f"{sys.executable} {bad} {{candidate}}", "--cases", str(cases), "--json", cwd=tmp_path)
    assert p.returncode == 15 and json.loads(p.stdout)["stop_reason"] == "eval_error"
    recs = tmp_path / "rows.jsonl"
    recs.write_text("")
    p = _run("run", "--records", str(recs), "--cases", str(cases), "--outcome", "binary", cwd=tmp_path)
    assert p.returncode == 14
    doc = json.loads(p.stdout.splitlines()[-1])
    assert doc["status"] == "KEEP_SAMPLING" and len(doc["next_rows"]) == 60
    # plan with no pilot reads the history
    p = _run("plan", "--state-dir", str(tmp_path / "s"), "--outcome", "binary", "--pool", "60", cwd=tmp_path)
    assert p.returncode == 0, p.stderr
    assert json.loads(p.stdout)["plan"]["plan_source"] == "history"


# Claims: C139
def test_c139_i1_i2_human_line_json_and_flip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    v = gate(binary_eval(0.4, 0.8), cases=CASES, outcome="binary", min_effect=0.1)
    d = v.to_dict()
    for k in ("outcome", "type_source", "route", "guarantee", "horizon", "min_effect", "min_effect_source", "alpha_f",
              "futility_e", "calls", "cached_parent_calls", "stored_gain", "selection_shrinkage", "stratum_gains",
              "plan_source", "realized_over_planned_se", "counterfactual"):
        assert k in d
    assert "Infinity" not in v.to_json() and "NaN" not in v.to_json()
    parsed = parse_human_line(human_line(v, 0.01))
    for k, val in parsed.items():
        want = d[k]
        assert (val == want) if not isinstance(val, float) else val == pytest.approx(want, rel=1e-3, abs=1e-12), k
    from ams_gate.auto import output
    from ams_gate.contracts import CounterfactualResult
    from ams_gate.counterfactual import probe

    monkeypatch.setattr(probe, "flip_test", lambda s, a, o=None: CounterfactualResult(s.task_id, True, False, None))
    spec = tmp_path / "flip.json"
    spec.write_text(json.dumps({"agent_cmd": "true", "spec": {"task_id": "t", "rule": "a", "rival": "not a",
                                                              "base_case": {"a": True}, "flip_fact": "a"}}))
    out = output.run_flip(v, str(spec))
    assert v.verdict == "ACCEPT" and out.verdict == "UNDISCRIMINATED" and out.counterfactual["flip"] == "fail"


# Claims: C140
def test_c140_hooks_auto_and_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from ams_gate.integrations import hillclimb

    monkeypatch.chdir(tmp_path)
    ev = binary_eval(0.5, 0.5, 8)
    v = hillclimb.confirm_win(lambda o, k, s: ev("child" if o == "kid" else "parent", k, s), CASES[:100],
                              parent="inc", child="kid", outcome="binary", min_effect=0.1,
                                  eval_id="ev", cache_root=str(tmp_path))
    assert v.mode == "auto" and v.route == "EXACT"
    v2 = hillclimb.confirm_win(lambda o, k, s: ev("child" if o == "kid2" else "parent", k, s), CASES[:100],
                               parent="inc", child="kid2", outcome="binary", min_effect=0.1,
                                  eval_id="ev", cache_root=str(tmp_path))
    assert v2.cached_parent_calls > 0  # the incumbent's stream is reused by its next child
    assert hillclimb.confirm_win(lambda o, k, s: 0.1 * (o == "kid"), CASES[:60], parent="inc", child="kid",
                                 mode="sequential").mode == "sequential"


def test_speed_exact_null_batch() -> None:
    """Measured for RESULT-A: 10,000 EXACT null gates of 200 rows with futility on."""
    import time

    core = Core("EXACT", 200, min_effect=0.1)
    rng = np.random.default_rng(0)
    x = (rng.random((10000, 200)) < 0.3) * rng.choice([-1.0, 1.0], size=(10000, 200))
    t0 = time.perf_counter()
    res = run_batch(core, x)
    dt = time.perf_counter() - t0
    print(f"\nEXACT null batch: {10000 / dt:.0f} gates/s ({dt:.3f} s); futile {res.rate(FUTILE):.3f}")
    assert dt < 30


# Claims: C104
def test_c104_init_pilot_writes_outcome(tmp_path: Path) -> None:
    # Claims: C104. `ams-gate init --pilot FILE` writes the proposed outcome once, like `ams-gate plan`.
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "CLAUDE.md").write_text("# project\n")
    pilot = tmp_path / "pilot.jsonl"
    rows = [{"candidate": c, "case": f"k{i}", "seed": s, "split": "pilot", "score": float((i + s + (c == "b")) % 2)}
            for i in range(13) for s in (1, 2) for c in ("a", "b")]
    pilot.write_text("\n".join(json.dumps(r) for r in rows))
    out = subprocess.run([sys.executable, "-m", "ams_gate.cli", "init", str(repo), "--pilot", str(pilot)],
                         capture_output=True, text=True, check=False)
    assert out.returncode == 0, out.stderr + out.stdout
    cfg = json.loads((repo / ".ams-gate" / "config.json").read_text())
    assert cfg == {"outcome": "binary", "type_source": "pilot"}


# Claims: C127
def test_c127_gate_with_state_dir_plans_from_earlier_parents_history(tmp_path: Path) -> None:
    # A gate with a state_dir and no plan, horizon or min_effect plans from the loop's history of earlier parents.
    sd = str(tmp_path / "st")
    ev = binary_eval(0.5, 0.6, salt=127)
    first = gate(ev, parent="p0", child="c0", cases=CASES, outcome="binary", state_dir=sd, parent_id="p0")
    assert first.plan_source == "cold"
    later = gate(ev, parent="p1", child="c1", cases=CASES, outcome="binary", state_dir=sd, parent_id="p1")
    assert later.plan_source == "history"
    no_state = gate(ev, parent="p1", child="c1", cases=CASES, outcome="binary")
    assert no_state.plan_source == "cold"


# ------------------------------------------------------------------------------------------------ fix round 1


def _confirm_rows(n: int, p: float, c: float) -> list[EvalRecord]:
    return [EvalRecord(cand, CASES[i], 1, "confirm", v) for i in range(n) for cand, v in (("parent", p), ("child", c))]


# Claims: C100, C101, C152
def test_c100_c101_offline_without_cases_keeps_the_horizon(tmp_path: Path) -> None:
    # Rows that end before a fixed horizon are a host budget cut (NOISE), never a horizon shrunk to the rows supplied.
    recs5 = _confirm_rows(5, 0.0, 1.0)
    v = gate(records=recs5, outcome="binary", horizon=200)
    assert v.horizon == 200 and v.verdict == "NOISE" and v.stop_reason == "host_budget" and v.n == 5
    cold = gate(records=recs5, outcome="binary")
    assert cold.horizon == 200 and cold.verdict == "NOISE" and cold.stop_reason == "host_budget"
    t = gate(records=_confirm_rows(5, 0.0, 3.0), horizon=200)
    assert t.route == "T" and t.verdict == "NOISE" and t.stop_reason == "host_budget"
    full = gate(records=_confirm_rows(40, 0.0, 1.0), outcome="binary", horizon=40)
    assert full.horizon == 40 and full.verdict == "ACCEPT"


# Claims: C102
def test_c102_eval_form_outranks_config(tmp_path: Path) -> None:
    (tmp_path / "config.json").write_text(json.dumps({"outcome": "unbounded"}))

    def as_bool(c: str, k: str, s: int):
        return bool(binary_eval(0.5, 0.6)(c, k, s))

    def as_dict(c: str, k: str, s: int):
        return {"score": binary_eval(0.5, 0.6)(c, k, s), "type": "binary"}

    vb = gate(as_bool, cases=CASES, state_dir=str(tmp_path))
    assert (vb.outcome, vb.route, vb.type_source) == ("binary", "EXACT", "bool")
    vd = gate(as_dict, cases=CASES, state_dir=str(tmp_path))
    assert (vd.outcome, vd.route, vd.type_source) == ("binary", "EXACT", "eval")
    va = gate(as_bool, cases=CASES, outcome="unbounded")  # an adapter declaration ranks below the eval's own form
    assert va.route == "EXACT" and va.type_source == "bool"
    vc = gate(binary_eval(0.5, 0.6), cases=CASES, outcome="binary", state_dir=str(tmp_path))
    assert vc.route == "EXACT" and vc.type_source == "user"  # adapter above config


# Claims: C102, C122
def test_c102_c122_gepa_hook_passes_the_eval_form_through(unpatched_gepa, tmp_path: Path,
                                                           monkeypatch: pytest.MonkeyPatch) -> None:
    import gepa
    from gepa.core.adapter import EvaluationBatch

    from ams_gate.integrations import gepa as gepa_hook

    monkeypatch.chdir(tmp_path)

    class Adapter:
        propose_new_texts = None

        def evaluate(self, batch, candidate, capture_traces=False):
            s = [1.0 if candidate["prompt"] == "good" else 0.5 for _ in batch]
            return EvaluationBatch(outputs=[None] * len(batch), scores=s,
                                   trajectories=[{}] * len(batch) if capture_traces else None)

        def make_reflective_dataset(self, candidate, eval_batch, components_to_update):
            return {c: [{"Inputs": "x", "Generated Outputs": "y", "Feedback": "z"}] for c in components_to_update}

    def bool_eval(candidate: dict, ex: dict, seed: int) -> bool:
        p = 0.9 if candidate["prompt"] == "good" else 0.3
        return cache_mod.H(candidate["prompt"], ex["id"], seed) / 2**63 < p

    gepa_hook.patch(evaluate=bool_eval, confirm=[{"id": 1000 + i} for i in range(80)])
    gepa.optimize(seed_candidate={"prompt": "base"}, trainset=[{"id": i} for i in range(6)],
                  valset=[{"id": 100 + i} for i in range(6)], adapter=Adapter(),
                  custom_candidate_proposer=lambda c, r, k: {"prompt": "good"}, reflection_minibatch_size=3,
                  max_metric_calls=24, seed=0)
    v = gepa_hook.verdicts[0]
    assert (v.outcome, v.route, v.type_source) == ("binary", "EXACT", "bool")
    assert (tmp_path / ".ams-gate" / "cache").is_dir()  # the cache runs on a binary type declared by bool scores


@pytest.fixture
def unpatched_gepa():
    yield
    from ams_gate.integrations import gepa as gepa_hook

    gepa_hook.unpatch()


# Claims: C102
def test_c102_harness2_hook_passes_dict_scores_through(tmp_path: Path) -> None:
    from types import SimpleNamespace

    from ams_gate.integrations import harness2 as hook

    def evaluate(harness_dir, case, seed):
        return {"score": float(harness_dir.name == "c1"), "type": "binary"}

    hook.verdicts.clear()
    hook._config.update(evaluate=evaluate, cases=[f"q{i}" for i in range(60)], on_verdict=lambda label, v: None,
                        gate_kwargs={"max_pairs": 60})
    try:
        wrapped = hook._gated(lambda *a, **k: {"cue": "x"})
        sel = SimpleNamespace(ok=True, chosen_is_base=False, chosen_label="c1", mode="agg", k=1, experience={})
        wrapped("t0", sel, {"c1": SimpleNamespace(run_dir=tmp_path)},
                adapter=SimpleNamespace(base_harness=lambda: tmp_path / "base"), prop=None, work_dir=tmp_path)
        _, v = hook.verdicts[-1]
        assert (v.outcome, v.route, v.type_source, v.verdict) == ("binary", "EXACT", "eval", "ACCEPT")
        assert v.cached_parent_calls == 0  # Harness2 runs uncached
    finally:
        hook.unpatch()


# Claims: C122
def test_c122_cache_on_for_bool_declared_binary(tmp_path: Path) -> None:
    ev = binary_eval(0.5, 0.5, 122)

    def as_bool(c: str, k: str, s: int):
        return bool(ev(c, k, s))

    kw = {"cases": CASES[:120], "cache": True, "parent_id": "P", "cache_root": str(tmp_path), "stream_seed": 1,
          "eval_id": "as-bool"}
    v1 = gate(as_bool, child="c1", **kw)
    assert v1.route == "EXACT" and v1.type_source == "bool" and v1.verdict != "ACCEPT"
    v2 = gate(as_bool, child="c2", **kw)
    assert v2.cached_parent_calls > 0 and v2.calls == 2 * v2.n - v2.cached_parent_calls


# Claims: C122
def test_c122_hillclimb_labels_only_caches_with_parent_id(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from ams_gate.integrations import hillclimb

    monkeypatch.chdir(tmp_path)
    ev = binary_eval(0.5, 0.5, 9)
    kw = {"outcome": "binary", "min_effect": 0.1, "parent_id": "inc-7", "eval_id": "ev"}
    hillclimb.confirm_win(ev, CASES[:100], **kw)
    v2 = hillclimb.confirm_win(ev, CASES[:100], **kw)
    assert v2.cached_parent_calls > 0
    # labels only and no parent_id: the incumbent has no identity, so a cache would mix incumbents; it stays off
    v3 = hillclimb.confirm_win(ev, CASES[:100], outcome="binary", min_effect=0.1, eval_id="ev")
    assert v3.cached_parent_calls == 0


# Claims: C124
def test_c124_t_plan_solves_the_dstudy_under_a_pool_cap() -> None:
    from ams_gate.contracts import VarianceComponents
    from ams_gate.stats.core import norm_cdf, norm_ppf
    from ams_gate.stats.gstudy import dstudy_se

    comp = {"p": 0.01, "c": 0.01, "s_c": 0.01, "pc": 0.005, "ps_c_e": 0.2}
    vc = VarianceComponents(**comp)
    z = norm_ppf(0.95) + norm_ppf(0.8)
    pl = planner.make_plan("T", components=comp, pool=50, max_pairs=200, min_effect=0.1)
    assert pl.n_seeds == 4 and pl.horizon == 200  # cap binds: 50 cases x 4 seeds has the smallest SE
    se = dstudy_se(vc, 50, 4)
    assert pl.achieved_power == pytest.approx(1 - norm_cdf(norm_ppf(0.95) - 0.1 / se), abs=1e-9)
    assert pl.achieved_power > 0.6
    assert pl.sim_power is not None and abs(pl.sim_power - pl.achieved_power) < 0.08  # checked by simulation
    loose = planner.make_plan("T", components=comp, pool=50, max_pairs=200, min_effect=0.2)
    n_c = loose.horizon // loose.n_seeds
    assert dstudy_se(vc, n_c, loose.n_seeds) <= 0.2 / z + 1e-12 and loose.horizon < 200


# Claims: C138, C153
def test_c138_init_writes_cases_run_reads_them_offline_plan_reads_config(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "CLAUDE.md").write_text("# project\n")
    split = tmp_path / "confirm.txt"
    split.write_text("\n".join(CASES[:60]) + "\n")
    p = _run("init", str(repo), "--cases", str(split), cwd=tmp_path)
    assert p.returncode == 0, p.stderr + p.stdout
    assert (repo / ".ams-gate" / "confirm_cases.txt").read_text().split() == CASES[:60]
    # offline --records with no --cases reads .ams-gate/confirm_cases.txt and lists the next rows
    rows = repo / "rows.jsonl"
    rows.write_text("")
    p = _run("run", "--records", str(rows), "--outcome", "binary", cwd=repo)
    assert p.returncode == 14, p.stderr
    doc = json.loads(p.stdout.splitlines()[-1])
    assert doc["status"] == "KEEP_SAMPLING" and doc["horizon"] == 60 and len(doc["next_rows"]) == 60
    # plan from history takes the outcome from .ams-gate/config.json
    sd = tmp_path / "s"
    ev = binary_eval(0.5, 0.6, 138)
    gate(lambda c, k, s: bool(ev(c, k, s)), parent="p0", child="c0", cases=CASES, state_dir=str(sd), parent_id="p0")
    (sd / "config.json").write_text(json.dumps({"outcome": "binary"}))
    p = _run("plan", "--state-dir", str(sd), "--pool", "200", cwd=tmp_path)
    assert p.returncode == 0, p.stderr
    out = json.loads(p.stdout)
    assert out["outcome"] == "binary" and out["type_source"] == "config" and out["plan"]["route"] == "EXACT"


# Claims: C122
def test_c122_cache_requested_on_t_route_wastes_no_calls(tmp_path: Path) -> None:
    # The type sniff reads the stream's first row; when the route turns out T the row opens the uncached schedule.
    v = gate(normal_eval(0.0), cases=CASES[:120], cache=True, parent_id="P", cache_root=str(tmp_path),
             outcome="unbounded", stream_seed=3)
    assert v.route == "T" and v.cached_parent_calls == 0 and v.calls == 2 * v.n


def test_c243_auto_scheduler_is_case_major_over_seeds() -> None:
    """C243: in mode="auto" every seed of one case is scored before the next case begins."""
    calls: list[tuple[str, int]] = []

    def ev(c: str, k: str, s: int) -> float:
        if c == "child":
            calls.append((k, s))
        return (int(k[1:]) * 3 + s + (c == "child")) % 7 / 7.0

    plan = planner.AutoPlan("T", 60, 3, 0.2, "user", "user")
    v = gate(ev, cases=CASES[:40], seeds=[1, 2, 3], outcome="unbounded", plan=plan)
    assert v.route == "T"
    assert calls, "the gate scored no rows"
    order = [k for k, _s in calls]
    blocks = [order[0]] + [b for a, b in itertools.pairwise(order) if a != b]
    assert len(blocks) == len(set(blocks)), "a case was revisited after another case started"
    for case in set(order):
        assert sorted(s for k, s in calls if k == case) == [1, 2, 3]
