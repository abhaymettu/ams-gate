"""K1: known answer (bench/STATEMENT.md). Run: `heavy-slot run -- .venv/bin/python -m bench.k1`.

Rows: fixed and sequential on planted normal effects (same data for both modes), the plan check, and the betting row
on bounded Bernoulli scores (run only when the gate offers `mode="betting"`).
"""

from __future__ import annotations

import inspect
import math
import sys

import numpy as np

from ams_gate import EvalRecord, gate, plan
from ams_gate.stats.core import cs_radius_factor, norm_cdf, norm_ppf
from bench.common import metric, rate_metric, write_result
from bench.n0 import CODE, REPLAY, chunks, gate_arrays, mean_metric, pmap, replay_counts

SEED = 201
SEED_BETTING = 202
SEED_PILOT = 203
GATES = 4_000
N = 200
ALPHA = 0.05
KS = tuple(k / 2 for k in range(9))  # 0, 0.5, ..., 4
SIGMAS = (0.5, 1.0, 2.0)
KS_BETTING = (0, 1, 2, 3, 4)
MODES = ("fixed", "sequential")
# Pilot for the plan check: per-pair difference sd 1 = sqrt(2 (pc + ps:c,e)), so it matches the K1 cell sigma = 1.
PILOT_COMPONENTS = {"p": 0.02, "c": 0.5, "s_c": 0.05, "pc": 0.1, "ps_c_e": 0.4}
PILOT_SHAPE = (5, 40, 2)  # candidates, cases, seeds per case
PASS_BAR = (
    "fixed: in every cell |ACCEPT rate - (1 - Phi(z_0.95 - k))| <= 3 MC SE + 0.01; sequential: at k >= 3 mean pairs"
    " <= 0.8 x 200 in every sigma; plan: predicted_sequential_pairs within 35% of the empirical median stopping pairs"
    " of ACCEPTed sequential gates at k = 3, sigma = 1; betting: at k = 0 the betting ACCEPT rate <= alpha + 3 MC SE"
)
COMMAND = "heavy-slot run -- .venv/bin/python -m bench.k1"


def v01_predicted_sequential_pairs(sd: float, min_effect: float, alpha: float, t_star: int) -> int:
    """The v0.1.0 planner's sequential prediction, kept here so the v0.1 K1 row stays reproducible: the smallest t
    with min_effect > radius(t), radius from the CS with per-pair sd sqrt(2 (pc + ps:c,e))."""
    if sd == 0.0:
        return 1
    start, chunk = 1, 4096
    while start <= 10_000_000:
        t = np.arange(start, start + chunk, dtype=float)
        hit = np.flatnonzero(sd * np.asarray(cs_radius_factor(t, alpha, t_star)) < min_effect)
        if hit.size:
            return int(t[hit[0]])
        start += chunk
        chunk *= 2
    raise ValueError("min_effect too small: no sequential crossing within 1e7 pairs")


def has_betting() -> bool:
    return "bounds" in inspect.signature(gate).parameters


def cells() -> list[tuple[float, float]]:
    return [(k, s) for k in KS for s in SIGMAS]


def run_chunk(task: tuple[int, int, int]) -> tuple[int, int, np.ndarray, np.ndarray]:
    """Both modes on the same planted data; codes and pairs stacked as [mode, gate]."""
    cell, a, b = task
    k, sigma = cells()[cell]
    codes = np.empty((len(MODES), b - a), dtype=np.int8)
    pairs = np.empty((len(MODES), b - a), dtype=np.int32)
    zero = np.zeros(N)
    for j, i in enumerate(range(a, b)):
        d = np.random.default_rng([SEED, cell, i]).normal(k * sigma / math.sqrt(N), sigma, N)
        for mi, mode in enumerate(MODES):
            v = gate_arrays(zero, d, mode=mode, max_pairs=N)
            codes[mi, j], pairs[mi, j] = CODE[v.verdict], v.n
    return cell, a, codes, pairs


def run_betting_chunk(task: tuple[int, int, int]) -> tuple[int, int, np.ndarray, np.ndarray]:
    cell, a, b = task
    k = KS_BETTING[cell]
    p_child = 0.5 + k * 0.5 / math.sqrt(N)
    codes = np.empty((2, b - a), dtype=np.int8)
    pairs = np.empty((2, b - a), dtype=np.int32)
    for j, i in enumerate(range(a, b)):
        rng = np.random.default_rng([SEED_BETTING, cell, i])
        parent = (rng.random(N) < 0.5).astype(float)
        child = (rng.random(N) < p_child).astype(float)
        for mi, kw in enumerate(({"mode": "betting", "bounds": (0.0, 1.0)}, {"mode": "sequential"})):
            v = gate_arrays(parent, child, max_pairs=N, **kw)
            codes[mi, j], pairs[mi, j] = CODE[v.verdict], v.n
    return cell, a, codes, pairs


def stack(results: list, n_cells: int, n: int) -> tuple[np.ndarray, np.ndarray]:
    """[cell, mode, gate] arrays from chunk results."""
    codes = np.empty((n_cells, 2, n), dtype=np.int8)
    pairs = np.empty((n_cells, 2, n), dtype=np.int32)
    for cell, a, c, p in results:
        codes[cell, :, a : a + c.shape[1]] = c
        pairs[cell, :, a : a + p.shape[1]] = p
    return codes, pairs


def pilot_records() -> list[EvalRecord]:
    """Balanced p x (s:c) pilot from known components (seed SEED_PILOT, never used elsewhere)."""
    rng = np.random.default_rng(SEED_PILOT)
    n_p, n_c, n_s = PILOT_SHAPE
    sd = {key: math.sqrt(v) for key, v in PILOT_COMPONENTS.items()}
    x = (rng.normal(0, sd["p"], (n_p, 1, 1)) + rng.normal(0, sd["c"], (1, n_c, 1))
         + rng.normal(0, sd["s_c"], (1, n_c, n_s)) + rng.normal(0, sd["pc"], (n_p, n_c, 1))
         + rng.normal(0, sd["ps_c_e"], (n_p, n_c, n_s)))
    return [EvalRecord(f"p{p}", f"c{c}", s, "pilot", float(x[p, c, s]))
            for p in range(n_p) for c in range(n_c) for s in range(n_s)]


def expected_fixed(k: float) -> float:
    return 1.0 - norm_cdf(norm_ppf(1.0 - ALPHA) - k)


def main(n: int = GATES) -> int:
    codes, pairs = stack(pmap(run_chunk, chunks(len(cells()), n)), len(cells()), n)
    metrics: dict[str, dict] = {}
    replay: dict[str, dict] = {}
    checks: dict[str, bool] = {}
    for ci, (k, sigma) in enumerate(cells()):
        key = f"k{k:g}.sd{sigma:g}"
        for mi, mode in enumerate(MODES):
            acc = int((codes[ci, mi] == 0).sum())
            metrics[f"{mode}.{key}.accept_rate"] = rate_metric(acc, n)
            replay[f"{mode}.{key}"] = replay_counts(codes[ci, mi, :REPLAY], pairs[ci, mi, :REPLAY])
        exp = expected_fixed(k)
        tol = 3 * math.sqrt(exp * (1 - exp) / n) + 0.01
        metrics[f"fixed.{key}.expected_accept_rate"] = metric(exp, n=n)
        checks[f"fixed.{key}"] = abs(metrics[f"fixed.{key}.accept_rate"]["value"] - exp) <= tol
        seq = pairs[ci, 1]
        metrics[f"sequential.{key}.mean_pairs"] = mean_metric(seq)
        metrics[f"sequential.{key}.median_pairs"] = metric(float(np.median(seq)), n=n)
        if k >= 3:
            checks[f"sequential.{key}"] = float(seq.mean()) <= 0.8 * N

    # Plan check: k = 3 effect at sigma = 1.
    min_effect = 3 * 1.0 / math.sqrt(N)
    p = plan(pilot_records(), min_effect=min_effect, alpha=ALPHA)
    ci3 = cells().index((3.0, 1.0))
    accepted = pairs[ci3, 1][codes[ci3, 1] == 0]
    emp = float(np.median(accepted))
    predicted = v01_predicted_sequential_pairs(math.sqrt(2.0 * (p.components.pc + p.components.ps_c_e)), min_effect,
                                               ALPHA, p.max_pairs)
    rel = abs(predicted - emp) / emp
    metrics["plan.predicted_sequential_pairs"] = metric(float(predicted), n=1)
    metrics["plan.empirical_median_accept_pairs"] = metric(emp, n=int(accepted.size))
    metrics["plan.relative_error"] = metric(rel, n=int(accepted.size))
    checks["plan"] = rel <= 0.35

    config = {
        "gates_per_cell": n,
        "n": N,
        "ks": list(KS),
        "sigmas": list(SIGMAS),
        "gate": {"alpha": ALPHA, "min_gain": 0.0, "max_pairs": N, "batch": 10, "min_pairs": 20},
        "data": "d ~ N(k sigma / sqrt(200), sigma^2) iid over 200 cases, one seed; parent scores 0, child scores d;"
                " fixed and sequential gate the same draws",
        "rng": "numpy default_rng([seed, cell_index, gate_index]), cells k-major then sigma",
        "mc_se": "sqrt(a (1 - a) / N) with a the analytic fixed-mode rate",
        "plan_pilot": {"components": PILOT_COMPONENTS, "shape": list(PILOT_SHAPE), "seed": SEED_PILOT,
                       "min_effect": min_effect, "plan": p.to_dict()},
        "replay": {"gates": REPLAY, "cells": replay},
    }
    seeds = [SEED, SEED_PILOT]
    total = n * len(cells()) * len(MODES)

    if has_betting():
        bcodes, bpairs = stack(pmap(run_betting_chunk, chunks(len(KS_BETTING), n)), len(KS_BETTING), n)
        breplay: dict[str, dict] = {}
        for ci, k in enumerate(KS_BETTING):
            for mi, mode in enumerate(("betting", "sequential")):
                metrics[f"bernoulli.{mode}.k{k}.accept_rate"] = rate_metric(int((bcodes[ci, mi] == 0).sum()), n)
                metrics[f"bernoulli.{mode}.k{k}.mean_pairs"] = mean_metric(bpairs[ci, mi])
                breplay[f"{mode}.k{k}"] = replay_counts(bcodes[ci, mi, :REPLAY], bpairs[ci, mi, :REPLAY])
        b0 = metrics["bernoulli.betting.k0.accept_rate"]["value"]
        checks["betting.k0"] = b0 <= ALPHA + 3 * math.sqrt(ALPHA * (1 - ALPHA) / n)
        config["betting"] = {"ks": list(KS_BETTING), "bounds": [0.0, 1.0], "seed": SEED_BETTING,
                             "data": "parent Bernoulli(0.5), child Bernoulli(0.5 + k 0.5 / sqrt(200)) independent per"
                                     " (case, seed), 200 cases, one seed; betting and sequential gate the same draws",
                             "replay": {"gates": REPLAY, "cells": breplay}}
        seeds.append(SEED_BETTING)
        total += n * len(KS_BETTING) * 2
    else:
        config["betting"] = "pending: mode='betting' not in this gate (packet P6)"

    config["checks"] = checks
    passed = all(checks.values())
    out = write_result("K1", config=config, seeds=seeds, n=total, metrics=metrics, pass_bar=PASS_BAR, passed=passed,
                       command=COMMAND)
    failed = [c for c, ok in checks.items() if not ok]
    print(f"K1 plan: predicted {predicted} vs empirical median {emp:g} (rel error {rel:.3f})",
          file=sys.stderr)
    for sigma in SIGMAS:
        row = ", ".join(f"k{k:g} {metrics[f'sequential.k{k:g}.sd{sigma:g}.mean_pairs']['value']:.0f}" for k in KS)
        print(f"K1 sequential mean pairs at sd {sigma:g}: {row}", file=sys.stderr)
    if has_betting():
        row = ", ".join(f"k{k} {metrics[f'bernoulli.betting.k{k}.accept_rate']['value']:.3f}" for k in KS_BETTING)
        print(f"K1 betting ACCEPT rate: {row}", file=sys.stderr)
    print(f"K1 passed: {passed}{'; failed: ' + ', '.join(failed) if failed else ''} -> {out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
