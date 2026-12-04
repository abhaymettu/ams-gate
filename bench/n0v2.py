"""N0-v2 (bench/STATEMENT.md): null calibration of mode="auto", seed 301.

    heavy-slot run -- .venv/bin/python -m bench.n0v2        # 10,000 gates per cell; results/N0v2.json
    .venv/bin/python -m bench.n0v2 --smoke 200               # 200 gates per cell, to a temp dir (dirty tree allowed)

Every gate draws its data from numpy `default_rng([301, cell_index, gate_index])` (cell order: CELLS). The plain cells
run the engine's own batch core (`ams_gate.auto.engine.run_batch`, the code `Gate.step` and `predict()` share); the
zero-config cold cells run `gate(..., mode="auto")` itself, and the cache cells L1 to L3 run it with the on-disk
parent-score cache, rotation and I7 checks in a temporary cache root. `min_effect` per cell is the planner's MDE for
the cell's known law (planner seed 305), computed once and recorded in config.mde.

Cell laws, as the STATEMENT table words them (paired difference d = child - parent):
- B1 parent, child iid Bernoulli(0.5); B1-cold the same through the zero-config cold start (futility off, C128).
- B2 parent Bernoulli(0.9), child = parent w.p. 0.97 else 1 - parent (its true Delta is 0.03 x (0.1 - 0.9) = -0.024,
  inside the null; recorded). B3 discordance 0.40, repair share 1/2.
- U1 parent, child iid Beta(0.5, 3); U2 child Beta(0.5, 3), parent 1/7; U3 parent Beta(0.5, 3), child 1/7. Bounds
  (0, 1), BET-FIXED.
- F1 a pool of M = 70 deterministic cases, parent and child Bernoulli(0.5) per case, visited in a seeded permutation,
  n = 70.
- K5 40 cases x 5 seeds, bounded (0, 1): case c has parent rate pi_c ~ U(0.2, 0.8) and child rate pi_c + Delta, so
  the case-level difference is Delta on every case; Delta = min_effect (the futility side of the null).
- L1 10 null siblings per parent stream (EXACT, n = 70, cache on) gated until the first ACCEPT, bit-only feedback;
  streams run until 10,000 siblings are gated. L2 runs of 40 proposals over a pool of 4 parents (next parent uniform,
  the parent's stream rotates on ACCEPT); 250 runs. L3 L1 with case rates of parent and child drawn per case from
  {0.15, 0.85} (child rates shared by every sibling on that case).
- C1 e2 - e1 iid N(0, 1); C2 t(3)/sqrt(3); C3 L - e^(1/2), L lognormal(0, 1); C4 e^(1/2) - L. T route.
- False-futility sub-arm: B1 and C1 at Delta = min_effect (B1_mde, C1_mde); B1-cold at Delta = mde reported.
- Referee policy (reported, no bar): from the L1 streams, Pr(A_2 | sibling 1 not accepted with paired_gain > 0).
"""

from __future__ import annotations

import argparse
import math
import shlex
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

from ams_gate.auto import exact, planner
from ams_gate.auto.engine import ACCEPT, FUTILE, NOISE, REJECT, Core, run_batch
from ams_gate.gate import gate
from bench import common
from bench.n0 import mean_metric, pmap

SEED = 301
PLAN_SEED = 305
GATES = 10_000
MAX_PAIRS = 200
N_F = 70  # F1 pool and horizon; L cells horizon
K5_CASES, K5_SEEDS = 40, 5
L_SIBLINGS = 10
L_POOL = 200  # confirm cases per L parent stream (rows are distinct cases from it)
L2_PARENTS, L2_PROPOSALS = 4, 40
BAR = 0.05436
FUT_BAR = 0.208
BETA_MEAN = 1.0 / 7.0
E_HALF = math.exp(0.5)
CELLS = ("B1", "B1-cold", "B2", "B3", "U1", "U2", "U3", "F1", "K5", "L1", "L2", "L3", "C1", "C2", "C3", "C4",
         "B1_mde", "C1_mde", "B1-cold_mde")
ROUTE = {"B1": "EXACT", "B1-cold": "EXACT", "B2": "EXACT", "B3": "EXACT", "U1": "BET-FIXED", "U2": "BET-FIXED",
         "U3": "BET-FIXED", "F1": "EXACT", "K5": "BET-FIXED", "L1": "EXACT", "L2": "EXACT", "L3": "EXACT", "C1": "T",
         "C2": "T", "C3": "T", "C4": "T", "B1_mde": "EXACT", "C1_mde": "T", "B1-cold_mde": "EXACT"}
DISCORDANCE = {"B1": 0.5, "B2": 0.03, "B3": 0.40, "F1": 0.5, "L1": 0.5, "L2": 0.5, "L3": 0.5}
BETA_VAR = 0.5 * 3.0 / ((3.5 ** 2) * 4.5)
SD = {"U1": math.sqrt(2 * BETA_VAR), "U2": math.sqrt(BETA_VAR), "U3": math.sqrt(BETA_VAR),
      "K5": math.sqrt(2 * 0.22),  # case-level d, fixed across a case's seeds: E[pi (1 - pi)] = 0.22, pi ~ U(0.2, 0.8)
      "C1": math.sqrt(2.0), "C2": 1.0, "C3": math.sqrt(math.e * (math.e - 1)), "C4": math.sqrt(math.e * (math.e - 1))}
FINITE_BAR = ("B1", "B1-cold", "B2", "B3", "F1", "U1", "U2", "U3", "C1", "C2")
REPORTED = ("C3", "C4")
CACHE_CELLS = ("L1", "L2", "L3")
SHIFTED = ("K5", "B1_mde", "C1_mde", "B1-cold_mde")
COLD_CELLS = ("B1-cold", "B1-cold_mde")
CODE_NAME = {ACCEPT: "accept", REJECT: "reject", FUTILE: "futile", NOISE: "noise"}
VNAME = {"ACCEPT": ACCEPT, "REJECT": REJECT, "FUTILE": FUTILE, "NOISE": NOISE}
PASS_BAR = (
    "false-ACCEPT <= 0.05436 in B1, B1-cold, B2, B3, F1, U1, U2, U3, C1, C2; K5 false-FUTILE <= 0.208; L1, L2, L3 "
    "false ACCEPTs over gated null siblings <= 0.05436 and Pr(A_j | gated) <= 0.05436 for every j >= 2; false-futility "
    "sub-arm: FUTILE rate <= 0.208 in B1 and C1 at Delta = min_effect; C3, C4 and B1-cold at Delta = mde reported"
)
COMMAND = "heavy-slot run -- .venv/bin/python -m bench.n0v2"


def mdes() -> dict[str, Any]:
    """min_effect per cell: the planner's MDE for the cell's known law (EXACT pi_n, BET-FIXED and T make_plan)."""
    out: dict[str, Any] = {}
    for c, d in DISCORDANCE.items():
        n = N_F if c in ("F1", *CACHE_CELLS) else MAX_PAIRS
        out[c] = exact.mde(n, d, 0.8, 0.05)
    for c in ("U1", "U2", "U3"):
        out[c] = planner.make_plan("BET-FIXED", max_pairs=MAX_PAIRS, sd=SD[c], r=1.0, seed=PLAN_SEED).min_effect
    out["K5"] = planner.make_plan("BET-FIXED", max_pairs=K5_CASES, sd=SD["K5"], r=1.0, seed=PLAN_SEED).min_effect
    for c in ("C1", "C2", "C3", "C4"):
        out[c] = planner.make_plan("T", max_pairs=MAX_PAIRS, sd=SD[c]).min_effect
    out["B1-cold"] = None  # zero-config cold start: no frozen plan, futility off (DESIGN-V02 4.4, C128)
    out["B1_mde"], out["C1_mde"], out["B1-cold_mde"] = out["B1"], out["C1"], out["B1"]
    return out


def law(cell: str, rng: np.random.Generator, delta: float) -> np.ndarray:
    """One gate's complete stream of paired differences, shape (n_cases, n_seeds)."""
    n = MAX_PAIRS
    if cell in ("B1", "B1_mde", "B1-cold", "B1-cold_mde"):
        p = rng.random(n) < 0.5
        c = rng.random(n) < 0.5 + delta
        return (c.astype(float) - p)[:, None]
    if cell == "B2":
        p = (rng.random(n) < 0.9).astype(float)
        flip = rng.random(n) >= 0.97
        return (np.where(flip, 1.0 - p, p) - p)[:, None]
    if cell == "B3":
        u = rng.random(n)
        return ((u < 0.2).astype(float) - ((u >= 0.2) & (u < 0.4)))[:, None]
    if cell == "U1":
        return (rng.beta(0.5, 3.0, n) - rng.beta(0.5, 3.0, n))[:, None]
    if cell == "U2":
        return (rng.beta(0.5, 3.0, n) - BETA_MEAN)[:, None]
    if cell == "U3":
        return (BETA_MEAN - rng.beta(0.5, 3.0, n))[:, None]
    if cell == "F1":
        p, c = rng.random(N_F) < 0.5, rng.random(N_F) < 0.5
        order = rng.permutation(N_F)
        return (c.astype(float) - p)[order][:, None]
    if cell == "K5":
        # STATEMENT N0-v2 K5: the case-level difference is fixed per case, so a case's seeds repeat it (within-case
        # correlation 1, the setting where per-row futility updates fail, DESIGN-V02 4.4); E[difference] = delta
        pi = rng.uniform(0.2, 0.8, K5_CASES)
        d = (rng.random(K5_CASES) < pi + delta).astype(float) - (rng.random(K5_CASES) < pi)
        return np.repeat(d[:, None], K5_SEEDS, axis=1)
    if cell in ("C1", "C1_mde"):
        return (delta + rng.standard_normal(n) - rng.standard_normal(n))[:, None]
    if cell == "C2":
        return (rng.standard_t(3, n) / math.sqrt(3.0))[:, None]
    if cell == "C3":
        return (rng.lognormal(0.0, 1.0, n) - E_HALF)[:, None]
    if cell == "C4":
        return (E_HALF - rng.lognormal(0.0, 1.0, n))[:, None]
    raise ValueError(cell)


def core_for(cell: str, me: dict[str, Any]) -> Core:
    rt = ROUTE[cell]
    if cell == "F1":
        return Core("EXACT", N_F, 1, min_effect=me["F1"])
    if cell == "K5":
        return Core("BET-FIXED", K5_CASES * K5_SEEDS, K5_SEEDS, min_effect=me["K5"], r=1.0)
    if rt == "T":
        return Core("T", MAX_PAIRS, 1, min_effect=me[cell], r=math.inf)
    return Core(rt, MAX_PAIRS, 1, min_effect=me[cell], r=1.0)


def delta_of(cell: str, me: dict[str, Any]) -> float:
    return float(me[cell]) if cell in ("K5", "B1_mde", "C1_mde", "B1-cold_mde") else 0.0


# ---------------------------------------------------------------- plain cells: the batch core


def batch_chunk(task: tuple[str, int, int, dict]) -> tuple[str, int, dict[str, np.ndarray]]:
    cell, a, b, me = task
    core = core_for(cell, me)
    dl = delta_of(cell, me)
    x = np.stack([law(cell, np.random.default_rng([SEED, CELLS.index(cell), i]), dl) for i in range(a, b)])
    res = run_batch(core, x)
    return cell, a, {"code": res.code.astype(np.int8), "pairs": res.rows.astype(np.int32),
                     "calls": (2 * res.rows).astype(np.int32)}


# ---------------------------------------------------------------- cold cells: gate(mode="auto") zero-config


def cold_chunk(task: tuple[str, int, int, dict]) -> tuple[str, int, dict[str, np.ndarray]]:
    cell, a, b, me = task
    dl = delta_of(cell, me)
    cases = [str(i) for i in range(MAX_PAIRS)]
    code, pairs, calls = (np.zeros(b - a, np.int8), np.zeros(b - a, np.int32), np.zeros(b - a, np.int32))
    for k, i in enumerate(range(a, b)):
        rng = np.random.default_rng([SEED, CELLS.index(cell), i])
        p = (rng.random(MAX_PAIRS) < 0.5).astype(float)
        c = (rng.random(MAX_PAIRS) < 0.5 + dl).astype(float)

        def evaluate(cand: str, case: str, _seed: int, p=p, c=c) -> float:
            return float((c if cand == "child" else p)[int(case)])

        v = gate(evaluate, cases=cases, outcome="binary", stream_seed=i)
        code[k], pairs[k], calls[k] = VNAME[v.verdict], v.n, v.calls
    return cell, a, {"code": code, "pairs": pairs, "calls": calls}


# ---------------------------------------------------------------- cache cells: the parent stream on disk


class Law:
    """Scores of one L stream world, drawn lazily per (candidate, case, seed) and memoized, so a parent row scored
    twice (an I7 miss) reads the same draw. L3: per-case rates from {0.15, 0.85}."""

    def __init__(self, rng: np.random.Generator, hetero: bool):
        self.rng = rng
        self.memo: dict[tuple[str, str, int], float] = {}
        self.rates: dict[tuple[str, str], float] = {}
        self.hetero = hetero

    def rate(self, who: str, case: str) -> float:
        if not self.hetero:
            return 0.5
        key = (who, case)
        if key not in self.rates:
            self.rates[key] = 0.15 if self.rng.random() < 0.5 else 0.85
        return self.rates[key]

    def score(self, cand: str, case: str, seed: int) -> float:
        key = (cand, case, seed)
        if key not in self.memo:
            who = "parent" if cand.startswith("P") else "child"
            self.memo[key] = float(self.rng.random() < self.rate(who, case))
        return self.memo[key]


def _cache_gate(world: Law, parent: str, child: str, root: str, me70: float):
    return gate(world.score, parent=parent, child=child, cases=[f"c{i}" for i in range(L_POOL)], outcome="binary",
                cache=True, parent_id=parent, eval_id="bench.n0v2.L", cache_root=root, horizon=N_F,
                min_effect=me70)


def cache_chunk(task: tuple[str, int, int, dict]) -> tuple[str, int, list[list[dict]]]:
    """L1/L3: streams a..b, each up to 10 siblings until the first ACCEPT. L2: runs a..b of 40 proposals."""
    cell, a, b, me = task
    root = tempfile.mkdtemp(prefix=f"n0v2-{cell}-")
    out: list[list[dict]] = []
    try:
        for i in range(a, b):
            world = Law(np.random.default_rng([SEED, CELLS.index(cell), i]), hetero=cell == "L3")
            gates: list[dict] = []
            if cell in ("L1", "L3"):
                parent = f"P{cell}-{i}"
                for j in range(1, L_SIBLINGS + 1):
                    v = _cache_gate(world, parent, f"child{j}", root, me[cell])
                    gates.append({"j": j, "v": v.verdict, "n": v.n, "calls": v.calls, "cached": v.cached_parent_calls,
                                  "gain": v.paired_gain})
                    if v.verdict == "ACCEPT":
                        break
            else:
                gen = [0] * L2_PARENTS
                sib = [0] * L2_PARENTS
                pick = np.random.default_rng([SEED, CELLS.index(cell), i, 1])
                for t in range(L2_PROPOSALS):
                    k = int(pick.integers(L2_PARENTS))
                    sib[k] += 1
                    v = _cache_gate(world, f"PL2-{i}-{k}", f"child{t}", root, me[cell])
                    gates.append({"j": sib[k], "v": v.verdict, "n": v.n, "calls": v.calls,
                                  "cached": v.cached_parent_calls, "gain": v.paired_gain, "parent": k, "gen": gen[k]})
                    if v.verdict == "ACCEPT":  # gate_auto rotated the stream: later siblings start a new one
                        gen[k] += 1
                        sib[k] = 0
            out.append(gates)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return cell, a, out


# ---------------------------------------------------------------- assembly


def rates(prefix: str, code: np.ndarray, pairs: np.ndarray, calls: np.ndarray, metrics: dict) -> None:
    n = int(code.size)
    name = "accept_rate" if prefix in SHIFTED else "false_accept_rate"  # shifted cells: an ACCEPT is a true positive
    metrics[f"{prefix}.{name}"] = common.rate_metric(int((code == ACCEPT).sum()), n)
    for cd in (REJECT, FUTILE, NOISE):
        metrics[f"{prefix}.{CODE_NAME[cd]}_rate"] = common.rate_metric(int((code == cd).sum()), n)
    metrics[f"{prefix}.mean_pairs"] = mean_metric(pairs)
    metrics[f"{prefix}.mean_calls"] = mean_metric(calls)


def cache_metrics(cell: str, groups: list[list[dict]], target: int | None, metrics: dict, checks: dict) -> dict:
    if target is not None:  # L1, L3: streams in index order until `target` siblings are gated
        kept, total = [], 0
        for g in groups:
            if total >= target:
                break
            kept.append(g)
            total += len(g)
        groups = kept
    gates = [x for g in groups for x in g]
    code = np.array([VNAME[x["v"]] for x in gates], np.int8)
    rates(cell, code, np.array([x["n"] for x in gates]), np.array([x["calls"] for x in gates]), metrics)
    n_acc = int((code == ACCEPT).sum())
    metrics[f"{cell}.false_accept_per_gated"] = common.rate_metric(n_acc, len(gates))
    # share of all parent+child calls the cache saved: cached / (calls made + cached), since v.calls omits them
    saved = sum(x["cached"] for x in gates)
    metrics[f"{cell}.cached_parent_share"] = common.metric(
        saved / max(1, sum(x["calls"] for x in gates) + saved), n=len(gates))
    checks[f"{cell}.false_accept_per_gated_le_bar"] = n_acc / max(1, len(gates)) <= BAR
    # Pr(A_j | gated), j >= 2: the bar 0.05436 is 0.05 + 2 MC SE at N = 10,000 (Common), so it is checked on the
    # pooled j >= 2 siblings; each sibling index j is reported with its own n (a bin of 18 gates cannot resolve it)
    js = sorted({x["j"] for x in gates if x["j"] >= 2})
    for j in js:
        at = [x for x in gates if x["j"] == j]
        k = sum(x["v"] == "ACCEPT" for x in at)
        metrics[f"{cell}.pr_accept_j{j}_given_gated"] = common.rate_metric(k, len(at))
    later = [x for x in gates if x["j"] >= 2]
    k_later = sum(x["v"] == "ACCEPT" for x in later)
    metrics[f"{cell}.pr_accept_jge2_given_gated"] = common.rate_metric(k_later, len(later))
    checks[f"{cell}.pr_accept_jge2_le_bar"] = k_later / max(1, len(later)) <= BAR
    return {"streams_or_runs": len(groups), "gated": len(gates)}


def referee_policy(groups: list[list[dict]], metrics: dict) -> None:
    """Out-of-contract: sibling 2 gated only after sibling 1's near miss (not accepted, paired_gain > 0)."""
    near = [g for g in groups if len(g) >= 2 and g[0]["v"] != "ACCEPT" and g[0]["gain"] > 0]
    k = sum(g[1]["v"] == "ACCEPT" for g in near)
    metrics["L1.referee_policy.pr_accept_j2_after_near_miss"] = common.rate_metric(k, len(near))


def run(n: int, cells: tuple[str, ...] = CELLS, n_workers: int | None = None) -> dict[str, Any]:
    me = mdes()
    l13_streams = math.ceil(n / (L_SIBLINGS * 0.9)) + 5
    l2_runs = max(1, math.ceil(n / L2_PROPOSALS))
    tasks: list[tuple] = []
    for cell in cells:
        if cell in ("L1", "L3"):
            total, size, fn = l13_streams, 10, cache_chunk
        elif cell == "L2":
            total, size, fn = l2_runs, 4, cache_chunk
        elif cell in COLD_CELLS:
            total, size, fn = n, 250, cold_chunk
        else:
            total, size, fn = n, 500, batch_chunk
        tasks += [(fn, (cell, a, min(total, a + size), me)) for a in range(0, total, size)]
    got = pmap(_call, tasks, n_workers)
    plain: dict[str, dict[str, list]] = {}
    groups: dict[str, list] = {}
    for cell, a, part in sorted(got, key=lambda t: (CELLS.index(t[0]), t[1])):
        if cell in CACHE_CELLS:
            groups.setdefault(cell, []).extend(part)
        else:
            d = plain.setdefault(cell, {"code": [], "pairs": [], "calls": []})
            for k in d:
                d[k].append(part[k])
    metrics: dict[str, dict] = {}
    checks: dict[str, bool] = {}
    info: dict[str, Any] = {}
    for cell, d in plain.items():
        code, pairs, calls = (np.concatenate(d[k]) for k in ("code", "pairs", "calls"))
        rates(cell, code, pairs, calls, metrics)
        fa = float(np.mean(code == ACCEPT))
        if cell in FINITE_BAR:
            checks[f"{cell}.false_accept_le_bar"] = fa <= BAR
        if cell == "K5" or cell in ("B1_mde", "C1_mde"):
            checks[f"{cell}.false_futile_le_bar"] = float(np.mean(code == FUTILE)) <= FUT_BAR
    for cell, gs in groups.items():
        info[cell] = cache_metrics(cell, gs, n if cell in ("L1", "L3") else None, metrics, checks)
        if cell == "L1":
            referee_policy(gs, metrics)
    return {"metrics": metrics, "checks": checks, "mde": me, "cache_cells": info}


def _call(task: tuple) -> Any:
    fn, args = task
    return fn(args)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m bench.n0v2", description="N0-v2: null calibration of mode auto.")
    ap.add_argument("--smoke", type=int, default=None, help="N gates per cell, to a temp dir")
    ap.add_argument("--out", help="directory for N0v2.json (default results/, or a temp dir with --smoke)")
    argv = list(sys.argv[1:] if argv is None else argv)
    args = ap.parse_args(argv)
    if args.smoke is None:
        common.require_clean()
    n = args.smoke or GATES
    out = Path(args.out) if args.out else (Path(tempfile.mkdtemp(prefix="n0v2-smoke-")) if args.smoke else common.RESULTS)
    r = run(n)
    passed = all(r["checks"].values())
    config = {"gates_per_cell": n, "max_pairs": MAX_PAIRS, "cells": list(CELLS), "route": ROUTE, "mde": r["mde"],
              "mde_source": "planner MDE of the known law, planner seed 305 (EXACT pi_n; BET-FIXED and T make_plan)",
              "discordance": DISCORDANCE, "sd": SD, "bar": BAR, "futility_bar": FUT_BAR,
              "b2_true_delta": 0.03 * (0.1 - 0.9), "cache_cells": r["cache_cells"],
              "l": {"siblings": L_SIBLINGS, "horizon": N_F, "pool": L_POOL, "l2_parents": L2_PARENTS,
                    "l2_proposals": L2_PROPOSALS},
              "rng": "numpy default_rng([301, cell_index, gate_index]), cell order as in cells",
              "smoke": args.smoke is not None, "checks": r["checks"]}
    saved, common.RESULTS = common.RESULTS, out
    try:
        path = common.write_result("N0v2", config=config, seeds=[SEED, PLAN_SEED], n=n * len(CELLS),
                                   metrics=r["metrics"], pass_bar=PASS_BAR, passed=passed,
                                   command=COMMAND if args.smoke is None else shlex.join(
                                       ["python", "-m", "bench.n0v2", *argv]), allow_dirty=args.smoke is not None)
    finally:
        common.RESULTS = saved
    for cell in CELLS:
        m = r["metrics"].get(f"{cell}.false_accept_rate") or r["metrics"].get(f"{cell}.accept_rate")
        if m:
            fut = r["metrics"][f"{cell}.futile_rate"]["value"]
            print(f"N0v2 {cell}: accept {m['value']:.4f}, futile {fut:.4f}, mean pairs "
                  f"{r['metrics'][f'{cell}.mean_pairs']['value']:.1f}", file=sys.stderr)
    failed = [k for k, v in r["checks"].items() if not v]
    print(f"N0v2 {'PASS' if passed else 'FAIL'}: {len(r['checks']) - len(failed)} of {len(r['checks'])} checks"
          + (f"; failed {failed}" if failed else "") + f"; wrote {path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
