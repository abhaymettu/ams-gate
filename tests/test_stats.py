"""Tests for ams_gate.stats: Student-t quantile, Monte Carlo smoke for the gate (N0, K1), G-study and D-study.
Locked claim IDs are named in each test name."""

from __future__ import annotations

import math

import numpy as np
import pytest

from ams_gate.contracts import EvalRecord, VarianceComponents
from ams_gate.gate import gate
from ams_gate.stats import dstudy_se, fixed_power, g_coefficient, gstudy, norm_cdf, norm_ppf, plan, t_cdf, t_ppf
from ams_gate.stats.gstudy import choose_design

# Tabulated Student-t quantiles (Abramowitz and Stegun 26.7; any standard t table), 6 decimals.
T_TABLE = {
    (5, 0.95): 2.015048,
    (5, 0.975): 2.570582,
    (19, 0.95): 1.729133,
    (19, 0.975): 2.093024,
    (99, 0.95): 1.660391,
    (99, 0.975): 1.984217,
    (1, 0.95): 6.313752,
    (2, 0.999): 22.327125,
}


@pytest.mark.parametrize(("df", "p"), sorted(T_TABLE))
def test_c51_c33_t_quantile_matches_table(df, p):
    # Claims: C51, C33
    q = t_ppf(p, df)
    assert q == pytest.approx(T_TABLE[(df, p)], abs=2e-6)
    assert t_cdf(q, df) == pytest.approx(p, abs=1e-12)
    assert t_ppf(1 - p, df) == pytest.approx(-q, abs=1e-12)


def test_t_quantile_tends_to_normal():
    assert t_ppf(0.95, 1e7) == pytest.approx(norm_ppf(0.95), abs=1e-6)
    assert t_ppf(0.5, 7) == 0.0


def _records(parent: np.ndarray, child: np.ndarray, seed: int = 1) -> list[EvalRecord]:
    out = []
    for i, (p, c) in enumerate(zip(parent, child)):
        out.append(EvalRecord("parent", f"q{i}", seed, "confirm", float(p)))
        out.append(EvalRecord("child", f"q{i}", seed, "confirm", float(c)))
    return out


N_PAIRS = 200


def _mc_bound(p: float, sims: int) -> float:
    return 3 * math.sqrt(p * (1 - p) / sims)


@pytest.mark.parametrize("mode", ["sequential", "fixed"])
@pytest.mark.parametrize("kind", ["normal", "bernoulli"])
def test_n0_c15_c16_c17_c18_null_false_accept_within_alpha(mode, kind):
    # Claims: C15, C16, C17, C18
    alpha, sims = 0.05, 600
    rng = np.random.default_rng(7 + (mode == "fixed") + 2 * (kind == "bernoulli"))
    accepts = 0
    for _ in range(sims):
        if kind == "normal":
            base = rng.normal(size=N_PAIRS)
            p, c = base + rng.normal(size=N_PAIRS), base + rng.normal(size=N_PAIRS)
        else:
            p, c = (rng.random(N_PAIRS) < 0.3).astype(float), (rng.random(N_PAIRS) < 0.3).astype(float)
        accepts += gate(records=_records(p, c), mode=mode, alpha=alpha, max_pairs=N_PAIRS).verdict == "ACCEPT"
    assert accepts / sims <= alpha + _mc_bound(alpha, sims), accepts / sims


@pytest.mark.parametrize("k", [0, 1, 2, 3, 4])
def test_k1_c52_fixed_power_matches_analytic(k):
    # Claims: C52
    """Planted gain k SE (per-pair sd 1, n 200): empirical P(ACCEPT) within 3 MC SE of 1 - Phi(z_{1-a} - k)."""
    alpha, sims = 0.05, 800
    rng = np.random.default_rng(100 + k)
    delta = k / math.sqrt(N_PAIRS)
    accepts = 0
    for _ in range(sims):
        c = rng.normal(delta, 1.0, size=N_PAIRS)
        accepts += (
            gate(records=_records(np.zeros(N_PAIRS), c), mode="fixed", alpha=alpha, max_pairs=N_PAIRS).verdict
            == "ACCEPT"
        )
    want = fixed_power(delta, 1 / math.sqrt(N_PAIRS), alpha)
    assert want == pytest.approx(1 - norm_cdf(norm_ppf(1 - alpha) - k), abs=1e-12)
    assert abs(accepts / sims - want) <= _mc_bound(want, sims), (accepts / sims, want)


def test_c52_fixed_power_uses_min_gain():
    # Claims: C52
    assert fixed_power(0.3, 0.1, 0.05, min_gain=0.1) == pytest.approx(1 - norm_cdf(norm_ppf(0.95) - 2.0))


def test_k1_c50_sequential_stops_early_at_4_se():
    # Claims: C50
    sims = 200
    rng = np.random.default_rng(404)
    delta = 4 / math.sqrt(N_PAIRS)
    ns, accepts = [], 0
    for _ in range(sims):
        v = gate(records=_records(np.zeros(N_PAIRS), rng.normal(delta, 1.0, size=N_PAIRS)), max_pairs=N_PAIRS, mode="sequential")
        ns.append(v.n)
        accepts += v.verdict == "ACCEPT"
    assert np.mean(ns) < 0.9 * N_PAIRS, np.mean(ns)
    assert accepts / sims > 0.5


def test_c59_gstudy_recovers_components():
    # Claims: C59
    """Large simulated p x (s:c): every clipped component within 15% of the planted value."""
    truth = {"p": 0.04, "c": 0.09, "s_c": 0.01, "pc": 0.02, "ps_c_e": 0.05}
    n_p, n_c, n_s = 800, 800, 3
    rng = np.random.default_rng(2026)
    x = (
        rng.normal(0, math.sqrt(truth["p"]), (n_p, 1, 1))
        + rng.normal(0, math.sqrt(truth["c"]), (1, n_c, 1))
        + rng.normal(0, math.sqrt(truth["s_c"]), (1, n_c, n_s))
        + rng.normal(0, math.sqrt(truth["pc"]), (n_p, n_c, 1))
        + rng.normal(0, math.sqrt(truth["ps_c_e"]), (n_p, n_c, n_s))
    )
    vc = gstudy(x)
    for name, want in truth.items():
        assert getattr(vc, name) == pytest.approx(want, rel=0.15), name
        assert vc.raw[name] == getattr(vc, name)  # all positive here: raw equals clipped


def test_c59_gstudy_reports_raw_negatives_and_clips():
    # Claims: C59
    # Candidates identical on every cell except noise: MS_p < MS_pc happens; raw p negative, clipped to 0.
    rng = np.random.default_rng(5)
    x = rng.normal(0, 1, (2, 6, 2))
    x[1] = x[0] + rng.normal(0, 0.01, (6, 2))
    x[1] -= x[1].mean() - x[0].mean()  # equal candidate means: SS_p = 0
    vc = gstudy(x)
    assert vc.raw["p"] < 0 and vc.p == 0.0


def test_c60_dstudy_se_and_g_hand_worked():
    # Claims: C60
    vc = VarianceComponents(p=0.01, c=0.3, s_c=0.2, pc=0.02, ps_c_e=0.06)
    # SE^2 = 2 (0.02 / 10 + 0.06 / 30) = 0.008; c and s:c do not enter
    assert dstudy_se(vc, 10, 3) == pytest.approx(math.sqrt(0.008), rel=1e-12)
    # G = 0.01 / (0.01 + 0.002 + 0.002)
    assert g_coefficient(vc, 10, 3) == pytest.approx(0.01 / 0.014, rel=1e-12)


def test_c61_dstudy_choice_hand_worked():
    # Claims: C61
    """min_effect 0.05, alpha 0.05, power 0.8: target SE = 0.05 / (1.644854 + 0.841621) = 0.0201088, target^2 =
    4.043634e-4. n_c >= 2 (pc + e / n_s) / target^2 with pc 0.02, e 0.06: n_s 1 -> 395.68 -> 396 (792 evals);
    n_s 2 -> 247.30 -> 248 (992); n_s 3 -> 197.84 -> 198 (1188); n_s 5 -> 158.27 -> 159 (1590). Pick (396, 1)."""
    vc = VarianceComponents(p=0.01, c=0.0, s_c=0.0, pc=0.02, ps_c_e=0.06)
    assert choose_design(vc, 0.05, 0.05, 0.8) == (396, 1)
    target = 0.05 / (norm_ppf(0.95) + norm_ppf(0.8))
    assert dstudy_se(vc, 396, 1) <= target < dstudy_se(vc, 395, 1)
    # Tie: pc 0, e 0.0007 -> 2 e / target^2 = 3.462: n_s 1 -> 4 cases (8 evals), n_s 2 -> 2 cases (8 evals),
    # n_s 3 -> 2 (12), n_s 5 -> 1 (10). The 8-eval tie goes to fewer seeds.
    tie = VarianceComponents(p=0.0, c=0.0, s_c=0.0, pc=0.0, ps_c_e=0.0007)
    assert choose_design(tie, 0.05, 0.05, 0.8) == (4, 1)
    # z_{1-alpha}, one-sided: a two-sided z would need more cases
    assert choose_design(vc, 0.05, 0.025, 0.8)[0] > 396


def _pilot(n_p=3, n_c=6, n_s=2, seed=1):
    rng = np.random.default_rng(seed)
    return [
        EvalRecord(f"p{p}", f"c{c}", 10 * c + s, "pilot", float(rng.normal()))
        for p in range(n_p)
        for c in range(n_c)
        for s in range(n_s)
    ]


def test_c58_plan_requires_balanced_multi_candidate_pilot():
    # Claims: C58
    recs = _pilot()
    pl = plan(recs, min_effect=0.5)
    assert (pl.n_candidates, pl.n_cases_pilot, pl.n_seeds_pilot) == (3, 6, 2)
    assert pl.max_pairs == pl.n_cases * pl.n_seeds and pl.n_seeds in (1, 2, 3, 5)
    assert pl.expected_se == pytest.approx(dstudy_se(pl.components, pl.n_cases, pl.n_seeds))
    with pytest.raises(ValueError):
        plan(recs[:-1], min_effect=0.5)  # missing cell
    with pytest.raises(ValueError):
        plan([r for r in recs if r.candidate == "p0"], min_effect=0.5)  # one candidate
    with pytest.raises(ValueError):
        plan(recs + recs[:1], min_effect=0.5)  # duplicate cell
    with pytest.raises(ValueError):
        plan([r for r in recs if not (r.case == "c0" and r.seed == 1)], min_effect=0.5)  # case c0 has fewer seeds
    with pytest.raises(ValueError):
        plan(_pilot(n_s=1), min_effect=0.5)  # s:c not separable from the residual
    for bad in ({"min_effect": 0.0}, {"min_effect": 0.1, "alpha": 0.5}, {"min_effect": 0.1, "power": 0.01}):
        with pytest.raises(ValueError):
            plan(recs, **bad)


def test_c37_cli_plan(tmp_path):
    # Claims: C37
    import json
    import subprocess
    import sys

    f = tmp_path / "pilot.jsonl"
    f.write_text("".join(json.dumps(r.__dict__) + "\n" for r in _pilot()), encoding="utf-8")
    cmd = [sys.executable, "-m", "ams_gate.cli", "plan", "--pilot", str(f), "--min-effect", "0.5"]
    p = subprocess.run([*cmd, "--alpha", "0.1", "--power", "0.9"], capture_output=True, text=True, check=False)
    assert p.returncode == 0, p.stderr
    want = plan(_pilot(), min_effect=0.5, alpha=0.1, power=0.9).to_dict()
    assert json.loads(p.stdout) == want  # JSON floats round-trip exactly
    bad = subprocess.run(cmd[:-2], capture_output=True, text=True, check=False)  # --min-effect missing
    assert bad.returncode == 2
    short = tmp_path / "short.jsonl"
    short.write_text(f.read_text(encoding="utf-8").split("\n", 1)[1], encoding="utf-8")
    p2 = subprocess.run(cmd[:5] + [str(short), "--min-effect", "0.5"], capture_output=True, text=True, check=False)
    assert p2.returncode == 2 and "unbalanced" in p2.stderr



def test_c46_clustered_se_rounding_floor():
    # Claims: C46, C148, C93. Below 64 eps max|d| the float SE is rounding residue and reads 0 (tied pairs); above it the
    # value is the CR1 formula itself.
    from ams_gate.stats.core import clustered_se

    assert clustered_se(np.full(50, 0.1), np.arange(50)) == 0.0
    d = np.array([0.1, 0.3, 0.3, 0.1, 0.7, -0.3])
    assert clustered_se(d, np.array([0, 0, 1, 1, 2, 2])) == 0.0  # equal case means: the formula is 0
    idx = np.array([0, 0, 1, 2, 1, 2])  # case means 0.2, 0.5, -0.1
    sums = np.bincount(idx, weights=d - d.mean())
    want = math.sqrt(float(np.dot(sums, sums)) * 3 / 2) / 6
    assert want > 64 * np.finfo(float).eps * 0.7 and clustered_se(d, idx) == pytest.approx(want, rel=1e-12)
