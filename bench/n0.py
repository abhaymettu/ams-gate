"""N0: null calibration (bench/STATEMENT.md). Run: `heavy-slot run -- .venv/bin/python -m bench.n0`.

Also holds the simulation helpers K1 and S1 share: a live-mode gate over score arrays, per-gate seeding, a process
pool. Every gate draws its data from `default_rng([seed, cell, gate_index])`, so any prefix of a cell replays alone.
"""

from __future__ import annotations

import math
import os
import sys
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import numpy as np

from ams_gate import gate
from bench.common import metric, rate_metric, write_result

SEED = 101
GATES = 10_000
N_CASES = 200
MAX_PAIRS = 200
MODES = ("sequential", "fixed")
SCORES = ("normal", "bernoulli")
REPLAY = 100  # gates per cell whose counts are stored for tests/test_bench.py
CODE = {"ACCEPT": 0, "REJECT": 1, "NOISE": 2, "UNDISCRIMINATED": 3}
PASS_BAR = (
    "every cell's false-accept rate <= 0.05 + 2 sqrt(0.05 x 0.95 / 10000)"
)
THRESHOLD = 0.05 + 2 * math.sqrt(0.05 * 0.95 / GATES)
COMMAND = "heavy-slot run -- .venv/bin/python -m bench.n0"

CASES = [str(i) for i in range(N_CASES)]


def gate_arrays(parent: np.ndarray, child: np.ndarray, **kw: Any):
    """Live-mode gate where case i scores parent[i] and child[i] (one seed per case)."""

    def evaluate(candidate: str, case: str, seed: int) -> float:
        return float((child if candidate == "child" else parent)[int(case)])

    return gate(evaluate, cases=CASES[: len(child)], **kw)


def workers() -> int:
    raw = os.environ.get("HEAVY_CORES")
    if raw:
        try:
            return max(1, int(raw))
        except ValueError:
            pass
    return max(1, min(8, (os.cpu_count() or 2) - 2))


def pmap(fn: Callable, tasks: Sequence, n_workers: int | None = None) -> list:
    """Map in a process pool (serial when one worker), results in task order."""
    n_workers = workers() if n_workers is None else n_workers
    if n_workers <= 1 or len(tasks) <= 1:
        return [fn(t) for t in tasks]
    with ProcessPoolExecutor(max_workers=n_workers) as ex:
        return list(ex.map(fn, tasks, chunksize=1))


def chunks(n_cells: int, n: int, size: int = 500) -> list[tuple[int, int, int]]:
    return [(c, a, min(n, a + size)) for c in range(n_cells) for a in range(0, n, size)]


def null_scores(scores: str, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    if scores == "normal":
        case_effect = rng.standard_normal(N_CASES)
        return case_effect + rng.standard_normal(N_CASES), case_effect + rng.standard_normal(N_CASES)
    return (rng.random(N_CASES) < 0.5).astype(float), (rng.random(N_CASES) < 0.5).astype(float)


def cells() -> list[tuple[str, str]]:
    return [(m, s) for m in MODES for s in SCORES]


def run_chunk(task: tuple[int, int, int]) -> tuple[int, int, np.ndarray, np.ndarray]:
    cell, a, b = task
    mode, scores = cells()[cell]
    codes = np.empty(b - a, dtype=np.int8)
    pairs = np.empty(b - a, dtype=np.int32)
    for j, i in enumerate(range(a, b)):
        parent, child = null_scores(scores, np.random.default_rng([SEED, cell, i]))
        v = gate_arrays(parent, child, mode=mode, max_pairs=MAX_PAIRS)
        codes[j], pairs[j] = CODE[v.verdict], v.n
    return cell, a, codes, pairs


def collect(results: list, n_cells: int, n: int) -> tuple[np.ndarray, np.ndarray]:
    codes = np.empty((n_cells, n), dtype=np.int8)
    pairs = np.empty((n_cells, n), dtype=np.int32)
    for cell, a, c, p in results:
        codes[cell, a : a + len(c)] = c
        pairs[cell, a : a + len(p)] = p
    return codes, pairs


def replay_counts(codes: np.ndarray, pairs: np.ndarray) -> dict[str, int]:
    return {"accept": int((codes == 0).sum()), "reject": int((codes == 1).sum()), "pairs_sum": int(pairs.sum())}


def mean_metric(x: np.ndarray) -> dict:
    x = np.asarray(x, dtype=float)
    m = float(x.mean())
    if x.size < 2:
        return metric(m, None, None, int(x.size))  # one value gives no interval
    half = 1.959963984540054 * float(x.std(ddof=1)) / math.sqrt(x.size)
    return metric(m, m - half, m + half, int(x.size))


def main(n: int = GATES) -> int:
    codes, pairs = collect(pmap(run_chunk, chunks(len(cells()), n)), len(cells()), n)
    metrics: dict[str, dict] = {}
    replay: dict[str, dict] = {}
    cell_pass: dict[str, bool] = {}
    for ci, (mode, scores) in enumerate(cells()):
        key = f"{mode}.{scores}"
        acc = int((codes[ci] == 0).sum())
        metrics[f"{key}.false_accept_rate"] = rate_metric(acc, n)
        metrics[f"{key}.reject_rate"] = rate_metric(int((codes[ci] == 1).sum()), n)
        metrics[f"{key}.mean_pairs"] = mean_metric(pairs[ci])
        replay[key] = replay_counts(codes[ci, :REPLAY], pairs[ci, :REPLAY])
        cell_pass[key] = acc / n <= THRESHOLD
    passed = all(cell_pass.values())
    config = {
        "gates_per_cell": n,
        "cases": N_CASES,
        "max_pairs": MAX_PAIRS,
        "gate": {"alpha": 0.05, "min_gain": 0.0, "batch": 10, "min_pairs": 20},
        "cells": [f"{m}.{s}" for m, s in cells()],
        "scores": {
            "normal": "parent = u_c + e1, child = u_c + e2; u_c, e1, e2 iid N(0, 1)",
            "bernoulli": "parent, child iid Bernoulli(0.5)",
        },
        "rng": "numpy default_rng([seed, cell_index, gate_index]), cell order as in cells",
        "threshold": THRESHOLD,
        "cell_pass": cell_pass,
        "replay": {"gates": REPLAY, "cells": replay},
    }
    out = write_result("N0", config=config, seeds=[SEED], n=n * len(cells()), metrics=metrics, pass_bar=PASS_BAR,
                       passed=passed, command=COMMAND)
    for ci, (mode, scores) in enumerate(cells()):
        key = f"{mode}.{scores}"
        fa = metrics[f"{key}.false_accept_rate"]
        print(f"N0 {key}: false accept {fa['value']:.4f} (CI {fa['ci_low']:.4f} to {fa['ci_high']:.4f}),"
              f" mean pairs {metrics[f'{key}.mean_pairs']['value']:.1f}", file=sys.stderr)
    print(f"N0 passed: {passed} (bar {THRESHOLD:.5f}) -> {out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
