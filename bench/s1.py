"""S1: greedy optimizer simulation (bench/STATEMENT.md). Run: `heavy-slot run -- .venv/bin/python -m bench.s1`.

One run proposes 200 edits, each a child of the current incumbent. The selection score of a child is the incumbent's
true score plus the edit's true effect plus the mean of m paired-difference noises (sd 0.25 each). The seed
instruction starts with stored score = true score = 0. Arms share the run's edits and selection noise (common random
numbers, paired by run seed); only `ams-gate` draws confirm data.
"""

from __future__ import annotations

import math
import sys

import numpy as np

from bench.common import metric, write_result
from bench.n0 import gate_arrays, mean_metric, pmap

SEED = 301
SEED_PILOT = 302
RUNS = 1_000
PILOT_RUNS = 50
EDITS = 200
MINIBATCH = 20
NOISE_SD = 0.25
CONFIRM_PAIRS = 200  # gate defaults: max_pairs 200, so at most 200 fresh confirm cases
ARMS = ("naive", "ams-gate", "naive_matched")
REPLAY_RUNS = 3
PASS_BAR = (
    "ams-gate versus naive, paired by run seed: fewer false keeps and higher final true score, each 95% CI of the"
    " mean paired difference excluding 0; ams-gate versus naive_matched reported whatever the sign"
)
COMMAND = "heavy-slot run -- .venv/bin/python -m bench.s1"


def edit_effects(rng: np.random.Generator) -> np.ndarray:
    u = rng.random(EDITS)
    pos = rng.uniform(0.01, 0.06, EDITS)
    neg = rng.uniform(-0.06, -0.01, EDITS)
    return np.where(u < 0.85, 0.0, np.where(u < 0.95, pos, neg))


def run_one(task: tuple[int, int, str, int]) -> dict[str, float]:
    """One run of one arm: (seed, run index, arm, minibatch size)."""
    seed, r, arm, m = task
    effects = edit_effects(np.random.default_rng([seed, r, 0]))
    z_sel = np.random.default_rng([seed, r, 1]).standard_normal(EDITS)
    confirm_rng = np.random.default_rng([seed, r, 2])
    zero = np.zeros(CONFIRM_PAIRS)
    true = stored = 0.0
    false_keeps = kept = gates = accepts = 0
    evals = 0
    for j in range(EDITS):
        delta = float(effects[j])
        sel_mean = true + delta + NOISE_SD / math.sqrt(m) * float(z_sel[j])
        evals += m
        if sel_mean <= stored:
            continue
        if arm == "ams-gate":
            d = delta + NOISE_SD * confirm_rng.standard_normal(CONFIRM_PAIRS)
            v = gate_arrays(zero, d, mode="sequential")
            evals += v.evals
            gates += 1
            if v.verdict != "ACCEPT":
                continue
            accepts += 1
            stored += v.paired_gain
        else:
            stored = sel_mean
        true += delta
        kept += 1
        false_keeps += delta <= 0
    return {"false_keeps": false_keeps, "final_true": true, "bar_inflation": stored - true, "evals": evals,
            "kept": kept, "gates": gates, "gate_accepts": accepts}


def run_arm(seed: int, runs: range, arm: str, m: int) -> list[dict[str, float]]:
    return pmap(run_one, [(seed, r, arm, m) for r in runs])


def paired_metric(a: np.ndarray, b: np.ndarray) -> dict:
    return mean_metric(np.asarray(a, dtype=float) - np.asarray(b, dtype=float))


def col(rows: list[dict[str, float]], name: str) -> np.ndarray:
    return np.array([row[name] for row in rows], dtype=float)


def matched_minibatch(pilot: list[dict[str, float]]) -> int:
    return max(1, round(float(col(pilot, "evals").mean()) / EDITS))


def main(runs: int = RUNS) -> int:
    pilot = run_arm(SEED_PILOT, range(PILOT_RUNS), "ams-gate", MINIBATCH)
    m_matched = matched_minibatch(pilot)
    sizes = {"naive": MINIBATCH, "ams-gate": MINIBATCH, "naive_matched": m_matched}
    rows = {arm: run_arm(SEED, range(runs), arm, sizes[arm]) for arm in ARMS}

    metrics: dict[str, dict] = {}
    for arm in ARMS:
        for name in ("false_keeps", "final_true", "bar_inflation", "evals", "kept"):
            metrics[f"{arm}.{name}"] = mean_metric(col(rows[arm], name))
    for name in ("gates", "gate_accepts"):
        metrics[f"ams-gate.{name}"] = mean_metric(col(rows["ams-gate"], name))
    for other in ("naive", "naive_matched"):
        for name in ("false_keeps", "final_true", "bar_inflation", "evals"):
            metrics[f"diff.ams-gate_minus_{other}.{name}"] = paired_metric(col(rows["ams-gate"], name),
                                                                            col(rows[other], name))
    metrics["pilot.ams-gate.evals"] = mean_metric(col(pilot, "evals"))
    metrics["naive_matched.minibatch"] = metric(float(m_matched), n=PILOT_RUNS)

    fk = metrics["diff.ams-gate_minus_naive.false_keeps"]
    ft = metrics["diff.ams-gate_minus_naive.final_true"]
    checks = {"fewer_false_keeps": fk["ci_high"] < 0, "higher_final_true": ft["ci_low"] > 0}
    passed = all(checks.values())
    config = {
        "runs": runs,
        "edits": EDITS,
        "effects": "0 w.p. 0.85; Uniform(0.01, 0.06) w.p. 0.10; Uniform(-0.06, -0.01) w.p. 0.05",
        "noise_sd": NOISE_SD,
        "minibatch": sizes,
        "pilot": {"runs": PILOT_RUNS, "seed": SEED_PILOT, "arm": "ams-gate",
                  "rule": "naive_matched minibatch = round(mean pilot evals per run / 200)"},
        "start": "seed instruction: stored score = true score = 0",
        "evals": "selection: m child evals per edit; ams-gate adds the gate's evaluate calls (2 per confirm pair)",
        "gate": {"mode": "sequential", "alpha": 0.05, "min_gain": 0.0, "max_pairs": CONFIRM_PAIRS, "batch": 10,
                 "min_pairs": 20},
        "rng": "edits default_rng([seed, run, 0]), selection noise [seed, run, 1] shared by all arms, confirm noise"
               " [seed, run, 2]",
        "checks": checks,
        "replay": {"runs": REPLAY_RUNS, "arms": {arm: rows[arm][:REPLAY_RUNS] for arm in ARMS}},
    }
    out = write_result("S1", config=config, seeds=[SEED, SEED_PILOT], n=runs, metrics=metrics, pass_bar=PASS_BAR,
                       passed=passed, command=COMMAND)
    for arm in ARMS:
        print(f"S1 {arm} (m {sizes[arm]}): false keeps {metrics[f'{arm}.false_keeps']['value']:.2f}, final true"
              f" {metrics[f'{arm}.final_true']['value']:+.4f}, bar inflation {metrics[f'{arm}.bar_inflation']['value']:+.4f},"
              f" evals {metrics[f'{arm}.evals']['value']:.0f}", file=sys.stderr)
    print(f"S1 ams-gate minus naive: false keeps {fk['value']:+.2f} (CI {fk['ci_low']:+.2f} to {fk['ci_high']:+.2f}),"
          f" final true {ft['value']:+.4f} (CI {ft['ci_low']:+.4f} to {ft['ci_high']:+.4f})", file=sys.stderr)
    print(f"S1 passed: {passed} -> {out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
