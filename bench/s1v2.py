"""S1-v2 (bench/STATEMENT.md): greedy optimizer simulation, seed 303.

    heavy-slot run -- .venv/bin/python -m bench.s1v2        # 1,000 runs x 200 edits per law; results/S1v2.json
    .venv/bin/python -m bench.s1v2 --smoke 6                 # 6 runs per law (pilot 3), to a temp dir

Laws: `continuous` (paired difference sd 0.25, v0.1.0 S1) and `binary` (incumbent accuracy from 0.60; row (case u,
seed): parent correct iff u < p_P, child iff u' < p_C, u' = u w.p. 0.7 else fresh; effects scaled by 4/3; confirm pool
500 cases per incumbent stream). Arms share proposals and seeds within a run: naive (20-row minibatch, store the
selection mean), v0.1 (sequential gate, store incumbent + paired_gain), v0.2 (gate(mode="auto") zero-config: the
history plan `planner.frozen_plan` from the run's own ledger, MDE futility, cache on; store incumbent + stored_gain),
v0.2-nocache, naive_matched (minibatch from a 50-run v0.2 pilot so mean total calls match; pilot seeds not reused).
Selection calls count the child's minibatch rows; a cached parent score costs 0 gate calls.

RNG: numpy default_rng([303, law, run, stream]) with stream 0 effects, 1 selection, 2 confirm rows; pilot runs use
run index 100,000 + r. Bootstrap for ratios: 10,000 resamples of runs, seed 7, percentile interval.
"""

from __future__ import annotations

import argparse
import math
import shlex
import shutil
import sys
import tempfile
import warnings
from pathlib import Path
from typing import Any

import numpy as np

from ams_gate.auto import planner
from ams_gate.gate import gate
from bench import common
from bench.n0 import gate_arrays, mean_metric, pmap

SEED = 303
RUNS, PILOT_RUNS, PILOT_BASE = 1_000, 50, 100_000
EDITS = 200
MINIBATCH = 20
NOISE_SD = 0.25
P0 = 0.60
POOL = 500
LAWS = ("continuous", "binary")
ARMS = ("naive", "v0.1", "v0.2", "v0.2-nocache", "naive_matched")
BOOT, BOOT_SEED = 10_000, 7
COLS = ("false_keeps", "final_true", "bar_inflation", "selection_calls", "gate_pairs", "gate_calls", "total_calls",
        "gates", "null_gated", "null_accepts", "kept")
PASS_BAR = (
    "per law: S1-P1 v0.2 vs naive fewer false keeps and higher final true score (95% CIs of the paired mean "
    "differences exclude 0); S1-P2 v0.2/v0.1 gate calls per gate, upper 95% bootstrap bound <= 0.60; S1-P3 lower 95% "
    "bound of v0.2 - v0.1 final true score >= -0.10 x the v0.1 mean; S1-P4 v0.2 false ACCEPTs among gated null edits "
    "<= 0.05 + 2 MC SE"
)
COMMAND = "heavy-slot run -- .venv/bin/python -m bench.s1v2"


def effects(law: str, rng: np.random.Generator) -> np.ndarray:
    k = 4.0 / 3.0 if law == "binary" else 1.0
    u = rng.random(EDITS)
    pos, neg = rng.uniform(0.01 * k, 0.06 * k, EDITS), rng.uniform(-0.06 * k, -0.01 * k, EDITS)
    return np.where(u < 0.85, 0.0, np.where(u < 0.95, pos, neg))


class BinaryWorld:
    """Coupled rows of one confirm stream: u per (case, seed), u' per (child, case, seed), memoized."""

    def __init__(self, rng: np.random.Generator):
        self.rng = rng
        self.u: dict[tuple[str, int], float] = {}
        self.uc: dict[tuple[str, str, int], float] = {}
        self.p: dict[str, float] = {}
        self.incumbent = "P0"  # the current parent, whatever its name (an accepted child becomes the parent)

    def score(self, cand: str, case: str, seed: int) -> float:
        u = self.u.setdefault((case, seed), float(self.rng.random()))
        if cand == self.incumbent:  # STATEMENT S1-v2: the parent is correct iff u < p_P
            return float(u < self.p[cand])
        key = (cand, case, seed)
        if key not in self.uc:
            self.uc[key] = u if self.rng.random() < 0.7 else float(self.rng.random())
        return float(self.uc[key] < self.p[cand])


def run_one(task: tuple[str, str, int, int]) -> dict[str, float]:
    """One run of one arm: (law, arm, run index, minibatch size). The T route's contract warning is expected here."""
    from ams_gate.auto.tpath import AsymptoticContractWarning

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", AsymptoticContractWarning)
        return _run_one(task)


def _run_one(task: tuple[str, str, int, int]) -> dict[str, float]:
    law, arm, r, m = task
    li = LAWS.index(law)
    eff = effects(law, np.random.default_rng([SEED, li, r, 0]))
    sel_rng = np.random.default_rng([SEED, li, r, 1])
    conf_rng = np.random.default_rng([SEED, li, r, 2])
    v02 = arm in ("v0.2", "v0.2-nocache")
    gated_arm = arm in ("v0.1", "v0.2", "v0.2-nocache")
    sd = tempfile.mkdtemp(prefix="s1v2-") if v02 else None
    world = BinaryWorld(conf_rng) if law == "binary" else None
    cases = [f"c{i}" for i in range(POOL)]
    p_true = P0 if law == "binary" else 0.0  # binary: absolute accuracy; continuous: relative true score
    stored = p_true
    parent = "P0"
    row = dict.fromkeys(COLS, 0.0)
    try:
        for j in range(EDITS):
            if law == "binary":
                p_c = min(0.99, max(0.01, p_true + float(eff[j])))
                delta = p_c - p_true
                sel = float((sel_rng.random(m) < p_c).mean())
            else:
                delta = float(eff[j])
                p_c = p_true + delta
                sel = p_c + NOISE_SD / math.sqrt(m) * float(sel_rng.standard_normal())
            row["selection_calls"] += m
            if sel <= stored:
                continue
            if gated_arm:
                child = f"C{j}"
                if law == "binary":
                    assert world is not None
                    world.p[parent], world.p[child] = p_true, p_c
                    world.incumbent = parent
                if arm == "v0.1":
                    if law == "binary":
                        assert world is not None
                        pr = np.array([world.score(parent, c, 0) for c in cases[:200]])
                        ch = np.array([world.score(child, c, 0) for c in cases[:200]])
                        world.u.clear()
                    else:
                        pr, ch = np.zeros(200), delta + NOISE_SD * conf_rng.standard_normal(200)
                    v = gate_arrays(pr, ch, mode="sequential")
                    calls = v.evals
                    gain = v.paired_gain
                else:
                    outcome = "binary" if law == "binary" else "unbounded"
                    rt = "EXACT" if law == "binary" else "T"
                    pl = planner.frozen_plan(sd, parent, rt, pool=POOL)
                    if law == "binary":
                        assert world is not None
                        if arm == "v0.2-nocache":
                            world.u.clear()  # uncached: every gate draws the parent fresh, as v0.1 does (no reuse)
                        ev = world.score
                    else:
                        d = delta + NOISE_SD * conf_rng.standard_normal(POOL)

                        def ev(cand: str, case: str, seed: int, d=d, child=child) -> float:
                            return float(d[int(case[1:])]) if cand == child else 0.0
                    v = gate(ev, parent=parent, child=child, cases=cases, outcome=outcome, plan=pl,
                             cache=arm == "v0.2", parent_id=f"{parent}", eval_id=f"bench.s1v2.{law}",
                             cache_root=sd, state_dir=sd, stream_seed=j)
                    calls = v.calls
                    gain = v.stored_gain if v.verdict == "ACCEPT" else None
                row["gates"] += 1
                row["gate_pairs"] += v.n
                row["gate_calls"] += calls
                if delta == 0.0:
                    row["null_gated"] += 1
                    row["null_accepts"] += v.verdict == "ACCEPT"
                if v.verdict != "ACCEPT":
                    continue
                stored += float(gain)  # type: ignore[arg-type]
                parent = child
            else:
                stored = sel
            p_true = p_c
            row["kept"] += 1
            row["false_keeps"] += delta <= 0
            row["final_true"] += delta
    finally:
        if sd:
            shutil.rmtree(sd, ignore_errors=True)
    row["bar_inflation"] = stored - p_true
    row["total_calls"] = row["selection_calls"] + row["gate_calls"]
    return row


def col(rows: list[dict], name: str) -> np.ndarray:
    return np.array([x[name] for x in rows], dtype=float)


def boot_ratio(num_a: np.ndarray, den_a: np.ndarray, num_b: np.ndarray, den_b: np.ndarray) -> tuple[float, float, float]:
    """(ratio, lo, hi) of (sum num_a / sum den_a) / (sum num_b / sum den_b), runs resampled jointly (paired)."""
    def ratio(ix: Any) -> np.ndarray:
        return (num_a[ix].sum(-1) / den_a[ix].sum(-1)) / (num_b[ix].sum(-1) / den_b[ix].sum(-1))

    n = num_a.size
    rng = np.random.default_rng(BOOT_SEED)
    reps = np.concatenate([ratio(rng.integers(0, n, (1000, n))) for _ in range(BOOT // 1000)])
    est = float(ratio(np.arange(n)))
    return est, float(np.percentile(reps, 2.5)), float(np.percentile(reps, 97.5))


def run(runs: int, pilot_runs: int) -> dict[str, Any]:
    metrics: dict[str, dict] = {}
    checks: dict[str, bool] = {}
    sizes: dict[str, dict[str, int]] = {}
    for law in LAWS:
        pilot = pmap(run_one, [(law, "v0.2", PILOT_BASE + r, MINIBATCH) for r in range(pilot_runs)])
        m_match = max(1, round(float(col(pilot, "total_calls").mean()) / EDITS))
        sz = {"naive": MINIBATCH, "v0.1": MINIBATCH, "v0.2": MINIBATCH, "v0.2-nocache": MINIBATCH,
              "naive_matched": m_match}
        sizes[law] = sz
        got = pmap(run_one, [(law, arm, r, sz[arm]) for arm in ARMS for r in range(runs)])
        rows = {arm: got[i * runs:(i + 1) * runs] for i, arm in enumerate(ARMS)}
        for arm in ARMS:
            for c in ("false_keeps", "final_true", "bar_inflation", "selection_calls", "gate_pairs", "gate_calls",
                      "total_calls", "gates", "kept"):
                metrics[f"{law}.{arm}.{c}"] = mean_metric(col(rows[arm], c))
            ft = col(rows[arm], "final_true")
            metrics[f"{law}.{arm}.calls_per_true_score"] = common.metric(
                float(col(rows[arm], "total_calls").sum() / ft.sum()) if ft.sum() > 0 else float("nan"), n=runs)
            if arm != "naive" and arm != "naive_matched":
                g = col(rows[arm], "gates").sum()
                metrics[f"{law}.{arm}.gate_calls_per_gate"] = common.metric(
                    float(col(rows[arm], "gate_calls").sum() / g) if g else float("nan"), n=int(g))
                ng, na = int(col(rows[arm], "null_gated").sum()), int(col(rows[arm], "null_accepts").sum())
                metrics[f"{law}.{arm}.null_false_accept"] = common.rate_metric(na, ng)
        v2, v1, nv = rows["v0.2"], rows["v0.1"], rows["naive"]
        dfk = mean_metric(col(v2, "false_keeps") - col(nv, "false_keeps"))
        dft = mean_metric(col(v2, "final_true") - col(nv, "final_true"))
        metrics[f"{law}.P1.false_keeps_v02_minus_naive"], metrics[f"{law}.P1.final_true_v02_minus_naive"] = dfk, dft
        checks[f"{law}.S1-P1"] = (dfk["ci_high"] is not None and dfk["ci_high"] < 0 and dft["ci_low"] is not None
                                  and dft["ci_low"] > 0)
        est, lo, hi = boot_ratio(col(v2, "gate_calls"), col(v2, "gates"), col(v1, "gate_calls"), col(v1, "gates"))
        metrics[f"{law}.P2.gate_calls_per_gate_ratio"] = common.metric(est, lo, hi, runs)
        checks[f"{law}.S1-P2"] = hi <= 0.60
        est, lo, hi = boot_ratio(col(v2, "gate_calls"), np.ones(runs), col(v1, "gate_calls"), np.ones(runs))
        metrics[f"{law}.total_gate_calls_ratio"] = common.metric(est, lo, hi, runs)
        dt = mean_metric(col(v2, "final_true") - col(v1, "final_true"))
        metrics[f"{law}.P3.final_true_v02_minus_v01"] = dt
        checks[f"{law}.S1-P3"] = dt["ci_low"] is not None and dt["ci_low"] >= -0.10 * float(col(v1, "final_true").mean())
        ng, na = int(col(v2, "null_gated").sum()), int(col(v2, "null_accepts").sum())
        checks[f"{law}.S1-P4"] = ng > 0 and na / ng <= 0.05 + 2 * math.sqrt(0.05 * 0.95 / ng)
        nc = rows["v0.2-nocache"]
        metrics[f"{law}.cache.gate_calls_v02_minus_nocache"] = mean_metric(col(v2, "gate_calls") - col(nc, "gate_calls"))
        metrics[f"{law}.matched.final_true_v02_minus_naive_matched"] = mean_metric(
            col(v2, "final_true") - col(rows["naive_matched"], "final_true"))
        metrics[f"{law}.null_false_accept_v02_minus_v01"] = common.metric(
            metrics[f"{law}.v0.2.null_false_accept"]["value"] - metrics[f"{law}.v0.1.null_false_accept"]["value"],
            n=ng)
    return {"metrics": metrics, "checks": checks, "sizes": sizes}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m bench.s1v2", description="S1-v2: greedy optimizer simulation.")
    ap.add_argument("--smoke", type=int, default=None, help="N runs per law (pilot N/2), to a temp dir")
    ap.add_argument("--out", help="directory for S1v2.json (default results/, or a temp dir with --smoke)")
    argv = list(sys.argv[1:] if argv is None else argv)
    args = ap.parse_args(argv)
    if args.smoke is None:
        common.require_clean()
    runs = args.smoke or RUNS
    pilot = max(2, args.smoke // 2) if args.smoke else PILOT_RUNS
    out = Path(args.out) if args.out else (Path(tempfile.mkdtemp(prefix="s1v2-smoke-")) if args.smoke else common.RESULTS)
    r = run(runs, pilot)
    passed = all(r["checks"].values())
    config = {"runs": runs, "pilot_runs": pilot, "edits": EDITS, "minibatch": MINIBATCH, "noise_sd": NOISE_SD,
              "binary_start": P0, "confirm_pool": POOL, "arms": list(ARMS), "minibatch_sizes": r["sizes"],
              "bootstrap": {"resamples": BOOT, "seed": BOOT_SEED, "interval": "percentile 2.5 to 97.5"},
              "rng": "numpy default_rng([303, law, run, stream]); pilot runs 100,000 + r",
              "smoke": args.smoke is not None, "checks": r["checks"]}
    saved, common.RESULTS = common.RESULTS, out
    try:
        path = common.write_result("S1v2", config=config, seeds=[SEED, BOOT_SEED], n=runs, metrics=r["metrics"],
                                   pass_bar=PASS_BAR, passed=passed,
                                   command=COMMAND if args.smoke is None else shlex.join(
                                       ["python", "-m", "bench.s1v2", *argv]), allow_dirty=args.smoke is not None)
    finally:
        common.RESULTS = saved
    failed = [k for k, v in r["checks"].items() if not v]
    print(f"S1v2 {'PASS' if passed else 'FAIL'}: {len(r['checks']) - len(failed)} of {len(r['checks'])} checks"
          + (f"; failed {failed}" if failed else "") + f"; wrote {path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
