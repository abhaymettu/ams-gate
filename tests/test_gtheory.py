"""Generic G-study and D-study engine (DESIGN-V02 10). Claims C133 to C137 and C146 (groups H1 to H4)."""

from __future__ import annotations

import importlib
import itertools
import json
import math
from pathlib import Path

import numpy as np
import pytest

from ams_gate.stats import gtheory as gt

GOLDEN = Path(__file__).resolve().parent.parent / "ams_gate" / "golden" / "v02" / "gstudy_pxsc.json"
gstudy_v01 = importlib.import_module("ams_gate.stats.gstudy")


def simulate(design: gt.Design, sizes: dict[str, int], comps: dict[str, float], rng) -> np.ndarray:
    """A balanced cube with one independent normal effect per component level."""
    x = np.zeros([sizes[f] for f in design.facets])
    for name, s in design.facet_sets().items():
        shape = [sizes[f] if f in s else 1 for f in design.facets]
        x = x + rng.normal(0.0, math.sqrt(comps.get(name, 0.0)), shape)
    return x


# ------------------------------------------------------------------ H1: v0.1 golden


# Claims: C146, C133
def test_c146_c133_golden_pxsc_reproduced_to_1e12() -> None:
    doc = json.loads(GOLDEN.read_text(encoding="utf-8"))
    x = np.array(doc["x"])
    assert list(x.shape) == doc["shape"] == [5, 40, 2] and doc["seed"] == 203
    vc = gt.to_variance_components(gt.gstudy(x))
    for k, v in doc["components_raw"].items():
        assert abs(vc.raw[k] - v) <= 1e-12, k
    for k, v in doc["components"].items():
        assert abs(getattr(vc, k) - v) <= 1e-12, k


# Claims: C146
def test_c146_golden_cube_is_the_v01_k1_pilot() -> None:
    from bench import k1

    doc = json.loads(GOLDEN.read_text(encoding="utf-8"))
    x, _, _ = gstudy_v01._cube(k1.pilot_records())
    assert np.array_equal(x, np.array(doc["x"]))
    assert gstudy_v01.gstudy(x).raw == doc["components_raw"]


# Claims: C133
@pytest.mark.parametrize("seed", range(5))
def test_c133_generic_equals_v01_closed_form_on_random_cubes(seed: int) -> None:
    rng = np.random.default_rng([4100, seed])
    x = rng.normal(size=(int(rng.integers(2, 7)), int(rng.integers(2, 30)), int(rng.integers(2, 5))))
    want = gstudy_v01.gstudy(x).raw
    got = gt.to_variance_components(gt.gstudy(x)).raw
    for k in want:
        assert abs(got[k] - want[k]) <= 1e-12, k


# ------------------------------------------------------------------ H2: hand-derived EMS on 3 declared designs


# Claims: C133
def test_c133_h2_p_x_i_hand_ems_and_estimates() -> None:
    d = gt.Design(("p", "i"))
    n_p, n_i = 6, 9
    assert gt.ems_table(d, {"p": n_p, "i": n_i}) == {
        "p": {"p": n_i, "pi,e": 1},
        "i": {"i": n_p, "pi,e": 1},
        "pi,e": {"pi,e": 1},
    }
    x = np.random.default_rng(1).normal(size=(n_p, n_i))
    m, mp, mi = x.mean(), x.mean(1), x.mean(0)
    ms_p = n_i * np.sum((mp - m) ** 2) / (n_p - 1)
    ms_i = n_p * np.sum((mi - m) ** 2) / (n_i - 1)
    ms_e = np.sum((x - mp[:, None] - mi[None, :] + m) ** 2) / ((n_p - 1) * (n_i - 1))
    g = gt.gstudy(x, d)
    assert g.ms == pytest.approx({"p": ms_p, "i": ms_i, "pi,e": ms_e}, abs=1e-12)
    assert g.raw == pytest.approx({"p": (ms_p - ms_e) / n_i, "i": (ms_i - ms_e) / n_p, "pi,e": ms_e}, abs=1e-12)


# Claims: C133
def test_c133_h2_p_x_sc_hand_ems() -> None:
    n_p, n_c, n_s = 5, 7, 3
    assert gt.ems_table(gt.PXSC, {"p": n_p, "c": n_c, "s": n_s}) == {
        "p": {"p": n_c * n_s, "pc": n_s, "ps:c,e": 1},
        "c": {"c": n_p * n_s, "s:c": n_p, "pc": n_s, "ps:c,e": 1},
        "s:c": {"s:c": n_p, "ps:c,e": 1},
        "pc": {"pc": n_s, "ps:c,e": 1},
        "ps:c,e": {"ps:c,e": 1},
    }
    g = gt.gstudy(np.random.default_rng(2).normal(size=(n_p, n_c, n_s)))
    assert g.df == {"p": n_p - 1, "c": n_c - 1, "pc": (n_p - 1) * (n_c - 1), "s:c": n_c * (n_s - 1),
                    "ps:c,e": (n_p - 1) * n_c * (n_s - 1)}


def _hand_pjsc(n_p: int, n_j: int, n_c: int, n_s: int) -> dict[str, dict[str, int]]:
    """Brennan (2001) EMS for p x j x (s:c), written out by hand."""
    return {
        "p": {"p": n_j * n_c * n_s, "pj": n_c * n_s, "pc": n_j * n_s, "pjc": n_s, "ps:c": n_j, "pjs:c,e": 1},
        "j": {"j": n_p * n_c * n_s, "pj": n_c * n_s, "jc": n_p * n_s, "pjc": n_s, "js:c": n_p, "pjs:c,e": 1},
        "c": {"c": n_p * n_j * n_s, "s:c": n_p * n_j, "pc": n_j * n_s, "jc": n_p * n_s, "pjc": n_s, "ps:c": n_j,
              "js:c": n_p, "pjs:c,e": 1},
        "s:c": {"s:c": n_p * n_j, "ps:c": n_j, "js:c": n_p, "pjs:c,e": 1},
        "pj": {"pj": n_c * n_s, "pjc": n_s, "pjs:c,e": 1},
        "pc": {"pc": n_j * n_s, "pjc": n_s, "ps:c": n_j, "pjs:c,e": 1},
        "jc": {"jc": n_p * n_s, "pjc": n_s, "js:c": n_p, "pjs:c,e": 1},
        "pjc": {"pjc": n_s, "pjs:c,e": 1},
        "ps:c": {"ps:c": n_j, "pjs:c,e": 1},
        "js:c": {"js:c": n_p, "pjs:c,e": 1},
        "pjs:c,e": {"pjs:c,e": 1},
    }


# Claims: C133
def test_c133_h2_p_x_j_x_sc_hand_ems_and_solution() -> None:
    sizes = {"p": 4, "j": 3, "c": 6, "s": 2}
    hand = _hand_pjsc(*sizes.values())
    assert gt.ems_table(gt.PXJXSC, sizes) == hand
    g = gt.gstudy(np.random.default_rng(3).normal(size=tuple(sizes.values())), gt.PXJXSC)
    names = list(hand)
    a = np.array([[hand[r].get(c, 0) for c in names] for r in names], dtype=float)
    sol = np.linalg.solve(a, np.array([g.ms[r] for r in names]))
    assert dict(zip(names, sol)) == pytest.approx(g.raw, abs=1e-12)


# Claims: C133
def test_c133_raw_kept_negatives_clipped_and_flagged() -> None:
    # A cube with no case effect at all: c and s:c estimates scatter around 0, some seeds go negative.
    cubes = (gt.gstudy(np.random.default_rng([7, seed]).normal(size=(3, 5, 2))) for seed in range(50))
    g = next(c for c in cubes if c.negative)
    for k in g.negative:
        assert g.raw[k] < 0 and g.components[k] == 0.0
    for k in set(g.raw) - set(g.negative):
        assert g.components[k] == g.raw[k] >= 0


# Claims: C133
def test_c133_unbiased_on_p_x_j_x_sc() -> None:
    truth = {"p": 0.02, "j": 0.05, "c": 0.4, "s:c": 0.05, "pj": 0.01, "pc": 0.08, "jc": 0.03, "ps:c": 0.1,
             "pjc": 0.02, "js:c": 0.0, "pjs:c,e": 0.3}
    sizes = {"p": 5, "j": 3, "c": 30, "s": 2}
    reps = np.array([[gt.gstudy(simulate(gt.PXJXSC, sizes, truth, np.random.default_rng([8, r])), gt.PXJXSC).raw[k]
                      for k in truth] for r in range(300)])
    mean, se = reps.mean(0), reps.std(0, ddof=1) / math.sqrt(len(reps))
    for i, k in enumerate(truth):
        assert abs(mean[i] - truth[k]) <= 4 * se[i], k


# Claims: C133
def test_c133_rejects_bad_designs() -> None:
    with pytest.raises(ValueError, match="object of measurement"):
        gt.Design(("c", "p"))
    with pytest.raises(ValueError, match="bad nesting"):
        gt.Design(("p", "c"), {"s": ("c",)})
    with pytest.raises(ValueError, match="degrees of freedom"):
        gt.gstudy(np.zeros((3, 4, 1)) + np.arange(12).reshape(1, 4, 3)[:, :, :1])


# ------------------------------------------------------------------ D-study (10.2)


# Claims: C134
@pytest.mark.parametrize("n_c,n_s", [(10, 1), (40, 2), (135, 1), (7, 5)])
def test_c134_dstudy_matches_v01_design_3_3(n_c: int, n_s: int) -> None:
    doc = json.loads(GOLDEN.read_text(encoding="utf-8"))
    vc = gt.to_variance_components(gt.gstudy(np.array(doc["x"])))
    d = gt.dstudy(vc, {"c": n_c, "s": n_s})
    assert d.se_gain == pytest.approx(gstudy_v01.dstudy_se(vc, n_c, n_s), abs=1e-15)
    assert d.g == pytest.approx(gstudy_v01.g_coefficient(vc, n_c, n_s), abs=1e-15)
    assert d.sigma2_delta == pytest.approx(vc.pc / n_c + vc.ps_c_e / (n_c * n_s), abs=1e-15)
    assert d.sigma2_Delta == pytest.approx(d.sigma2_delta + vc.c / n_c + vc.s_c / (n_c * n_s), abs=1e-15)
    assert d.phi == pytest.approx(vc.p / (vc.p + d.sigma2_Delta), abs=1e-15)
    assert d.se_gain ** 2 == pytest.approx(2 * d.sigma2_delta, abs=1e-15)


# Claims: C134
def test_c134_dstudy_judge_facet_terms() -> None:
    comps = {"p": 0.02, "j": 0.05, "c": 0.4, "s:c": 0.05, "pj": 0.01, "pc": 0.08, "jc": 0.03, "ps:c": 0.1,
             "pjc": 0.02, "js:c": 0.04, "pjs:c,e": 0.3}
    nj, nc, ns = 3, 20, 2
    d = gt.dstudy(comps, {"j": nj, "c": nc, "s": ns}, gt.PXJXSC)
    rel = 0.01 / nj + 0.08 / nc + 0.1 / (nc * ns) + 0.02 / (nj * nc) + 0.3 / (nj * nc * ns)
    absolute = rel + 0.05 / nj + 0.4 / nc + 0.05 / (nc * ns) + 0.03 / (nj * nc) + 0.04 / (nj * nc * ns)
    assert d.sigma2_delta == pytest.approx(rel, abs=1e-15)
    assert d.sigma2_Delta == pytest.approx(absolute, abs=1e-15)
    assert d.g == pytest.approx(0.02 / (0.02 + rel)) and d.phi == pytest.approx(0.02 / (0.02 + absolute))


# ------------------------------------------------------------------ strata (10.3)


STRATA = {f"h{i}": {"p": 0.02, "c": 0.5, "s:c": 0.05, "pc": pc, "ps:c,e": 0.4}
          for i, pc in enumerate((0.02, 0.05, 0.10, 0.40), 1)}


# Claims: C135
def test_c135_composite_se_formula() -> None:
    w = {"h1": 0.1, "h2": 0.2, "h3": 0.3, "h4": 0.4}
    n = {"h1": 11, "h2": 23, "h3": 7, "h4": 50}
    want = sum(w[h] ** 2 * 2 * (STRATA[h]["pc"] / n[h] + 0.4 / (n[h] * 3)) for h in STRATA)
    assert gt.composite_se(STRATA, w, n, 3) == pytest.approx(math.sqrt(want), abs=1e-15)
    one = {"h1": STRATA["h1"]}
    assert gt.composite_se(one, {"h1": 1.0}, {"h1": 40}, 2) == pytest.approx(
        gt.dstudy(STRATA["h1"], {"c": 40, "s": 2}).se_gain, abs=1e-15)


# Claims: C135
def test_c135_default_weights_proportional_to_pools() -> None:
    assert gt.default_weights({"a": 30, "b": 10}) == {"a": 0.75, "b": 0.25}


# Claims: C135
def test_c135_stratum_gains_raw_and_shrunk() -> None:
    from ams_gate.stats.core import kelley_shrink, prior_from

    gains = {"a": 0.10, "b": -0.04, "c": 0.02}
    ses = {"a": 0.03, "b": 0.03, "c": 0.05}
    w = {"a": 0.5, "b": 0.25, "c": 0.25}
    out = gt.stratum_gains(gains, ses, w)
    _, tau2 = prior_from(list(gains.values()), list(ses.values()))
    mu0 = sum(w[h] * gains[h] for h in gains)
    assert out["prior"] == pytest.approx({"mu0": mu0, "tau2": tau2})
    for h, g in gains.items():
        rel, shrunk = kelley_shrink(g, ses[h], mu0, tau2)
        assert out["strata"][h]["gain"] == g and out["strata"][h]["se"] == ses[h]
        assert out["strata"][h]["shrunk"] == pytest.approx(shrunk) and out["strata"][h]["reliability"] == rel
    assert out["composite"]["gain"] == pytest.approx(mu0)
    assert out["composite"]["se"] == pytest.approx(math.sqrt(sum(w[h] ** 2 * ses[h] ** 2 for h in gains)))
    json.dumps(out, allow_nan=False)  # standard JSON for the verdict


# ------------------------------------------------------------------ allocation (10.4, H3)


# Claims: C136
def test_c136_lagrange_formula_uncapped() -> None:
    a = gt.allocate(STRATA, 0.03, seed_grid=(2,))
    w = 0.25
    s = {h: math.sqrt(2 * (c["pc"] + 0.4 / 2)) for h, c in STRATA.items()}
    lam = sum(w * s[h] * math.sqrt(2) for h in s) / 0.03 ** 2
    assert a.n_cases == {h: max(2, math.ceil(w * s[h] / math.sqrt(2) * lam - 1e-9)) for h in s}
    assert a.se <= 0.03 and a.n_seeds == 2 and a.cost == sum(a.n_cases.values()) * 2 * 2


# Claims: C136
def test_c136_searches_seed_grid_cheapest_ties_to_fewer() -> None:
    a = gt.allocate(STRATA, 0.03)
    costs = {}
    for n_s in gt.SEED_GRID:
        b = gt.allocate(STRATA, 0.03, seed_grid=(n_s,))
        costs[n_s] = b.cost
    assert a.cost == min(costs.values()) and a.n_seeds == min(k for k, v in costs.items() if v == a.cost)
    flat = {"h": {"p": 0, "c": 0, "s:c": 0, "pc": 0.0, "ps:c,e": 0.0}}
    assert gt.allocate(flat, 0.01).n_seeds == 1  # every n_s costs the same at the floor of 2 cases


# Claims: C136
def test_c136_floor_two_cap_at_pool_and_infeasible_names_smallest_se() -> None:
    tiny = dict(STRATA, h1={"p": 0, "c": 0, "s:c": 0, "pc": 0.0, "ps:c,e": 1e-9})
    assert gt.allocate(tiny, 0.03).n_cases["h1"] == 2
    pools = {"h1": 200, "h2": 200, "h3": 200, "h4": 100}
    a = gt.allocate(STRATA, 0.03, pools=pools, weights={h: 0.25 for h in STRATA})
    assert all(a.n_cases[h] <= pools[h] for h in pools) and a.se <= 0.03
    free = gt.allocate(STRATA, 0.03, seed_grid=(a.n_seeds,))
    assert free.n_cases["h4"] > 100 == a.n_cases["h4"]  # h4 wants more than its pool; the rest absorb it
    small = {h: 20 for h in STRATA}
    best = min(gt.composite_se(STRATA, {h: 0.25 for h in STRATA}, small, n_s) for n_s in gt.SEED_GRID)
    with pytest.raises(ValueError, match=f"smallest achievable SE is {best:.6g}"):
        gt.allocate(STRATA, 0.03, pools=small)


# Claims: C136
@pytest.mark.parametrize("seed", range(40))
def test_c136_h3_cost_at_most_proportional_at_equal_se(seed: int) -> None:
    rng = np.random.default_rng([4300, seed])
    k = int(rng.integers(2, 6))
    strata = {f"h{i}": {"p": 0.0, "c": 0.0, "s:c": 0.0, "pc": float(rng.uniform(0.005, 0.5)),
                        "ps:c,e": float(rng.uniform(0.05, 1.0))} for i in range(k)}
    raw_w = rng.uniform(0.2, 1, k)
    w = {h: float(v / raw_w.sum()) for h, v in zip(strata, raw_w)}
    kappa = {h: float(rng.choice([1.0, 2.0, 3.5])) for h in strata}
    target = float(rng.uniform(0.01, 0.05))
    a = gt.allocate(strata, target, weights=w, kappa=kappa)
    prop = gt.proportional_allocation(strata, a.se, a.n_seeds, weights=w, kappa=kappa)
    assert prop.se <= a.se * (1 + 1e-12)
    assert a.cost <= prop.cost
    # Continuous Lagrange cost never exceeds continuous proportional cost at the same SE (Cauchy-Schwarz).
    n_s = a.n_seeds
    s2 = {h: 2 * (c["pc"] + c["ps:c,e"] / n_s) for h, c in strata.items()}
    opt = sum(w[h] * math.sqrt(s2[h] * kappa[h]) for h in strata) ** 2 / target ** 2 * n_s
    pro = sum(w[h] * s2[h] for h in strata) * sum(w[h] * kappa[h] for h in strata) / target ** 2 * n_s
    assert opt <= pro * (1 + 1e-12)


# Claims: C136
def test_c136_lagrange_beats_every_integer_allocation_near_it() -> None:
    strata = {"a": STRATA["h1"], "b": STRATA["h4"]}
    a = gt.allocate(strata, 0.05, seed_grid=(1,), kappa={"a": 1.0, "b": 3.0})
    w = {"a": 0.5, "b": 0.5}
    for na, nb in itertools.product(range(2, 200), range(2, 200)):
        if gt.composite_se(strata, w, {"a": na, "b": nb}, 1) <= 0.05:
            assert na * 1.0 + nb * 3.0 >= a.cost - 4.0  # within the rounding slack of one case per stratum


# ------------------------------------------------------------------ held-out check (10.5, H4)


# Claims: C137
def test_c137_ratio_uses_realized_cases_and_rows_not_horizon() -> None:
    plan = {"p": 0.02, "c": 0.5, "s:c": 0.05, "pc": 0.1, "ps:c,e": 0.4}
    se_104 = math.sqrt(2 * (0.1 / 52 + 0.4 / 104))
    assert gt.realized_over_planned(se_104, plan, 52, 104) == pytest.approx(1.0)
    se_200 = gt.planned_se(plan, 100, 200)
    assert se_104 / se_200 > 1.3  # what a horizon denominator would report for a calibrated futility stop
    from ams_gate.contracts import VarianceComponents

    vc = VarianceComponents(p=0.02, c=0.5, s_c=0.05, pc=0.1, ps_c_e=0.4)
    assert gt.realized_over_planned(se_104, vc, 52, 104) == pytest.approx(1.0)


# Claims: C137
def test_c137_h4_flag_fires_above_1_2_on_last_10_only() -> None:
    assert not gt.heldout_flag([])
    assert not gt.heldout_flag([1.2] * 10)
    assert gt.heldout_flag([1.21] * 10)
    assert not gt.heldout_flag([2.0] * 20 + [1.0] * 10)  # only the last 10 count
    assert gt.heldout_flag([1.0] * 4 + [1.3] * 6)
    assert not gt.heldout_flag([1.0] * 5 + [1.3] * 5)  # median of 10 is 1.15
