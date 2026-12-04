"""EXACT route, futility and BET-FIXED e-processes, golden v0.2 vectors (DESIGN-V02 4, 12, 15.2)."""

from __future__ import annotations

import itertools
import math
from fractions import Fraction

import numpy as np
import pytest

from ams_gate.auto import emix, exact, golden
from ams_gate.auto.engine import ACCEPT, FUTILE, NOISE, OPEN, REJECT, Core, run_batch

A = Fraction(1, 20)


def _brute_p(b: int, c: int) -> Fraction:
    m = b + c
    return Fraction(1) if m == 0 else Fraction(sum(math.comb(m, r) for r in range(b, m + 1)), 2**m)


# Claims: C106
def test_c106_p_values_exact_integer_and_symmetric() -> None:
    assert exact.p_acc_exact(0, 0) == 1
    for b, c in itertools.product(range(12), range(12)):
        assert exact.p_acc_exact(b, c) == _brute_p(b, c)
        assert exact.p_rej_exact(b, c) == exact.p_acc_exact(c, b)
        assert isinstance(exact.p_acc_exact(b, c), Fraction)
    # <= alpha, not < alpha: p_acc(5, 0) = 1/32 exactly accepts at alpha = 1/32
    assert exact.endpoint(5, 0, Fraction(1, 32)) == "ACCEPT"
    assert exact.endpoint(0, 5, Fraction(1, 32)) == "REJECT"
    assert exact.endpoint(4, 0, Fraction(1, 32)) == "NOISE"


# Claims: C143
def test_c143_golden_mcnemar_cutoffs_table_a3() -> None:
    doc = golden.load()["mcnemar_cutoffs.json"]
    got = {r["m"]: (r["k"], Fraction(r["a"])) for r in doc["rows"]}
    assert got[5] == (5, Fraction(1, 32)) and got[9] == (8, Fraction(10, 512)) and got[15] == (12, Fraction(576, 32768))
    assert set(got) == {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 15}
    assert golden.check() == []


# Claims: C144
def test_c144_golden_certificates() -> None:
    cases = golden.load()["certificates.json"]["cases"]
    first = cases[0]
    assert (first["n"], first["b"], first["c"], first["t"]) == (20, 0, 6, 6)
    assert first["accept_impossible"] and abs(float(Fraction(first["p_acc_best"])) - 0.0577) < 5e-5
    assert {c["action"] for c in cases} >= {"ACCEPT", "REJECT", "NOISE"}
    for c in cases:
        assert exact.certificate(c["b"], c["c"], c["f"], A) == c["action"]


# Claims: C145
def test_c145_golden_futility_products() -> None:
    seqs = {s["name"]: s for s in golden.load()["futility.json"]["sequences"]}
    assert set(seqs) == {"all_ties", "all_repairs", "alternating"}
    for s in seqs.values():
        assert s["m1"] == "553/1000"
        assert emix.exact_value(s["xs"], s["m1"], -1) == Fraction(s["F"])
    assert seqs["all_ties"]["F_float"] > 1 > seqs["all_repairs"]["F_float"]


def _cert_vs_endpoint(n: int) -> None:
    for t in range(n + 1):
        f = n - t
        for b in range(t + 1):
            for c in range(t - b + 1):
                act = exact.certificate(b, c, f, A)
                if act is None:
                    continue
                for db in range(f + 1):
                    for dc in range(f - db + 1):
                        assert exact.endpoint(b + db, c + dc, A) == act, (n, b, c, f, db, dc)


# Claims: C107
def test_c107_certificates_equal_endpoint_exhaustive_n_le_14() -> None:
    """Order does not matter for the endpoint, so every complete stream from a prefix is one (db, dc) completion."""
    for n in range(1, 15):
        _cert_vs_endpoint(n)


# Claims: C107
def test_c107_batch_core_certificates_match_and_sampled_n200() -> None:
    rng = np.random.default_rng(7)
    core = Core("EXACT", 200, alpha=0.05)
    x = rng.choice([-1.0, 0.0, 1.0], p=[0.12, 0.7, 0.18], size=(3000, 200))
    res = run_batch(core, x)
    b, c = (x == 1).sum(axis=1), (x == -1).sum(axis=1)
    end = np.array([{"ACCEPT": ACCEPT, "REJECT": REJECT, "NOISE": NOISE}[exact.endpoint(int(i), int(j))]
                    for i, j in zip(b, c)])
    assert np.array_equal(res.code, end)
    assert (res.rows < 200).mean() > 0.3  # certificates stop early


# Claims: C107
def test_c107_cached_prefix_certificates_u0_u1() -> None:
    """Known parent scores on unread rows: parent 0 can only repair or tie, parent 1 only regress or tie."""
    n = 12
    for t in range(n + 1):
        for u0 in range(n - t + 1):
            for u1 in range(n - t - u0 + 1):
                f = n - t - u0 - u1
                for b in range(t + 1):
                    for c in range(t - b + 1):
                        act = exact.certificate(b, c, f, A, u0, u1)
                        if act is None:
                            continue
                        for db0 in range(u0 + 1):
                            for dc1 in range(u1 + 1):
                                for db in range(f + 1):
                                    for dc in range(f - db + 1):
                                        assert exact.endpoint(b + db0 + db, c + dc1 + dc, A) == act


def _exact_accept_prob(n: int, qp: float, qm: float, min_effect: float | None, alpha_f: float = 0.2) -> float:
    """Exact P(ACCEPT) of the whole EXACT procedure (certificates + futility) by dynamic programming over (b, c) at
    each t: F_t depends only on the counts, so the state is exact."""
    core = Core("EXACT", n, alpha=0.05, alpha_f=alpha_f, min_effect=min_effect)
    q0 = 1.0 - qp - qm
    prob = {(0, 0): 1.0}
    acc = 0.0
    for t in range(1, n + 1):
        nxt: dict[tuple[int, int], float] = {}
        for (b, c), p in prob.items():
            for db, dc, q in ((1, 0, qp), (0, 1, qm), (0, 0, q0)):
                if q > 0:
                    nxt[(b + db, c + dc)] = nxt.get((b + db, c + dc), 0.0) + p * q
        keys = list(nxt)
        if not keys:
            break
        st = core.init(len(keys))
        st["b"] = np.array([k[0] for k in keys], dtype=np.int64)
        st["c"] = np.array([k[1] for k in keys], dtype=np.int64)
        if core.futility:
            lw = emix.init((len(keys),))
            ties = np.array([t - k[0] - k[1] for k in keys])
            for val, cnt in ((1.0, st["b"]), (0.0, st["c"]), (0.5, ties)):
                lw = lw + cnt[:, None] * np.log1p(-emix.lams(core.m1, -1) * (val - core.m1))
            st["F"] = lw
        code, _ = core.decide(st, t)
        prob = {}
        for k, cd in zip(keys, code):
            if cd == ACCEPT:
                acc += nxt[k]
            elif cd == OPEN:
                prob[k] = nxt[k]
    return acc


# Claims: C108
@pytest.mark.parametrize("n", [10, 20, 30])
def test_c108_null_false_accept_exact_enumeration(n: int) -> None:
    for d in (0.05, 0.2, 0.5, 1.0):
        for delta in (0.0, -0.25 * d, -d):
            qp, qm = (d + delta) / 2, (d - delta) / 2
            for me in (None, 0.3):
                assert _exact_accept_prob(n, qp, qm, me) <= 0.05 + 1e-12, (n, d, delta, me)


# Claims: C108
def test_c108_null_simulation_n200() -> None:
    core = Core("EXACT", 200, min_effect=0.1)
    rng = np.random.default_rng(11)
    for d in (0.1, 0.5):
        x = (rng.random((20000, 200)) < d) * rng.choice([-1.0, 1.0], size=(20000, 200))
        rate = run_batch(core, x).rate(ACCEPT)
        assert rate <= 0.05 + 3 * math.sqrt(0.05 * 0.95 / 20000)


# Claims: C109
def test_c109_tiny_n_runtime_allowed_planner_refuses() -> None:
    for m in range(5):
        assert exact.k_alpha(m) == m + 1
    core = Core("EXACT", 4)
    res = run_batch(core, np.ones((5, 4)))
    assert (res.code != ACCEPT).all()
    from ams_gate.auto.planner import make_plan

    with pytest.raises(ValueError, match="n < 10"):
        make_plan("EXACT", max_pairs=9, d_hat=0.3)
    assert make_plan("EXACT", max_pairs=200, d_hat=0.3).horizon >= 10


# Claims: C111
def test_c111_futility_mixture_formula_and_bounds() -> None:
    assert emix.RHO == (0.05, 0.1, 0.2, 0.3, 0.45, 0.6, 0.8, 0.95)
    m1 = 0.553
    xs = [0.0, 1.0, 0.5, 1.0, 0.0, 0.0]
    lw = emix.init()
    for x in xs:
        lw = emix.update(lw, x, m1, -1)
    want = np.mean([np.prod([1 - (r / (1 - m1)) * (x - m1) for x in xs]) for r in emix.RHO])
    assert math.isclose(math.exp(float(emix.value(lw))), want, rel_tol=1e-12)
    assert emix.threshold(0.2) == math.log(5.0)
    # scores exactly at a bound: factors stay >= 1 - rho_k > 0
    lw = emix.update(emix.init(), 1.0, m1, -1)
    assert np.all(np.isfinite(lw))


# Claims: C113
def test_c113_supermartingale_exact_expectation_three_point() -> None:
    """E[1 - lam (x - m1)] = 1 - lam (E x - m1): equal to 1 at E[d] = min_effect, below 1 above it."""
    for d_rate, me in ((0.3, 0.1), (0.8, 0.4)):
        m1 = emix.null_mean(me, 1.0)
        for delta in (me, me + 0.05):
            qp, qm = (d_rate + delta) / 2, (d_rate - delta) / 2
            law = ((1.0, qp), (0.0, qm), (0.5, 1 - qp - qm))
            for lam in emix.lams(m1, -1):
                ef = sum(p * (1 - lam * (x - m1)) for x, p in law)
                assert ef <= 1 + 1e-12 and min(1 - lam * (x - m1) for x, _ in law) > 0
                if delta == me:
                    assert abs(ef - 1) < 1e-12


# Claims: C113
def test_c113_false_futile_at_min_effect() -> None:
    me = 0.12
    core = Core("EXACT", 200, min_effect=me, alpha_f=0.2)
    rng = np.random.default_rng(5)
    d = 0.4
    qp = (d + me) / 2
    u = rng.random((20000, 200))
    x = (u < qp).astype(float) - ((u >= qp) & (u < d)).astype(float)
    assert run_batch(core, x).rate(FUTILE) <= 0.2 + 3 * math.sqrt(0.16 / 20000)


# Claims: C114
def test_c114_all_tied_binary_futile_not_accept() -> None:
    core = Core("EXACT", 200, min_effect=0.1, alpha_f=0.2)
    res = run_batch(core, np.zeros((3, 200)))
    assert (res.code == FUTILE).all()
    m1 = emix.null_mean(0.1, 1.0)
    k = next(t for t in range(1, 201) if emix.exact_value(["1/2"] * t, Fraction(m1), -1) >= 5)
    assert (res.rows == k).all()


# Claims: C115
def test_c115_bet_fixed_formulas_precedence_curtailment() -> None:
    core = Core("BET-FIXED", 60, min_gain=0.1, r=1.0, min_effect=0.3)
    m0 = core.m0
    assert m0 == (0.1 + 1) / 2
    st = core.init(1)
    xs = [1.0, 1.0, 0.0, 1.0]
    for x in xs:
        core.observe(st, np.array([2 * x - 1]))
    want_a = np.mean([np.prod([1 + (r / m0) * (x - m0) for x in xs]) for r in emix.RHO])
    want_j = np.mean([np.prod([1 - (r / (1 - m0)) * (x - m0) for x in xs]) for r in emix.RHO])
    assert math.isclose(math.exp(float(emix.value(st["A"])[0])), want_a, rel_tol=1e-12)
    assert math.isclose(math.exp(float(emix.value(st["J"])[0])), want_j, rel_tol=1e-12)
    # curtailment never stops while x = 1 on every remaining case could still lift A to 1/alpha
    rng = np.random.default_rng(3)
    x = rng.choice([-1.0, 0.0, 1.0], size=(400, 60))
    res = run_batch(core, x)
    for i in np.flatnonzero((res.code == NOISE) & (res.rows < 60)):
        t = int(res.rows[i])
        full = np.concatenate([x[i, :t], np.ones(60 - t)])
        st2 = core.init(1)
        for v in full:
            core.observe(st2, np.array([v]))
        assert float(emix.value(st2["A"])[0]) < emix.threshold(0.05)


# Claims: C116
def test_c116_bet_fixed_null_skewed_u3() -> None:
    """d = 1/7 - Beta(0.5, 3): mean 0, strongly skewed; BET-FIXED keeps false ACCEPT <= alpha."""
    core = Core("BET-FIXED", 200, r=1.0)
    rng = np.random.default_rng(9)
    x = 1 / 7 - rng.beta(0.5, 3.0, size=(20000, 200))
    assert run_batch(core, x).rate(ACCEPT) <= 0.05 + 3 * math.sqrt(0.0475 / 20000)


# Claims: C110
def test_c110_per_completed_case_updates_and_rescale() -> None:
    core = Core("BET-FIXED", 20, n_seeds=2, r=2.0, min_effect=0.5)
    st = core.init(1)
    core.observe(st, np.array([0.5]))
    assert st["cases"] == 1
    assert emix.rescale(0.5, 2.0) == (0.5 + 2.0) / 4.0
    from ams_gate.auto.engine import Gate
    from ams_gate.contracts import EvalRecord, Row

    sched = [Row(f"c{i}", s) for i in range(10) for s in (1, 2)]
    g = Gate(core, schedule=sched, bounds=(0.0, 2.0))
    from ams_gate.auto.engine import GateMeta

    g.meta = GateMeta(outcome="bounded")
    g.step([EvalRecord("parent", "c0", 1, "confirm", 0.0), EvalRecord("child", "c0", 1, "confirm", 1.0)])
    assert g.st["cases"] == 0  # one seed of two: the case is not complete, nothing updates
    g.step([EvalRecord("parent", "c0", 2, "confirm", 0.0), EvalRecord("child", "c0", 2, "confirm", 2.0)])
    assert g.st["cases"] == 1


# Claims: C112
def test_c112_parameter_validation() -> None:
    for kw in ({"min_effect": 0.0}, {"min_effect": 1.0}, {"min_gain": -1.0}, {"min_gain": 1.0, "min_effect": 1.5},
               {"alpha_f": 0.5}, {"alpha_f": 0.0}):
        with pytest.raises(ValueError):
            Core("BET-FIXED", 50, r=1.0, **kw)
    with pytest.raises(ValueError):
        Core("T", 50, min_gain=0.2, min_effect=0.1)
