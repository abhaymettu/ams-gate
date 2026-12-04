"""G2 (bench/STATEMENT.md): G-study and D-study recovery with known variance components, seed 304.

    heavy-slot run -- .venv/bin/python -m bench.g2            # 1,000 pilots per design, 1,000 windows; results/G2.json
    .venv/bin/python -m bench.g2 --smoke 20                   # 20 of each, to a temp dir

Cells (numpy default_rng([304, cell, index])): 0 D1 pilots, 1 D2 pilots, 2 D3 pilots, 3 D3 fresh D-study gains (P2),
4 to 6 the held-out windows (P4) at true pc and ps:c,e times 1.0, 2.0 and 1.5.

- G2-P1: every component's raw estimate has mean within 3 MC SE of the truth (D1, D2, D3 per stratum).
- G2-P2: D3, equal stratum weights, target SE 0.03, kappa 2 per row (no cache) and no pool cap: allocate from each
  pilot's clipped components, simulate 2,000 fresh composite gains at the allocated sizes on the true law; the median
  over pilots of realized SE / target lies in [0.90, 1.10].
- G2-P3: D3, the allocated cost is <= the cost of proportional allocation (n_h proportional to the equal weights,
  same n_s) at equal planned SE in >= 95% of pilots, with a strictly lower median.
- G2-P4: D1 law, plan = the true components, gates on 100 cases x 2 seeds = 200 rows with the v0.1 fixed-mode SE (no
  futility; the auto engine is not used here), windows of 10 gates; the flag (median realized / planned SE at the
  gate's (C_t, t) > 1.2) fires in <= 5% of windows at the true law and >= 90% at 2.0x; 1.5x is reported.
"""

from __future__ import annotations

import argparse
import math
import shlex
import sys
import tempfile
from pathlib import Path

import numpy as np

from ams_gate.gate import gate
from ams_gate.stats import gtheory as gt
from bench import common
from bench.n0 import chunks, mean_metric, pmap

SEED = 304
PILOTS = 1_000
FRESH_GAINS = 2_000
WINDOWS = 1_000
WINDOW = gt.FLAG_WINDOW
D1 = {"p": 0.02, "c": 0.5, "s:c": 0.05, "pc": 0.1, "ps:c,e": 0.4}  # v0.1.0 K1 pilot components
D1_SIZES = {"p": 5, "c": 40, "s": 2}
D2 = {"p": 0.02, "j": 0.05, "c": 0.4, "s:c": 0.05, "pj": 0.01, "pc": 0.08, "jc": 0.03, "ps:c": 0.1, "pjc": 0.02,
      "js:c": 0.0, "pjs:c,e": 0.3}  # js:c is not in the STATEMENT table: its truth is 0
D2_SIZES = {"p": 5, "j": 3, "c": 30, "s": 2}
D3_PC = {"h1": 0.02, "h2": 0.05, "h3": 0.10, "h4": 0.40}
D3 = {h: {**D1, "pc": pc} for h, pc in D3_PC.items()}
D3_SIZES = {"p": 5, "c": 30, "s": 2}
TARGET_SE = 0.03
KAPPA = 2.0
P4_CASES, P4_SEEDS = 100, 2
P4_SHIFTS = {"true": 1.0, "x2.0": 2.0, "x1.5": 1.5}
CELL = {"D1": 0, "D2": 1, "D3": 2, "P2": 3, "true": 4, "x2.0": 5, "x1.5": 6}
PASS_BAR = (
    "G2-P1: every component's raw estimate has mean within 3 MC SE of the truth (D1, D2, D3 per stratum); G2-P2: "
    "median over D3 pilots of realized SE / target in [0.90, 1.10]; G2-P3: allocated cost <= proportional cost at "
    "equal SE in >= 95% of D3 pilots, strictly lower median; G2-P4: held-out flag fires in <= 5% of windows at the "
    "true components and >= 90% at 2.0x (1.5x reported)"
)
COMMAND = "heavy-slot run -- .venv/bin/python -m bench.g2"


def simulate(design: gt.Design, sizes: dict[str, int], comps: dict[str, float], rng: np.random.Generator) -> np.ndarray:
    """A balanced cube, one independent normal effect per level of each component, drawn in effect order."""
    x = np.zeros([sizes[f] for f in design.facets])
    for name, s in design.facet_sets().items():
        x = x + rng.normal(0.0, math.sqrt(comps[name]), [sizes[f] if f in s else 1 for f in design.facets])
    return x


def d1_pilot(i: int) -> dict[str, float]:
    return gt.gstudy(simulate(gt.PXSC, D1_SIZES, D1, np.random.default_rng([SEED, CELL["D1"], i]))).raw


def d2_pilot(i: int) -> dict[str, float]:
    rng = np.random.default_rng([SEED, CELL["D2"], i])
    return gt.gstudy(simulate(gt.PXJXSC, D2_SIZES, D2, rng), gt.PXJXSC).raw


def d3_pilot(i: int) -> dict:
    """One D3 pilot: per-stratum raw components, the allocation from its clipped components, its proportional
    baseline, and the realized SE of 2,000 fresh composite gains at the allocated sizes on the true law."""
    rng = np.random.default_rng([SEED, CELL["D3"], i])
    raw = {h: gt.gstudy(simulate(gt.PXSC, D3_SIZES, D3[h], rng)).raw for h in D3}
    est = {h: {k: max(0.0, v) for k, v in r.items()} for h, r in raw.items()}
    w = {h: 1.0 / len(D3) for h in D3}
    kappa = dict.fromkeys(D3, KAPPA)
    a = gt.allocate(est, TARGET_SE, weights=w, kappa=kappa)
    prop = gt.proportional_allocation(est, a.se, a.n_seeds, weights=w, kappa=kappa)
    fresh = np.random.default_rng([SEED, CELL["P2"], i])
    gains = np.zeros(FRESH_GAINS)
    for h in D3:  # each case's mean paired difference over n_s seeds: N(0, 2 pc_h + 2 ps:c,e / n_s), truth
        sd = math.sqrt(2.0 * D3[h]["pc"] + 2.0 * D3[h]["ps:c,e"] / a.n_seeds)
        gains += w[h] * fresh.normal(0.0, sd, (FRESH_GAINS, a.n_cases[h])).mean(axis=1)
    return {"raw": raw, "n_cases": a.n_cases, "n_seeds": a.n_seeds, "cost": a.cost, "planned_se": a.se,
            "prop_cost": prop.cost, "prop_se": prop.se, "realized_se": float(gains.std(ddof=1))}


def gate_se(cond: str, g: int) -> float:
    """One held-out gate: the v0.1 fixed-mode SE over 100 cases x 2 seeds, child minus parent on the D1 law with
    pc and ps:c,e scaled (the parent's scores are 0, the difference carries both candidates' effects)."""
    k = P4_SHIFTS[cond]
    rng = np.random.default_rng([SEED, CELL[cond], g])
    d = (rng.normal(0.0, math.sqrt(2 * k * D1["pc"]), (P4_CASES, 1))
         + rng.normal(0.0, math.sqrt(2 * k * D1["ps:c,e"]), (P4_CASES, P4_SEEDS)))

    def evaluate(candidate: str, case: str, seed: int) -> float:
        return float(d[int(case), seed]) if candidate == "child" else 0.0

    v = gate(evaluate, cases=[str(c) for c in range(P4_CASES)], seeds=list(range(P4_SEEDS)), mode="fixed",
             max_pairs=P4_CASES * P4_SEEDS)
    return v.se


def p4_ratio(cond: str, g: int) -> float:
    return gt.realized_over_planned(gate_se(cond, g), D1, P4_CASES, P4_CASES * P4_SEEDS)


def run_chunk(task: tuple[int, int, int]) -> tuple[int, int, list]:
    kind, a, b = task
    name = KINDS[kind]
    if name == "D1":
        return kind, a, [d1_pilot(i) for i in range(a, b)]
    if name == "D2":
        return kind, a, [d2_pilot(i) for i in range(a, b)]
    if name == "D3":
        return kind, a, [d3_pilot(i) for i in range(a, b)]
    return kind, a, [[p4_ratio(name, w * WINDOW + j) for j in range(WINDOW)] for w in range(a, b)]


KINDS = ("D1", "D2", "D3", "true", "x2.0", "x1.5")


def recovery(rows: list[dict[str, float]], truth: dict[str, float], prefix: str, metrics: dict, checks: dict) -> None:
    for k, t in truth.items():
        x = np.array([r[k] for r in rows])
        m = mean_metric(x)
        metrics[f"{prefix}.{k}.raw_mean"] = m
        mc = float(x.std(ddof=1)) / math.sqrt(x.size)
        metrics[f"{prefix}.{k}.truth"] = common.metric(t, n=x.size)
        checks[f"P1.{prefix}.{k}"] = abs(m["value"] - t) <= 3 * mc


def collect(res: list, n_pilots: int, n_windows: int) -> dict[str, list]:
    out: dict[str, list] = {k: [None] * (n_pilots if k in ("D1", "D2", "D3") else n_windows) for k in KINDS}
    for kind, a, rows in res:
        out[KINDS[kind]][a : a + len(rows)] = rows
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m bench.g2", description="G2: G-study and D-study recovery.")
    ap.add_argument("--smoke", type=int, default=None, help="N pilots and N windows per cell, to a temp dir")
    ap.add_argument("--out", help="directory for G2.json (default results/, or a temp dir with --smoke)")
    argv = list(sys.argv[1:] if argv is None else argv)
    args = ap.parse_args(argv)
    if args.smoke is None:
        common.require_clean()
    n_pilots = args.smoke or PILOTS
    n_windows = args.smoke or WINDOWS
    out = Path(args.out) if args.out else (Path(tempfile.mkdtemp(prefix="g2-smoke-")) if args.smoke else common.RESULTS)
    tasks = [t for t in chunks(len(KINDS), max(n_pilots, n_windows), size=50)
             if t[1] < (n_pilots if KINDS[t[0]] in ("D1", "D2", "D3") else n_windows)]
    tasks = [(k, a, min(b, n_pilots if KINDS[k] in ("D1", "D2", "D3") else n_windows)) for k, a, b in tasks]
    got = collect(pmap(run_chunk, tasks), n_pilots, n_windows)

    metrics: dict[str, dict] = {}
    checks: dict[str, bool] = {}
    recovery(got["D1"], D1, "D1", metrics, checks)
    recovery(got["D2"], D2, "D2", metrics, checks)
    for h, truth in D3.items():
        recovery([r["raw"][h] for r in got["D3"]], truth, f"D3.{h}", metrics, checks)

    ratio = np.array([r["realized_se"] / TARGET_SE for r in got["D3"]])
    med = float(np.median(ratio))
    metrics["P2.realized_over_target.median"] = common.metric(med, n=ratio.size)
    metrics["P2.realized_over_target.mean"] = mean_metric(ratio)
    checks["P2.median_in_0.90_1.10"] = 0.90 <= med <= 1.10
    cost = np.array([r["cost"] for r in got["D3"]])
    prop = np.array([r["prop_cost"] for r in got["D3"]])
    le = int((cost <= prop).sum())
    metrics["P3.cost_le_proportional"] = common.rate_metric(le, cost.size)
    metrics["P3.median_cost"] = common.metric(float(np.median(cost)), n=cost.size)
    metrics["P3.median_proportional_cost"] = common.metric(float(np.median(prop)), n=prop.size)
    checks["P3.share_ge_0.95"] = le / cost.size >= 0.95
    checks["P3.median_strictly_lower"] = float(np.median(cost)) < float(np.median(prop))
    for cond in P4_SHIFTS:
        flags = [gt.heldout_flag(w) for w in got[cond]]
        metrics[f"P4.{cond}.flag_rate"] = common.rate_metric(int(sum(flags)), len(flags))
        metrics[f"P4.{cond}.median_ratio"] = common.metric(float(np.median(np.concatenate(got[cond]))),
                                                           n=len(flags) * WINDOW)
    checks["P4.true_le_0.05"] = metrics["P4.true.flag_rate"]["value"] <= 0.05
    checks["P4.x2.0_ge_0.90"] = metrics["P4.x2.0.flag_rate"]["value"] >= 0.90
    passed = all(checks.values())
    saved, common.RESULTS = common.RESULTS, out
    try:
        path = common.write_result(
            "G2",
            config={"pilots": n_pilots, "windows": n_windows, "window": WINDOW, "fresh_gains": FRESH_GAINS,
                    "truth": {"D1": D1, "D2": D2, "D3": D3}, "sizes": {"D1": D1_SIZES, "D2": D2_SIZES,
                                                                       "D3": D3_SIZES},
                    "target_se": TARGET_SE, "kappa": KAPPA, "p4": {"cases": P4_CASES, "seeds": P4_SEEDS,
                                                                    "shifts": P4_SHIFTS, "se": "v0.1 fixed mode"},
                    "cells": CELL, "smoke": args.smoke is not None, "checks": checks},
            seeds=[SEED], n=n_pilots, metrics=metrics, pass_bar=PASS_BAR, passed=passed, logs=None,
            command=COMMAND if args.smoke is None else shlex.join(["python", "-m", "bench.g2", *argv]),
            allow_dirty=args.smoke is not None,
        )
    finally:
        common.RESULTS = saved
    failed = [k for k, v in checks.items() if not v]
    print(f"G2 {'PASS' if passed else 'FAIL'}: {len(checks) - len(failed)} of {len(checks)} checks"
          + (f"; failed {failed}" if failed else "") + f"; wrote {path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
