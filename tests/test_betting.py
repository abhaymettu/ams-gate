"""Unit and Monte Carlo tests for mode="betting" (DESIGN 2.5b, S4b) and plan(..., max_cases=N) (DESIGN 3.3).
Locked claim IDs are named in each test name.
"""

from __future__ import annotations

import inspect
import json
import math
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from ams_gate import gate, plan
from ams_gate.cli import RUN_EXIT
from ams_gate.contracts import EvalRecord, VarianceComponents
from ams_gate.stats.betting import BettingCS, betting_cs, betting_cs_path
from ams_gate.stats.bounds import BOUNDS, FIXED_HORIZON, NEEDS_BOUNDS, betting
from ams_gate.stats.core import clustered_se, norm_ppf
from ams_gate.stats.gstudy import choose_design, dstudy_se


def _reference_betting_cs(
    x: list[float],
    alpha: float,
    *,
    looks: set[int] | None = None,
    c: float = 0.5,
    g: int = 1000,
) -> tuple[float, float]:
    """Independent scalar reference directly implementing DESIGN 2.5b / WSR (2024) Theorem 3 + Eq. (26).

    Intersects {m : M_t(m) < 1 / (2 alpha)} at each t in `looks` (defaults to {len(x)} for a single look).
    """
    if looks is None:
        looks = {len(x)}
    grid = [j / g for j in range(g + 1)]
    thresh = 1.0 / (2.0 * alpha)
    kp = [1.0] * (g + 1)
    km = [1.0] * (g + 1)
    alive = [True] * (g + 1)
    sum_x = 0.0
    sum_sq = 0.0
    sigma2_prev = 0.25
    lo, hi = 0.0, 1.0
    for i, xi in enumerate(x, start=1):
        lt_i = math.sqrt(2.0 * math.log(1.0 / alpha) / (sigma2_prev * i * math.log(i + 1.0)))
        sum_x += xi
        mu_i = (0.5 + sum_x) / (i + 1.0)
        sum_sq += (xi - mu_i) ** 2
        sigma2_prev = (0.25 + sum_sq) / (i + 1.0)
        for j, m in enumerate(grid):
            lam_p = lt_i if m == 0.0 else min(lt_i, c / m)
            lam_m = lt_i if m == 1.0 else min(lt_i, c / (1.0 - m))
            kp[j] *= 1.0 + lam_p * (xi - m)
            km[j] *= 1.0 - lam_m * (xi - m)
        if i in looks:
            before = [j for j in range(g + 1) if alive[j]]
            for j in range(g + 1):
                if 0.5 * kp[j] + 0.5 * km[j] >= thresh:
                    alive[j] = False
            kept = [j for j in range(g + 1) if alive[j]]
            if kept:  # report the rejected outer neighbours: the continuous set's inf and sup lie inside them
                j_lo, j_hi = kept[0] - 1, kept[-1] + 1
            elif before:  # every point crossed: bracket the least rejected one
                j = min(before, key=lambda k: 0.5 * kp[k] + 0.5 * km[k])
                j_lo, j_hi = j - 1, j + 1
            else:
                continue
            lo, hi = max(lo, grid[max(j_lo, 0)]), min(hi, grid[min(j_hi, g)])
    return lo, hi


def _records(parent: np.ndarray, child: np.ndarray, seed: int = 100, cases: list[str] | None = None) -> list[EvalRecord]:
    out = []
    for i, (p, c) in enumerate(zip(parent, child)):
        case = cases[i] if cases is not None else f"q{i}"
        out.append(EvalRecord("parent", case, seed, "confirm", float(p)))
        out.append(EvalRecord("child", case, seed, "confirm", float(c)))
    return out


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-m", "ams_gate.cli", *args], capture_output=True, text=True, check=False)


def _write_jsonl(path: Path, recs: list[EvalRecord]) -> str:
    path.write_text("".join(json.dumps(r.__dict__) + "\n" for r in recs), encoding="utf-8")
    return str(path)


# --- Formula, predictability, rescaling, and incremental equivalence (C84, C85, C86) ---


def test_c85_c86_matches_scalar_reference_and_incremental():
    # Claims: C85, C86
    rng = np.random.default_rng(20261202)
    x = rng.beta(2.0, 5.0, size=80)
    alpha = 0.05

    # Single-look betting_cs matches scalar reference with look at {len(x)}.
    ref_lo, ref_hi = _reference_betting_cs(list(x), alpha, looks={80})
    got_lo, got_hi = betting_cs(x, alpha)
    assert (got_lo, got_hi) == (pytest.approx(ref_lo, abs=1e-12), pytest.approx(ref_hi, abs=1e-12))

    # Multi-look incremental BettingCS intersects at each look (DESIGN 2.5b, C86).
    look_schedule = (20, 30, 55, 80)
    inc = BettingCS(alpha)
    seen_looks: set[int] = set()
    for t in look_schedule:
        seen_looks.add(t)
        lo_i, hi_i = inc.update(x[inc.n : t])
        want_lo, want_hi = _reference_betting_cs(list(x[:t]), alpha, looks=seen_looks)
        assert (lo_i, hi_i) == (pytest.approx(want_lo, abs=1e-12), pytest.approx(want_hi, abs=1e-12))

    # Step-by-step updates match betting_cs_path and the all-step scalar reference identically.
    lows, highs = betting_cs_path(x, alpha)
    ref_all_lo, ref_all_hi = _reference_betting_cs(list(x), alpha, looks=set(range(1, 81)))
    assert (lows[-1], highs[-1]) == (pytest.approx(ref_all_lo, abs=1e-12), pytest.approx(ref_all_hi, abs=1e-12))
    step_inc = BettingCS(alpha)
    for t in range(1, 81):
        lo_t, hi_t = step_inc.update(x[t - 1 : t])
        assert (lo_t, hi_t) == (lows[t - 1], highs[t - 1])
    # Running intersection is monotonically non-expanding.
    assert np.all(np.diff(lows) >= -1e-15)
    assert np.all(np.diff(highs) <= 1e-15)


def test_c86_gate_per_look_intersection_matches_design():
    # Claims: C86
    rng = np.random.default_rng(123)
    p = rng.uniform(0.0, 1.0, size=60)
    c = rng.uniform(0.0, 1.0, size=60)
    v = gate(records=_records(p, c), mode="betting", bounds=(0.0, 1.0), alpha=0.05, min_pairs=20, batch=10, max_pairs=60)
    d = (c - p)[: v.n]
    x = (d + 1.0) / 2.0
    looks = set(range(20, v.n + 1, 10)) | {v.n}
    m_lo, m_hi = _reference_betting_cs(list(x), 0.05, looks=looks)
    assert (v.ci_low, v.ci_high) == (pytest.approx(2.0 * m_lo - 1.0, abs=1e-12), pytest.approx(2.0 * m_hi - 1.0, abs=1e-12))


def test_c85_predictable_bet_does_not_peek_at_current_x():
    # Claims: C85
    # Changing x[t-1] must not change the CS computed on x[:t-1].
    rng = np.random.default_rng(17)
    x1 = rng.random(40)
    x2 = x1.copy()
    x2[-1] = 1.0 - x2[-1]
    l1, h1 = betting_cs_path(x1, 0.05)
    l2, h2 = betting_cs_path(x2, 0.05)
    assert np.array_equal(l1[:-1], l2[:-1])
    assert np.array_equal(h1[:-1], h2[:-1])


def test_c84_c86_rescaling_for_arbitrary_bounds():
    # Claims: C84, C86
    lo_b, hi_b = -2.0, 6.0  # R = 8.0, d in [-8, 8]
    span = hi_b - lo_b
    rng = np.random.default_rng(77)
    parent = rng.uniform(lo_b, hi_b, size=50)
    child = np.clip(parent + rng.normal(1.2, 1.5, size=50), lo_b, hi_b)
    d = child - parent
    x = (d + span) / (2.0 * span)
    m_lo, m_hi = betting_cs(x, 0.05)
    want_lo, want_hi = 2.0 * span * m_lo - span, 2.0 * span * m_hi - span

    v = gate(records=_records(parent, child), mode="betting", bounds=(lo_b, hi_b), max_pairs=50, min_pairs=50)
    assert (v.ci_low, v.ci_high) == (pytest.approx(want_lo, abs=1e-12), pytest.approx(want_hi, abs=1e-12))
    assert (v.ci_low, v.ci_high) == pytest.approx(
        BOUNDS["betting"](d, np.arange(50), alpha=0.05, t_star=50, bounds=(lo_b, hi_b)), abs=1e-12
    )
    assert v.mode == "betting"


# --- Anytime coverage and width scaling (C86, C88) ---


@pytest.mark.parametrize(
    ("kind", "true_mean"),
    [("bernoulli", 0.3), ("beta", 2.0 / 7.0)],
)
def test_c86_c88_anytime_coverage_2000_runs(kind: str, true_mean: float):
    # Claims: C86, C88
    alpha = 0.05
    sims = 2000
    horizon = 200
    rng = np.random.default_rng(20261202 + (kind == "beta") * 101)
    covered = 0
    for _ in range(sims):
        x = (rng.random(horizon) < true_mean).astype(float) if kind == "bernoulli" else rng.beta(2.0, 5.0, size=horizon)
        lows, highs = betting_cs_path(x, alpha)
        covered += bool(np.all((lows <= true_mean) & (true_mean <= highs)))
    rate = covered / sims
    target = 1.0 - 2.0 * alpha
    assert rate >= target, f"{kind} anytime coverage {rate:.4f} < {target:.4f}"


def test_c86_width_shrinks_like_inv_sqrt_t():
    # Claims: C86
    rng = np.random.default_rng(31415)
    widths_100, widths_400 = [], []
    for _ in range(60):
        x = rng.beta(3.0, 3.0, size=400)
        lows, highs = betting_cs_path(x, 0.05)
        widths_100.append(float(highs[99] - lows[99]))
        widths_400.append(float(highs[399] - lows[399]))
    ratio = float(np.mean(widths_400) / np.mean(widths_100))
    # For a 4x sample increase, 1/sqrt(t) scaling gives ~0.5 (with log-log factor slightly above 0.5).
    assert 0.35 <= ratio <= 0.65, f"width ratio w(400)/w(100) = {ratio:.3f}"


# --- Gate integration: schedule, decisions, SE/shrinkage, offline, planted effect, speed (C38, C39, C87) ---


def test_c38_gate_bounds_default_and_table_entries():
    # Claims: C38
    assert inspect.signature(gate).parameters["bounds"].default is None
    assert BOUNDS["betting"] is betting
    assert "betting" in NEEDS_BOUNDS
    assert "betting" not in FIXED_HORIZON


def test_c39_betting_validation_errors():
    # Claims: C39
    conf = _records(np.full(30, 0.5), np.full(30, 0.5))
    fn = lambda cand, case, seed: 0.5
    # Missing bounds in betting mode.
    with pytest.raises(ValueError, match="bounds"):
        gate(records=conf, mode="betting", max_pairs=30)
    with pytest.raises(ValueError, match="bounds"):
        gate(fn, cases=[f"q{i}" for i in range(30)], mode="betting", max_pairs=30)
    # Malformed bounds.
    bad_bounds_list: list[Any] = [(1.0, 0.0), (0.5, 0.5), (math.nan, 1.0), (0.0, math.inf), (0.0,)]
    for bad_bounds in bad_bounds_list:
        with pytest.raises(ValueError):
            gate(records=conf, mode="betting", bounds=bad_bounds, max_pairs=30)
    # Score outside bounds in offline mode (above hi and below lo).
    over = _records(np.full(30, 0.5), np.concatenate([np.full(29, 0.5), [1.01]]))
    under = _records(np.concatenate([[-0.01], np.full(29, 0.5)]), np.full(30, 0.5))
    for bad_recs in (over, under):
        with pytest.raises(ValueError, match="outside bounds"):
            gate(records=bad_recs, mode="betting", bounds=(0.0, 1.0), max_pairs=30)
    # Score outside bounds in live mode.
    with pytest.raises(ValueError, match="outside bounds"):
        gate(
            lambda cand, case, seed: 1.5 if cand == "child" else 0.5,
            cases=[f"q{i}" for i in range(30)],
            mode="betting",
            bounds=(0.0, 1.0),
            max_pairs=30,
        )
    # Direct betting_cs validation.
    for bad_alpha in (0.0, -0.1, 0.5, 0.8):
        with pytest.raises(ValueError):
            betting_cs([0.5, 0.5], bad_alpha)
    with pytest.raises(ValueError):
        betting_cs([0.5, 1.2], 0.05)


def test_c87_planted_4se_accepts_and_negative_rejects():
    # Claims: C87
    # Parent ~ Bernoulli(0.5), child ~ Bernoulli(0.5 + delta). Under null d = c - p has sd = sqrt(0.5) ~ 0.707;
    # at n = 200, 1 SE ~ 0.05, so +4 SE is delta = 0.20 (child p = 0.70).
    rng = np.random.default_rng(2026)
    p = (rng.random(200) < 0.5).astype(float)
    c_pos = (rng.random(200) < 0.70).astype(float)
    v_acc = gate(records=_records(p, c_pos), mode="betting", bounds=(0.0, 1.0), alpha=0.05, max_pairs=200)
    assert v_acc.verdict == "ACCEPT" and v_acc.stop_reason == "lcb_above_min_gain"
    assert v_acc.ci_low > 0.0 and v_acc.mode == "betting" and v_acc.evals == 0
    assert v_acc.n < 200  # early stop

    c_neg = (rng.random(200) < 0.30).astype(float)
    v_rej = gate(records=_records(p, c_neg), mode="betting", bounds=(0.0, 1.0), alpha=0.05, max_pairs=200)
    assert v_rej.verdict == "REJECT" and v_rej.stop_reason == "ucb_below_min_gain"
    assert v_rej.ci_high < 0.0 and v_rej.mode == "betting"


def test_c87_schedule_se_reliability_shrinkage_unchanged(monkeypatch):
    # Claims: C87
    looks: list[int] = []
    real = BOUNDS["betting"]

    def spy(d, case_idx, **kw):
        looks.append(d.size)
        return real(d, case_idx, **kw)

    monkeypatch.setitem(BOUNDS, "betting", spy)
    # Null-like alternating bounded scores so it runs through every look.
    p = np.array([0.5] * 65)
    c = np.array([0.55 if i % 2 == 0 else 0.45 for i in range(65)])
    v = gate(records=_records(p, c), mode="betting", bounds=(0.0, 1.0), max_pairs=65, min_pairs=25, batch=10)
    assert looks == [25, 35, 45, 55, 65]
    assert v.verdict == "NOISE" and v.stop_reason == "budget_exhausted"

    # Clustered SE feeds reliability/shrinkage, NOT the betting bound: case labels change SE but not the betting CI.
    rng = np.random.default_rng(19)
    p2 = rng.uniform(0.2, 0.8, size=40)
    c2 = np.clip(p2 + 0.02 + rng.normal(0.0, 0.05, size=40), 0.0, 1.0)
    d2 = c2 - p2
    distinct, repeated = np.arange(40), np.arange(40) % 8
    assert betting(d2, distinct, alpha=0.05, t_star=40, bounds=(0.0, 1.0)) == betting(
        d2, repeated, alpha=0.05, t_star=40, bounds=(0.0, 1.0))
    assert clustered_se(d2, distinct) != pytest.approx(clustered_se(d2, repeated))
    recs = _records(p2, c2, seed=100, cases=[f"u{i}" for i in range(40)])
    v_bet = gate(records=recs, mode="betting", bounds=(0.0, 1.0), max_pairs=40, min_pairs=40)
    v_seq = gate(records=recs, mode="sequential", max_pairs=40, min_pairs=40)
    assert v_bet.se == pytest.approx(v_seq.se, abs=1e-12)
    assert v_bet.reliability == pytest.approx(v_seq.reliability, abs=1e-12)
    assert v_bet.shrunk_gain == pytest.approx(v_seq.shrunk_gain, abs=1e-12)


def test_c87_speed_200_pair_gate_under_50ms():
    # Claims: C87
    rng = np.random.default_rng(808)
    recs_list = [
        _records((rng.random(200) < 0.5).astype(float), (rng.random(200) < 0.5).astype(float)) for _ in range(20)
    ]
    # Warm up grid cache once.
    gate(records=recs_list[0], mode="betting", bounds=(0.0, 1.0), max_pairs=200)
    t0 = time.perf_counter()
    for recs in recs_list:
        gate(records=recs, mode="betting", bounds=(0.0, 1.0), max_pairs=200)
    per_gate_ms = (time.perf_counter() - t0) / len(recs_list) * 1000.0
    assert per_gate_ms < 50.0, f"200-pair betting gate took {per_gate_ms:.2f} ms (limit 50 ms)"


def test_c33_betting_imports_no_scipy():
    # Claims: C33
    code = "import sys, ams_gate.stats.betting, ams_gate.stats.bounds; sys.exit('scipy' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


# --- CLI `--mode betting --bounds LO,HI` (C36) ---


def test_c36_cli_run_betting_bounds_json_stdout_and_human_stderr(tmp_path: Path):
    # Claims: C36
    rng = np.random.default_rng(42)
    p = (rng.random(120) < 0.5).astype(float)
    c = (rng.random(120) < 0.78).astype(float)
    f = _write_jsonl(tmp_path / "bet.jsonl", _records(p, c))
    proc = _run_cli("run", "--records", f, "--mode", "betting", "--bounds", "0,1", "--max-pairs", "120")
    assert proc.returncode == RUN_EXIT["ACCEPT"], proc.stderr
    doc = json.loads(proc.stdout)
    assert doc["verdict"] == "ACCEPT" and doc["mode"] == "betting"
    assert doc["stop_reason"] == "lcb_above_min_gain" and doc["ci_low"] > 0.0
    err = proc.stderr.strip()
    assert err.startswith("ACCEPT: gain ") and "[betting," in err and "CI [" in err

    # Missing --bounds in betting mode exits 2 with error on stderr and empty stdout.
    bad1 = _run_cli("run", "--records", f, "--mode", "betting", "--max-pairs", "120")
    assert bad1.returncode == 2 and "bounds" in bad1.stderr and bad1.stdout == ""
    # Malformed --bounds exits 2.
    bad2 = _run_cli("run", "--records", f, "--mode", "betting", "--bounds", "0", "--max-pairs", "120")
    assert bad2.returncode == 2 and "--bounds" in bad2.stderr and bad2.stdout == ""


# --- `plan(..., max_cases=N)` and CLI `--max-cases` (C37, C61, C89) ---


def _seed_heavy_pilot() -> list[EvalRecord]:
    """Balanced pilot where ps:c,e dominates pc so capping cases makes multiple seeds pay off."""
    rng = np.random.default_rng(909)
    n_p, n_c, n_s = 4, 20, 4
    p_eff = rng.normal(0.0, 0.15, (n_p, 1, 1))
    c_eff = rng.normal(0.0, 0.2, (1, n_c, 1))
    pc_eff = rng.normal(0.0, 0.02, (n_p, n_c, 1))
    e_eff = rng.normal(0.0, 0.25, (n_p, n_c, n_s))
    x = p_eff + c_eff + pc_eff + e_eff
    return [
        EvalRecord(f"p{pi}", f"c{ci}", si, "pilot", float(x[pi, ci, si]))
        for pi in range(n_p)
        for ci in range(n_c)
        for si in range(n_s)
    ]


def test_c61_c89_plan_max_cases_binds_and_raises_with_min_se():
    # Claims: C61, C89
    vc = VarianceComponents(p=0.02, c=0.0, s_c=0.0, pc=0.002, ps_c_e=0.08)
    # Without cap, n_s = 1 always wins: n_c = 102, n_s = 1.
    assert choose_design(vc, 0.1, 0.05, 0.8) == (102, 1)
    # With max_cases = 50, n_s = 1 (needs 102) and n_s = 2 (needs 52) are infeasible; n_s = 3 gives (36, 3).
    nc, ns = choose_design(vc, 0.1, 0.05, 0.8, max_cases=50)
    assert (nc, ns) == (36, 3) and nc <= 50 and ns > 1
    # With max_cases = 15, only n_s = 10 (needs 13) fits, proving 10 is in the capped seed grid.
    nc10, ns10 = choose_design(vc, 0.1, 0.05, 0.8, max_cases=15)
    assert (nc10, ns10) == (13, 10)
    # With max_cases = 10, even n_s = 10 fails; message names smallest achievable SE = dstudy_se(vc, 10, 10).
    min_se = dstudy_se(vc, 10, 10)
    with pytest.raises(ValueError, match=f"{min_se:.6g}"):
        choose_design(vc, 0.1, 0.05, 0.8, max_cases=10)
    # Invalid max_cases values raise ValueError.
    bad_caps: list[Any] = [0, -5, True]
    for bad in bad_caps:
        with pytest.raises(ValueError):
            choose_design(vc, 0.1, 0.05, 0.8, max_cases=bad)

    # End-to-end plan() on a seed-heavy pilot where the cap binds.
    recs = _seed_heavy_pilot()
    uncapped = plan(recs, min_effect=0.1, alpha=0.05, power=0.8)
    assert uncapped.n_seeds == 1
    cap = max(2, uncapped.n_cases // 2)
    capped = plan(recs, min_effect=0.1, alpha=0.05, power=0.8, max_cases=cap)
    target_se = 0.1 / (norm_ppf(0.95) + norm_ppf(0.8))
    assert capped.n_cases <= cap and capped.n_seeds > 1 and capped.n_seeds in (1, 2, 3, 5, 10)
    assert capped.expected_se <= target_se
    assert capped.max_pairs == capped.n_cases * capped.n_seeds

    # Cap too small raises ValueError naming the smallest achievable SE.
    too_small = 1
    want_min_se = dstudy_se(uncapped.components, too_small, 10)
    with pytest.raises(ValueError) as exc_info:
        plan(recs, min_effect=0.1, alpha=0.05, power=0.8, max_cases=too_small)
    assert f"{want_min_se:.6g}" in str(exc_info.value)


def test_c37_c89_cli_plan_max_cases(tmp_path: Path):
    # Claims: C37, C89
    recs = _seed_heavy_pilot()
    f = _write_jsonl(tmp_path / "pilot.jsonl", recs)
    uncapped = plan(recs, min_effect=0.1)
    cap = max(2, uncapped.n_cases // 2)
    want = plan(recs, min_effect=0.1, max_cases=cap).to_dict()

    proc = _run_cli("plan", "--pilot", f, "--min-effect", "0.1", "--max-cases", str(cap))
    assert proc.returncode == 0, proc.stderr
    got = json.loads(proc.stdout)
    assert got == want and got["n_seeds"] > 1 and got["n_cases"] <= cap

    # Infeasible --max-cases exits 2 and prints smallest achievable SE to stderr.
    min_se = dstudy_se(uncapped.components, 1, 10)
    bad = _run_cli("plan", "--pilot", f, "--min-effect", "0.1", "--max-cases", "1")
    assert bad.returncode == 2 and f"{min_se:.6g}" in bad.stderr and bad.stdout == ""


# --- Grid endpoints bracket the true set, and betting assumes i.i.d. case draws (C86, C88, C90) ---


def test_c86_c88_constant_d_between_grid_points_stays_covered():
    # Claims: C86, C88. A constant gain between two grid points: the interval must keep it (outer rejected
    # neighbours), so a gate at min_gain equal to that gain never ACCEPTs.
    d0 = 0.0012  # x = 0.5006, between grid points 0.500 and 0.501
    n = 5000
    v = gate(records=_records(np.full(n, 0.5), np.full(n, 0.5 + d0)), mode="betting", bounds=(0.0, 1.0),
             min_gain=d0, max_pairs=n)
    assert v.verdict != "ACCEPT" and v.ci_low <= d0 <= v.ci_high, v
    x0 = (d0 + 1.0) / 2.0
    lo, hi = betting_cs(np.full(n, x0), 0.05)
    assert lo <= x0 <= hi
    lows, highs = betting_cs_path(np.full(n, x0), 0.05)
    assert np.all(lows <= x0) and np.all(highs >= x0)
    # Every grid point crossing at the first look still brackets the mean instead of freezing at [0, 1].
    lo, hi = betting_cs(np.full(10000, 0.5005), 0.05)
    assert lo <= 0.5005 <= hi and hi - lo <= 0.0021, (lo, hi)
    lows, highs = betting_cs_path(np.full(10000, 0.5005), 0.05)
    assert lows[-1] <= 0.5005 <= highs[-1] and highs[-1] - lows[-1] <= 0.0021


def test_c90_betting_refuses_repeated_cases_and_uses_each_case_once():
    # Claims: C90, C88, C94. DESIGN 2.5b covers i.i.d. case draws: seeds repeated on one case are not new draws.
    recs = [r for s in range(20) for i in range(4)
            for r in (EvalRecord("parent", f"q{i}", s, "confirm", 0.5), EvalRecord("child", f"q{i}", s, "confirm", 0.6))]
    with pytest.raises(ValueError, match="repeat"):
        gate(records=recs, mode="betting", bounds=(0.0, 1.0), max_pairs=80)
    seen: list[tuple[str, int]] = []

    def evaluate(cand: str, case: str, seed: int) -> float:
        seen.append((case, seed))
        return 0.5

    with pytest.raises(ValueError, match="min_pairs"):
        gate(evaluate, cases=[f"q{i}" for i in range(4)], mode="betting", bounds=(0.0, 1.0), max_pairs=80)
    v = gate(evaluate, cases=[f"q{i}" for i in range(30)], mode="betting", bounds=(0.0, 1.0), max_pairs=200)
    cases_used = [c for c, _ in seen[::2]]
    assert v.n == 30 and len(set(cases_used)) == len(cases_used) == 30


def test_c88_c90_few_sampled_cases_many_seeds_false_accept_within_alpha():
    # Claims: C88, C90. 4 sampled cases x 20 seeds with zero population mean gain: no false ACCEPT beyond alpha.
    alpha, sims = 0.05, 400
    rng = np.random.default_rng(20261203)
    accepts = 0
    for _ in range(sims):
        u = rng.uniform(-0.4, 0.4, 4)
        recs = [r for s in range(20) for i in range(4)
                for r in (EvalRecord("parent", f"q{i}", s, "confirm", 0.5),
                          EvalRecord("child", f"q{i}", s, "confirm", float(np.clip(0.5 + u[i] + rng.normal(0, 0.05), 0, 1))))]
        try:
            v = gate(records=recs, mode="betting", bounds=(0.0, 1.0), alpha=alpha, max_pairs=80)
        except ValueError:
            continue  # refused: repeated cases are not i.i.d. draws, so no verdict
        accepts += v.verdict == "ACCEPT"
    assert accepts / sims <= alpha + 3 * math.sqrt(alpha * (1 - alpha) / sims), accepts / sims
