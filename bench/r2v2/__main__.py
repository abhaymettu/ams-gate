"""`python -m bench.r2v2 <step>` (bench/STATEMENT.md R2-v2).

    python -m bench.r2v2 replay-v2a                      R2-v2a table on stdout (no calls)
    heavy-slot run --max-s 40000 -- .venv/bin/python -m bench.r2v2 live --url http://HOST:PORT --gguf-sha256 HEX
                                                         every unit, Haiku and local, STATEMENT order and floors
    python -m bench.r2v2 live --models haiku             Haiku cells only (the local model needs --url)
    python -m bench.r2v2 write                           results/R2v2.json from the finished units' logs
    python -m bench.r2v2 live --smoke --out DIR          1 Haiku unit (dyck_languages, v0.2, run 1) at 60 metric
                                                         calls and 5 test cases, to DIR (dirty tree allowed)

Cells: the first 3 qualifying tasks per model from results/logs/R2v2/pilot_tasks.json (`python -m bench.r1r2
pilot-v2`; the local model's pilots first). Units run seed-major (runs 1, then 2, then 3; cell order; naive then
v0.2), `--jobs` at a time. Floors (STATEMENT Common), checked before each unit, logged to
results/logs/R2v2/floors.jsonl: when either Claude account shows under 15% of its week left, or the remaining units
project past the deadline in results/floors.jsonl (`{"r2v2_deadline": <epoch s>}`), the next cut applies: (1) Haiku
cells other than dyck_languages keep 2 runs per arm, (2) the third Haiku task is dropped, (3) local cells keep 2 runs.
Haiku x dyck_languages always runs 3. Needs AMS_GATE_BBH_DIR, AMS_GATE_GEPA_DIR, optionally AMS_GATE_EXEC_CWD.
"""

from __future__ import annotations

import argparse
import json
import shlex
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from bench import common
from bench.r1r2.executor import CallLog, Executor, LocalExecutor, quota_left, read_jsonl, under_quota_floor
from bench.r2v2 import live, replay

HAIKU = "claude-haiku-5-5"
DYCK = "dyck_languages"
EST_CALLS = {"naive": 720, "v0.2": 1100}  # STATEMENT compute estimate per run, until measured
EST_RATE = 45.0  # calls per minute (v0.1.0 R2), until measured
PASS_BAR = ("R2-P1: Haiku x dyck_languages mean v0.2 gate calls per run <= 0.60 x 1,353.3 = 812; R2-P2: pooled over "
            "cells, paired by (cell, run seed), held-out gain v0.2 - naive has a one-sided 95% lower bound > -0.03; "
            "R2-v2a reported")


def cells(log_root: Path) -> dict[str, list[str]]:
    doc = json.loads((log_root / "pilot_tasks.json").read_text(encoding="utf-8"))
    return {m: d["tasks"][:3] for m, d in doc.items()}


def deadline() -> float | None:
    rows = [r for r in read_jsonl(common.RESULTS / "floors.jsonl") if "r2v2_deadline" in r]
    return float(rows[-1]["r2v2_deadline"]) if rows else None


def allowed(model: str, task: str, run: int, tasks: dict[str, list[str]], cut: int) -> bool:
    haiku = model == HAIKU
    if haiku and task == DYCK:
        return True
    if haiku and cut >= 1 and run > 2:
        return False
    if haiku and cut >= 2 and len(tasks[model]) > 2 and task == tasks[model][2]:
        return False
    return not (not haiku and cut >= 3 and run > 2)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m bench.r2v2")
    sub = ap.add_subparsers(dest="step", required=True)
    sub.add_parser("replay-v2a")
    sub.add_parser("write")
    lv = sub.add_parser("live")
    lv.add_argument("--models", nargs="+", choices=("haiku", "local"), default=["haiku", "local"])
    lv.add_argument("--url", help="local: llama-server base URL (the lead starts the server)")
    lv.add_argument("--gguf-sha256", help="local: sha256 of the served GGUF")
    lv.add_argument("--name", default="local", help="local model label (as in pilot_tasks.json)")
    lv.add_argument("--jobs", type=int, default=2)
    lv.add_argument("--smoke", action="store_true")
    lv.add_argument("--out", help="results dir for --smoke")
    argv = list(sys.argv[1:] if argv is None else argv)
    args = ap.parse_args(argv)
    if args.step == "replay-v2a":
        r = replay.v2a()
        print(json.dumps({k: v for k, v in r.items() if k != "gates"}))
        return 0
    if args.step == "write":
        return write(argv)
    out = Path(args.out) if args.out else common.RESULTS
    if not args.smoke:
        common.require_clean()
    log_root = out / "logs" / "R2v2"
    tasks = cells(live.LOG_ROOT)
    floors = CallLog(log_root / "floors.jsonl")
    exs: dict[str, tuple[object, bool]] = {}
    if "haiku" in args.models:
        exs[HAIKU] = (Executor(), False)
    if "local" in args.models and not args.smoke:
        if not args.url or not args.gguf_sha256:
            print("bench.r2v2 live: the local model needs --url and --gguf-sha256", file=sys.stderr)
            return 2
        if args.name not in tasks:
            print(f"bench.r2v2 live: no pilot tasks for {args.name}: run `python -m bench.r1r2 pilot-v2 --model local`",
                  file=sys.stderr)
            return 2
        exs[args.name] = (LocalExecutor(args.url, gguf_sha256=args.gguf_sha256), True)
    units = [(m, t, a, r) for r in live.RUNS for m in exs for t in tasks.get(m, []) for a in live.ARMS]
    if args.smoke:
        units = [(HAIKU, DYCK, "v0.2", 1)]
    cut, t0, done_calls = 0, time.time(), 0
    floors.write(kind="start", units=len(units), quota=quota_left(), deadline=deadline(), smoke=args.smoke)

    def check(remaining: list) -> None:
        nonlocal cut
        left = quota_left()
        low = under_quota_floor(left)
        rate = done_calls / max(1e-9, (time.time() - t0) / 60) if done_calls >= 50 else EST_RATE
        eta = time.time() + 60 * sum(EST_CALLS[a] for _, _, a, _ in remaining) / rate
        dl = deadline()
        late = dl is not None and eta > dl
        if (low or late) and cut < 3:
            cut += 1
            floors.write(kind="cut", level=cut, quota=left, low=low, eta=round(eta), deadline=dl, late=late)

    pending = list(units)
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        while pending:
            check(pending)
            batch = [u for u in pending if allowed(u[0], u[1], u[3], tasks, cut)][: max(1, args.jobs)]
            pending = [u for u in pending if u not in batch and allowed(u[0], u[1], u[3], tasks, cut)]
            if not batch:
                break
            futs = [pool.submit(live.run_unit, exs[m][0], local=exs[m][1], model=m, task=t, arm=a, run=r,
                                log_root=log_root, max_metric_calls=60 if args.smoke else live.MAX_METRIC_CALLS,
                                test_limit=5 if args.smoke else None) for m, t, a, r in batch]
            for f, u in zip(futs, batch):
                doc = f.result()
                done_calls += doc["executor_calls"]
                floors.write(kind="unit", unit=list(u), calls=doc["executor_calls"], gain=doc["heldout_gain"])
                print(f"R2v2 {u}: kept {doc['edits_kept']}, gain {doc['heldout_gain']:+.3f}, "
                      f"{doc['executor_calls']} calls", file=sys.stderr, flush=True)
    if args.smoke:
        return write(argv, out=out)
    return 0


def write(argv: list[str], out: Path | None = None) -> int:
    smoke = out is not None
    out = out or common.RESULTS
    log_root = out / "logs" / "R2v2"
    units = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(log_root.glob("*/*/*-run*/unit.json"))]
    metrics, checks, n_runs = live.summarize(units)
    a = replay.v2a()
    rec = replay.replay_units(log_root)
    metrics["v2a.undetermined"] = common.rate_metric(a["undetermined"], a["n"])
    metrics["v2a.pairs_v02_decided"] = common.metric(float(a["pairs_v02"]), n=a["n"])
    metrics["v2a.pairs_v01"] = common.metric(float(a["pairs_v01"]), n=a["n"])
    metrics["v2a.pairs_v01_decided"] = common.metric(float(a["pairs_v01_decided"]), n=a["n"] - a["undetermined"])
    metrics["v2a.virtual_cached_parent_calls"] = common.metric(float(a["virtual_cached_parent"]), n=a["n"])
    config = {"cells": cells(live.LOG_ROOT), "runs": n_runs, "max_metric_calls": live.MAX_METRIC_CALLS,
              "max_pairs": live.MAX_PAIRS, "arms": list(live.ARMS), "v2a": {k: v for k, v in a.items()},
              "replay": rec, "floors": read_jsonl(log_root / "floors.jsonl")[-20:], "smoke": smoke,
              "checks": checks}
    saved, common.RESULTS = common.RESULTS, out
    try:
        path = common.write_result("R2v2", config=config, seeds=list(live.RUNS), n=len(units), metrics=metrics,
                                   pass_bar=PASS_BAR, passed=(all(checks.values()) if {"R2-P1", "R2-P2"} <= set(checks) else None),
                                   logs="results/logs/R2v2/" if not smoke else str(log_root),
                                   command=shlex.join(["python", "-m", "bench.r2v2", *argv]), allow_dirty=smoke)
    finally:
        common.RESULTS = saved
    print(f"R2v2: {len(units)} units, checks {checks}, replay {rec['changed']} changed {rec['undetermined']} "
          f"undetermined; {path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
