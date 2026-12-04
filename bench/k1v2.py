"""K1-v2 (bench/STATEMENT.md): planner calibration and estimates, empirical seed 302, planner seed 305.

    heavy-slot run -- .venv/bin/python -m bench.k1v2        # full arm; results/K1v2.json
    .venv/bin/python -m bench.k1v2 --smoke 10                # scale 10/200 of every count, to a temp dir

- a: predictor exactness. Binary three-point law (d = 0.5, EXACT) and normal paired differences (sd 1, T); Delta in
  {0, 0.5, 1, 1.5} x MDE at n = 200 (futility on at the MDE); 4,000 empirical gates per cell (seed 302) against
  `planner.predict` with R = 2,000 (seed 305). The predicted CDF of pairs is the same synthetic batch predict() runs
  (same seed, same draws), checked equal to predict's P(ACCEPT).
- b: end to end from a pilot. v0.1.0's 5 x 40 x 2 pilot design and components, 200 pilots; min_effect = 3 fixed-n SEs
  at n = 200; plan (T route), predict (R = 2,000), then 1,000 gates at Delta = min_effect on the true law.
- c: stored_gain among ACCEPTs of the a cells at 1 and 1.5 x MDE, both routes pooled (per cell reported), beside the
  raw paired_gain.
- d: exact power pi_n (Chen and Li eq. 8) against 4,000 EXACT gates without futility, n in {50, 100, 200}, Delta in
  {0.5, 1, 1.5} x MDE(n), d = 0.5.
- e: documentation row: v0.1.0 K1's median stopping pairs among ACCEPTs (k = 3, sigma = 1) beside the predictor
  approach applied to that v0.1 sequential procedure (simulate it on rows from the v0.1.0 pilot's fitted sd).

RNG: numpy default_rng([302, cell, ...]) for empirical draws, default_rng([305, cell, ...]) for predictions.
"""

from __future__ import annotations

import argparse
import json
import math
import shlex
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

from ams_gate.auto import estimates, exact, planner
from ams_gate.auto.engine import ACCEPT, FUTILE, Core, run_batch
from ams_gate.contracts import EvalRecord
from ams_gate.stats.core import t_ppf
from bench import common
from bench.n0 import gate_arrays, mean_metric, pmap

SEED, PLAN_SEED = 302, 305
N = 200
GATES_A, R_PRED, PILOTS, GATES_B, GATES_D, R_E = 4_000, 2_000, 200, 1_000, 4_000, 2_000
MULTS = (0.0, 0.5, 1.0, 1.5)
D = 0.5
D_NS, D_MULTS = (50, 100, 200), (0.5, 1.0, 1.5)
PILOT_COMPONENTS = {"p": 0.02, "c": 0.5, "s_c": 0.05, "pc": 0.1, "ps_c_e": 0.4}
PILOT_SHAPE = (5, 40, 2)
ROUTES = ("EXACT", "T")
CELL_A = {(rt, m): i for i, (rt, m) in enumerate((rt, m) for rt in ROUTES for m in MULTS)}  # 0..7
CELL_D = {(n, m): 8 + i for i, (n, m) in enumerate((n, m) for n in D_NS for m in D_MULTS)}  # 8..16
CELL_PILOT, CELL_B, CELL_E = 17, 18, 19
PASS_BAR = (
    "a: in every cell |dP(ACCEPT)| and |dP(FUTILE)| <= 3 sqrt(p (1 - p) (1/4000 + 1/2000)) + 0.01, |dE[pairs]| <= 3 "
    "combined MC SE + 0.02 E_emp, sup_t |dCDF(pairs)| <= 0.05; b: median over pilots |dP(ACCEPT)| <= 0.06, median "
    "|E_pred/E_emp - 1| <= 0.10, mean achieved power >= 0.74; c: P(stored_gain >= Delta | ACCEPT) in [0.45, 0.55] "
    "widened by 3 MC SE; d: |pi_n - empirical| <= 3 MC SE + 0.005; e reported"
)
COMMAND = "heavy-slot run -- .venv/bin/python -m bench.k1v2"


def mde(route: str, n: int = N) -> float:
    if route == "EXACT":
        return float(exact.mde(n, D, 0.8, 0.05))
    return float(planner.make_plan("T", max_pairs=n, sd=1.0).min_effect)


def law(route: str, delta: float, g: int, n: int, rng: np.random.Generator) -> np.ndarray:
    """g complete streams of n paired differences: the three-point law (EXACT) or N(delta, 1) (T)."""
    if route == "EXACT":
        qp, qm = (D + delta) / 2, (D - delta) / 2
        u = rng.random((g, n))
        return (u < qp).astype(float) - ((u >= qp) & (u < qp + qm))
    return delta + rng.standard_normal((g, n))


def plan_for(route: str, me: float, n: int = N) -> planner.AutoPlan:
    if route == "EXACT":
        return planner.make_plan("EXACT", max_pairs=n, d_hat=D, min_effect=me)
    return planner.make_plan("T", max_pairs=n, sd=1.0, min_effect=me)


def stored_shares(route: str, core: Core, x: np.ndarray, res: Any, delta: float) -> dict[str, list[float]]:
    """stored_gain and paired_gain of every ACCEPT (the gate's own formulas: estimates.stored_gain, DESIGN-V02 8)."""
    out: dict[str, list[float]] = {"stored": [], "raw": []}
    for i in np.flatnonzero(res.code == ACCEPT):
        t = int(res.rows[i])
        d = x[i, :t]
        se = float(d.std(ddof=1) / math.sqrt(t))
        g = float(d.mean())
        if route == "EXACT":
            m = int(res.b[i] + res.c[i])
            c = (2 * exact.k_alpha(m, core.alpha) - 1 - m) / t
        else:
            c = core.min_gain + t_ppf(1.0 - core.alpha, t - 1) * se
        out["stored"].append(estimates.stored_gain(g, se, c, core.min_gain))
        out["raw"].append(g)
    return out


def part_a(task: tuple[str, float, int]) -> dict:
    route, mult, n_gates = task
    me = mde(route)
    delta = mult * me
    cell = CELL_A[(route, mult)]
    core = Core(route, N, 1, min_effect=me, r=1.0 if route == "EXACT" else math.inf)
    x = law(route, delta, n_gates, N, np.random.default_rng([SEED, cell]))
    emp = run_batch(core, x)
    pl = plan_for(route, me)
    r_pred = max(50, n_gates // 2)
    pred = planner.predict(pl, deltas=[delta], R=r_pred, seed=[PLAN_SEED, cell])["deltas"][repr(float(delta))]
    # predict's own synthetic batch, regenerated from the same seed: the full CDF of pairs
    xs = planner.synth(route, N, 1, delta, r_pred, np.random.default_rng([PLAN_SEED, cell]), d_hat=pl.d_hat,
                       sd=pl.sd, r=pl.r)
    pres = run_batch(core, xs)
    assert abs(pres.rate(ACCEPT) - pred["p_accept"]) < 1e-12, "predict and its regenerated batch disagree"
    t = np.arange(1, N + 1)
    cdf_e = (emp.rows[None, :] <= t[:, None]).mean(axis=1)
    cdf_p = (pres.rows[None, :] <= t[:, None]).mean(axis=1)
    out = {"route": route, "mult": mult, "delta": delta, "mde": me, "n_emp": n_gates, "n_pred": r_pred,
           "p_emp": emp.rate(ACCEPT), "p_pred": pred["p_accept"], "f_emp": emp.rate(FUTILE), "f_pred": pred["p_futile"],
           "e_emp": float(emp.rows.mean()), "e_pred": pred["e_pairs"], "var_emp": float(emp.rows.var(ddof=1)),
           "var_pred": float(pres.rows.var(ddof=1)), "sup_cdf": float(np.abs(cdf_e - cdf_p).max())}
    if mult in (1.0, 1.5):
        out["c"] = stored_shares(route, core, x, emp, delta)
    return out


def pilot_records(i: int) -> list[EvalRecord]:
    rng = np.random.default_rng([SEED, CELL_PILOT, i])
    n_p, n_c, n_s = PILOT_SHAPE
    sd = {k: math.sqrt(v) for k, v in PILOT_COMPONENTS.items()}
    x = (rng.normal(0, sd["p"], (n_p, 1, 1)) + rng.normal(0, sd["c"], (1, n_c, 1))
         + rng.normal(0, sd["s_c"], (1, n_c, n_s)) + rng.normal(0, sd["pc"], (n_p, n_c, 1))
         + rng.normal(0, sd["ps_c_e"], (n_p, n_c, n_s)))
    return [EvalRecord(f"p{p}", f"c{c}", s, "pilot", float(x[p, c, s]))
            for p in range(n_p) for c in range(n_c) for s in range(n_s)]


def part_b(task: tuple[int, int, int]) -> list[dict]:
    a, b, n_gates = task
    me = 3.0 * math.sqrt(2.0 * (PILOT_COMPONENTS["pc"] + PILOT_COMPONENTS["ps_c_e"])) / math.sqrt(N)
    out = []
    for i in range(a, b):
        st = planner.pilot_stats(pilot_records(i))
        pl = planner.make_plan("T", max_pairs=N, min_effect=me, components=st["components"])
        r_pred = max(50, 2 * n_gates)
        pred = planner.predict(pl, deltas=[me], R=r_pred, seed=[PLAN_SEED, CELL_B, i])["deltas"][repr(float(me))]
        core = Core("T", pl.horizon, 1, min_effect=pl.min_effect, r=math.inf)
        emp = run_batch(core, law("T", me, n_gates, pl.horizon, np.random.default_rng([SEED, CELL_B, i])))
        out.append({"pilot": i, "horizon": pl.horizon, "p_pred": pred["p_accept"], "p_emp": emp.rate(ACCEPT),
                    "e_pred": pred["e_pairs"], "e_emp": float(emp.rows.mean())})
    return out


def part_d(task: tuple[int, float, int]) -> dict:
    n, mult, n_gates = task
    me = mde("EXACT", n)
    delta = mult * me
    res = run_batch(Core("EXACT", n, 1), law("EXACT", delta, n_gates, n,
                                             np.random.default_rng([SEED, CELL_D[(n, mult)]])))
    return {"n": n, "mult": mult, "delta": delta, "pi_n": exact.pi_n(n, delta, D, 0.05), "emp": res.rate(ACCEPT),
            "gates": n_gates}


def part_e(n_gates: int) -> dict:
    """v0.1.0 K1's statistic beside the simulated v0.1 sequential procedure on rows from the v0.1.0 pilot's sd."""
    k1 = json.loads((common.RESULTS / "K1.json").read_text(encoding="utf-8")) if (common.RESULTS / "K1.json").is_file() \
        else None
    comps = (k1 or {}).get("config", {}).get("plan_pilot", {}).get("plan", {}).get("components") or PILOT_COMPONENTS
    sd = math.sqrt(2.0 * (comps["pc"] + comps["ps_c_e"]))
    me = 3.0 / math.sqrt(N)
    rng = np.random.default_rng([PLAN_SEED, CELL_E])
    zero = np.zeros(N)
    stops = []
    for _ in range(n_gates):
        v = gate_arrays(zero, me + sd * rng.standard_normal(N), mode="sequential", max_pairs=N)
        if v.verdict == "ACCEPT":
            stops.append(v.n)
    v01 = (k1 or {}).get("metrics", {}).get("plan.empirical_median_accept_pairs", {}).get("value")
    return {"v01_median_accept_pairs": v01, "v02_predicted_median_accept_pairs": float(np.median(stops)) if stops
            else None, "v02_predicted_p_accept": len(stops) / n_gates, "pilot_sd": sd, "sims": n_gates}


def run(scale: float = 1.0) -> dict[str, Any]:
    ga, gb, gd, pilots, re_ = (max(20, int(GATES_A * scale)), max(10, int(GATES_B * scale)),
                               max(20, int(GATES_D * scale)), max(4, int(PILOTS * scale)), max(50, int(R_E * scale)))
    a_tasks = [(rt, m, ga) for rt in ROUTES for m in MULTS]
    d_tasks = [(n, m, gd) for n in D_NS for m in D_MULTS]
    b_tasks = [(s, min(pilots, s + 10), gb) for s in range(0, pilots, 10)]
    jobs = [("a", t) for t in a_tasks] + [("d", t) for t in d_tasks] + [("b", t) for t in b_tasks] + [("e", re_)]
    got = pmap(_job, jobs)
    A = [g for k, g in got if k == "a"]
    Dd = [g for k, g in got if k == "d"]
    B = [x for k, g in got if k == "b" for x in g]
    E = next(g for k, g in got if k == "e")
    metrics: dict[str, dict] = {}
    checks: dict[str, bool] = {}
    for c in A:
        key = f"a.{c['route']}.x{c['mult']:g}"
        ne, npd = c["n_emp"], c["n_pred"]
        for name, pe, pp in (("p_accept", c["p_emp"], c["p_pred"]), ("p_futile", c["f_emp"], c["f_pred"])):
            tol = 3 * math.sqrt(pe * (1 - pe) * (1 / ne + 1 / npd)) + 0.01
            metrics[f"{key}.{name}.empirical"] = common.rate_metric(round(pe * ne), ne)
            metrics[f"{key}.{name}.predicted"] = common.metric(pp, n=npd)
            checks[f"{key}.{name}"] = abs(pp - pe) <= tol
        se = math.sqrt(c["var_emp"] / ne + c["var_pred"] / npd)
        metrics[f"{key}.e_pairs.empirical"] = common.metric(c["e_emp"], n=ne)
        metrics[f"{key}.e_pairs.predicted"] = common.metric(c["e_pred"], n=npd)
        checks[f"{key}.e_pairs"] = abs(c["e_pred"] - c["e_emp"]) <= 3 * se + 0.02 * c["e_emp"]
        metrics[f"{key}.sup_cdf_gap"] = common.metric(c["sup_cdf"], n=ne)
        checks[f"{key}.sup_cdf"] = c["sup_cdf"] <= 0.05
    pooled_s, pooled_r, pooled_d = [], [], []
    for c in A:
        if "c" not in c:
            continue
        s, r = np.array(c["c"]["stored"]), np.array(c["c"]["raw"])
        key = f"c.{c['route']}.x{c['mult']:g}"
        metrics[f"{key}.stored_ge_delta"] = common.rate_metric(int((s >= c["delta"]).sum()), s.size)
        metrics[f"{key}.raw_ge_delta"] = common.rate_metric(int((r >= c["delta"]).sum()), r.size)
        pooled_s += list(s >= c["delta"])
        pooled_r += list(r >= c["delta"])
        pooled_d += list(r - c["delta"])
    k, n = int(sum(pooled_s)), len(pooled_s)
    metrics["c.pooled.stored_ge_delta"] = common.rate_metric(k, n)
    metrics["c.pooled.raw_ge_delta"] = common.rate_metric(int(sum(pooled_r)), n)
    metrics["c.pooled.raw_mean_bias"] = mean_metric(np.array(pooled_d)) if n > 1 else common.metric(float("nan"))
    p = k / n if n else float("nan")
    w = 3 * math.sqrt(p * (1 - p) / n) if n else 0.0
    checks["c.pooled.stored_share_in_band"] = n > 0 and 0.45 - w <= p <= 0.55 + w
    for c in Dd:
        key = f"d.n{c['n']}.x{c['mult']:g}"
        metrics[f"{key}.pi_n"] = common.metric(c["pi_n"], n=1)
        metrics[f"{key}.empirical"] = common.rate_metric(round(c["emp"] * c["gates"]), c["gates"])
        checks[key] = abs(c["pi_n"] - c["emp"]) <= 3 * math.sqrt(c["pi_n"] * (1 - c["pi_n"]) / c["gates"]) + 0.005
    dp = np.array([abs(x["p_pred"] - x["p_emp"]) for x in B])
    er = np.array([abs(x["e_pred"] / x["e_emp"] - 1) for x in B])
    pw = np.array([x["p_emp"] for x in B])
    metrics["b.median_abs_dp_accept"] = common.metric(float(np.median(dp)), n=len(B))
    metrics["b.median_abs_e_ratio_minus_1"] = common.metric(float(np.median(er)), n=len(B))
    metrics["b.mean_achieved_power"] = mean_metric(pw)
    metrics["b.median_horizon"] = common.metric(float(np.median([x["horizon"] for x in B])), n=len(B))
    checks["b.median_dp"] = float(np.median(dp)) <= 0.06
    checks["b.median_e_ratio"] = float(np.median(er)) <= 0.10
    checks["b.mean_power"] = float(pw.mean()) >= 0.74
    for name in ("v01_median_accept_pairs", "v02_predicted_median_accept_pairs", "v02_predicted_p_accept"):
        if E[name] is not None:
            metrics[f"e.{name}"] = common.metric(float(E[name]), n=E["sims"])
    counts = {"a_gates": ga, "a_pred": max(50, ga // 2), "b_pilots": pilots, "b_gates": gb, "d_gates": gd, "e_sims": re_}
    return {"metrics": metrics, "checks": checks, "counts": counts,
            "mde": {rt: mde(rt) for rt in ROUTES}, "mde_d": {str(n): mde("EXACT", n) for n in D_NS}}


def _job(job: tuple[str, Any]) -> tuple[str, Any]:
    kind, t = job
    return kind, {"a": part_a, "b": part_b, "d": part_d, "e": part_e}[kind](t)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m bench.k1v2", description="K1-v2: planner calibration and estimates.")
    ap.add_argument("--smoke", type=int, default=None, help="scale every count by N/200, to a temp dir")
    ap.add_argument("--out", help="directory for K1v2.json (default results/, or a temp dir with --smoke)")
    argv = list(sys.argv[1:] if argv is None else argv)
    args = ap.parse_args(argv)
    if args.smoke is None:
        common.require_clean()
    out = Path(args.out) if args.out else (Path(tempfile.mkdtemp(prefix="k1v2-smoke-")) if args.smoke else common.RESULTS)
    r = run(1.0 if args.smoke is None else args.smoke / PILOTS)
    passed = all(r["checks"].values())
    config = {"n": N, "d": D, "mults": list(MULTS), "d_ns": list(D_NS), "d_mults": list(D_MULTS),
              "pilot": {"components": PILOT_COMPONENTS, "shape": list(PILOT_SHAPE)}, "counts": r["counts"],
              "mde": r["mde"], "mde_d": r["mde_d"], "cells": {"a": {f"{k[0]}.x{k[1]:g}": v for k, v in CELL_A.items()},
                                                              "d": {f"n{k[0]}.x{k[1]:g}": v for k, v in CELL_D.items()},
                                                              "pilot": CELL_PILOT, "b": CELL_B, "e": CELL_E},
              "rng": "empirical default_rng([302, cell, ...]); predictions default_rng([305, cell, ...])",
              "smoke": args.smoke is not None, "checks": r["checks"]}
    saved, common.RESULTS = common.RESULTS, out
    try:
        path = common.write_result("K1v2", config=config, seeds=[SEED, PLAN_SEED], n=r["counts"]["a_gates"],
                                   metrics=r["metrics"], pass_bar=PASS_BAR, passed=passed,
                                   command=COMMAND if args.smoke is None else shlex.join(
                                       ["python", "-m", "bench.k1v2", *argv]), allow_dirty=args.smoke is not None)
    finally:
        common.RESULTS = saved
    failed = [k for k, v in r["checks"].items() if not v]
    print(f"K1v2 {'PASS' if passed else 'FAIL'}: {len(r['checks']) - len(failed)} of {len(r['checks'])} checks"
          + (f"; failed {failed}" if failed else "") + f"; wrote {path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
