"""S0G8 (bench/STATEMENT-V03.md): audited-drop kill-switch simulation, seed 408.

    .venv/bin/python -m bench.g8                 # 1,000 bad and 1,000 honest runs, results/S0G8.json
    .venv/bin/python -m bench.g8 --smoke 20      # 20 runs per cell, to a temp dir

A rotation occurs exactly where an audited outcome is Stage-1 ACCEPT (x = 1). Pending outcomes fold only there. The
simulation counts a trip at the number of audited drops seen when the fold crosses E >= 20. Every step goes through
the production record_outcome and on_rotation on a scratch state directory, so S3 checks the shipped code.
"""

from __future__ import annotations

import argparse
import shlex
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np

from ams_gate.prescreen.killswitch import (
    RHO_BETS,
    TRIP_E,
    initial_state,
    is_tripped,
    load_state,
    on_rotation,
    record_outcome,
    save_state,
)
from bench import common

SEED = 408
RUNS = 1_000
T = 500
BAD_D = 0.269
HONEST_D = 0.042
RHO = 0.10
CELLS = {"bad": 0, "honest": 1}
PASS_BAR = (
    "bad screen trips within 100 audited drops in >= 80% of runs; honest screen trips by 500 in <= 5%; "
    "no kill-switch state change between rotations"
)
COMMAND = ".venv/bin/python -m bench.g8"


def one_run(d: float, run: int, cell: int, t: int = T) -> dict:
    """One run through the production kill switch: record_outcome parks each audited outcome on disk, on_rotation
    folds at a Stage-1 ACCEPT. S3 reads the stored state after every park: e-value, n and the trip bit must not move
    between rotations."""
    rng = np.random.default_rng([SEED, cell, run])
    xs = (rng.random(t) < d).astype(int)
    root = tempfile.mkdtemp(prefix="g8-")
    try:
        save_state(root, initial_state(0.10))
        trip_at = None
        midrotation_clean = True
        state = load_state(root)
        for i, x in enumerate(xs, 1):
            before = (int(state["n"]), float(state["e_value"]), bool(state["tripped"]))
            record_outcome(root, bool(x))
            state = load_state(root)
            if (int(state["n"]), float(state["e_value"]), bool(state["tripped"])) != before or is_tripped(root) != before[2]:
                midrotation_clean = False
            if int(x) == 1:
                state = on_rotation(root)
                if state["tripped"] and trip_at is None:
                    trip_at = i
                    break
        return {"trip_at": trip_at, "rotations": int(state["rotations"]), "folded": int(state["n"]),
                "e_value": float(state["e_value"]), "s3": midrotation_clean}
    finally:
        shutil.rmtree(root, ignore_errors=True)


def run(runs: int = RUNS, t: int = T) -> dict:
    out = {}
    for name, cell in CELLS.items():
        d = BAD_D if name == "bad" else HONEST_D
        rows = [one_run(d, r, cell, t) for r in range(runs)]
        out[name] = rows
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m bench.g8", description="S0G8: audit and kill-switch simulation.")
    ap.add_argument("--smoke", type=int, default=None, help="N runs per cell, to a temp dir")
    ap.add_argument("--out", help="directory for S0G8.json (default results/, or a temp dir with --smoke)")
    args = ap.parse_args(list(sys.argv[1:] if argv is None else argv))
    if args.smoke is None:
        common.require_clean()
    runs = args.smoke or RUNS
    outdir = Path(args.out) if args.out else (Path(tempfile.mkdtemp(prefix="g8-smoke-")) if args.smoke else common.RESULTS)
    rows = run(runs)
    bad100 = sum(r["trip_at"] is not None and r["trip_at"] <= 100 for r in rows["bad"])
    honest500 = sum(r["trip_at"] is not None and r["trip_at"] <= T for r in rows["honest"])
    s3 = all(r["s3"] for rows_ in rows.values() for r in rows_)
    metrics = {
        "bad.trip_within_100": common.rate_metric(bad100, runs),
        "honest.trip_by_500": common.rate_metric(honest500, runs),
        "bad.median_trip_at": common.metric(float(np.median([r["trip_at"] for r in rows["bad"] if r["trip_at"]])), n=runs),
        "honest.median_e_value": common.metric(float(np.median([r["e_value"] for r in rows["honest"]])), n=runs),
        "s3.no_state_change_between_rotations": common.metric(float(s3), n=2 * runs),
    }
    checks = {
        "bad.trip_within_100_ge_0.80": bad100 / runs >= 0.80,
        "honest.trip_by_500_le_0.05": honest500 / runs <= 0.05,
        "s3.no_state_change_between_rotations": s3,
    }
    passed = all(checks.values())
    saved, common.RESULTS = common.RESULTS, outdir
    try:
        path = common.write_result(
            "S0G8",
            config={"runs": runs, "T": T, "rho": RHO, "bad_d": BAD_D, "honest_d": HONEST_D,
                    "eps_drop": 0.10, "trip_e": TRIP_E, "bets": list(RHO_BETS), "cells": CELLS,
                    "smoke": args.smoke is not None, "checks": checks},
            seeds=[SEED], n=runs * 2, metrics=metrics, pass_bar=PASS_BAR, passed=passed,
            command=COMMAND if args.smoke is None else shlex.join(["python", "-m", "bench.g8", *sys.argv[1:]]),
            allow_dirty=args.smoke is not None,
        )
    finally:
        common.RESULTS = saved
    failed = [k for k, v in checks.items() if not v]
    print(f"S0G8 {'PASS' if passed else 'FAIL'}: bad<=100 {bad100}/{runs}, honest<=500 {honest500}/{runs}"
          + (f"; failed {failed}" if failed else "") + f"; wrote {path}", file=sys.stderr)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
