"""results/R1.json and results/R2.json from the logs (both `passed: null`: reported whatever they show)."""

from __future__ import annotations

import json
import sys
from collections import Counter

import numpy as np

from ams_gate import EvalRecord, gate
from ams_gate.stats.core import clustered_se
from bench.common import metric, rate_metric, write_result
from bench.n0 import mean_metric
from bench.r1r2 import data, looks
from bench.r1r2.executor import CLEAN_ENV, FLAGS, MAX_IN_FLIGHT, read_jsonl
from bench.r1r2.run import (
    ARMS,
    CONFIRM_MAX_PAIRS,
    MAX_METRIC_CALLS,
    R1_LOGS,
    R2_LOGS,
    R2_RUNS,
    TASK_FILE,
    heldout_seeds,
)

R1_BAR = ("reported whatever it shows: shares of accepted naive candidates that replicate (paired test gain >= +1"
          " case-clustered SE), are worse (<= -1 SE) or noise, with Wilson CIs and n; AMS published 22% / 71% /"
          " remainder beside them, unchecked")
R2_BAR = ("reported whatever the sign: per arm, mean over runs with CI of final held-out gain, edits kept, GEPA metric"
          " calls and gate calls")


def classify(gain: float, se: float) -> str:
    """STATEMENT R1: replicate >= +1 SE, worse <= -1 SE, else noise; a zero gain is noise even at zero SE."""
    if gain > 0 and gain >= se:
        return "replicate"
    if gain < 0 and gain <= -se:
        return "worse"
    return "noise"


def candidate_stats(row: dict) -> dict:
    pairs = row["pairs"]  # [case, seed, parent score, child score], seed-major
    d = np.array([ch - p for _, _, p, ch in pairs], dtype=float)
    cases = {c: i for i, c in enumerate(dict.fromkeys(c for c, _, _, _ in pairs))}
    idx = np.array([cases[c] for c, _, _, _ in pairs], dtype=np.int64)
    gain, se = float(d.mean()), clustered_se(d, idx)
    records = [EvalRecord(cand, c, s, "confirm", score)
               for c, s, p, ch in pairs for cand, score in (("parent", p), ("child", ch))]
    v = gate(records=records)  # STATEMENT gate defaults: max_pairs 200 of the 210 re-score pairs, seed-major
    return {"run": row["run"], "index": row["index"], "gain": gain, "se": se, "class": classify(gain, se),
            "verdict": v.verdict, "gate_n": v.n, "pairs": len(pairs)}


def throughput(paths: list) -> dict:
    rows = [r for p in paths for r in read_jsonl(p) if "secs" in r]
    if not rows:
        return {"calls": 0}
    span = max(r["ts"] for r in rows) - min(r["ts"] - r["secs"] for r in rows)
    return {"calls": len(rows), "wall_minutes": round(span / 60, 1), "calls_per_min": round(len(rows) / (span / 60), 2),
            "mean_call_secs": round(float(np.mean([r["secs"] for r in rows])), 2),
            "retried_calls": sum(1 for r in rows if r.get("attempts", 1) > 1)}


def quota_readings(path) -> list[dict]:
    return [{"ts": r["ts"], "left": r["left"], "low": r["low"]} for r in read_jsonl(path) if r.get("kind") == "quota"]


def common_config() -> dict:
    task = json.loads(TASK_FILE.read_text(encoding="utf-8"))
    return {
        "task": task["task"], "pilot_accuracy": task["pilot_accuracy"], "split_sizes": task["split_sizes"],
        "split_seed": task["split_seed"], "seed_instruction": data.SEED_INSTRUCTION,
        "executor": {"command": "claude -p " + " ".join(f'"{f}"' if f == "" else f for f in FLAGS),
                     "max_in_flight": MAX_IN_FLIGHT, "env": CLEAN_ENV, "cwd": "an empty folder", "prompt": "stdin"},
        "scoring": "exact match after whitespace and case normalisation",
        "seed_labels": "per run r: held-out and R1 re-score pairs at 100r+1..100r+3 (shared by both arms of run r),"
                       " gate pairs of run r at 1,000,000 r + the hook's fresh seed (+ the run's label_offset after a"
                       " resume, past every label it scored); pilot at 0",
        "ran_on": looks.ran_on(),  # per runner step: HEAD, last commit touching ams_gate/, uncommitted changes
    }


def write_r1(command: str) -> None:
    rows = read_jsonl(R1_LOGS / "rescore_pairs.jsonl")
    if not rows:
        raise SystemExit("no re-scored candidates in results/logs/R1/rescore_pairs.jsonl")
    stats = [candidate_stats(r) for r in rows]
    n = len(stats)
    classes = Counter(s["class"] for s in stats)
    verdicts = Counter(s["verdict"] for s in stats)
    metrics = {f"share.{c}": rate_metric(classes[c], n) for c in ("replicate", "noise", "worse")}
    for v in ("ACCEPT", "REJECT", "NOISE"):
        metrics[f"gate.{v}"] = metric(float(verdicts[v]), n=n)
    metrics["mean_gain"] = mean_metric(np.array([s["gain"] for s in stats]))
    runs = sorted({s["run"] for s in stats})
    config = {
        **common_config(),
        "runs": runs,
        "candidates": stats,
        "classification": "paired gain on the test cases x the run's 3 held-out labels vs case-clustered SE:"
                          " replicate >= +1 SE, worse <= -1 SE, else noise",
        "gate": {"mode": "sequential", "alpha": 0.05, "min_gain": 0.0, "max_pairs": 200,
                 "batch": 10, "min_pairs": 20, "data": "offline, the re-score pairs in seed-major order"},
        "parent_cache": "parent scores cached per (candidate, case, seed label): candidates of one run that share a"
                        " parent share its scores, and a run's seed-instruction scores are those of its R2 held-out",
        "ams_finding3_published": {"replicate": 0.22, "noise": 0.71, "checked": False,
                                   "note": "AMS Finding 3 logs are not public; context only"},
        "throughput": throughput([R1_LOGS / "rescore.jsonl"]),
        "quota": quota_readings(R1_LOGS / "quota.jsonl"),
        "gate_looks": looks.audit_r1(),
    }
    seeds = sorted({s for r in runs for s in heldout_seeds(r)})
    out = write_result("R1", config=config, seeds=seeds, n=n, metrics=metrics, pass_bar=R1_BAR,
                       passed=None, logs="results/logs/R1/", command=command)
    print(f"R1: n {n}; replicate {classes['replicate']}, noise {classes['noise']}, worse {classes['worse']};"
          f" gate {dict(verdicts)} -> {out}", file=sys.stderr)


def write_r2(command: str) -> None:
    metrics: dict[str, dict] = {}
    per_run: dict[str, list] = {}
    seeds: set[int] = set()
    done = {arm: {json.loads(p.read_text(encoding="utf-8"))["run"]: json.loads(p.read_text(encoding="utf-8"))
                  for p in sorted(R2_LOGS.glob(f"{arm}-run*.json"))} for arm in ARMS}
    both = [r for r in R2_RUNS if all(r in done[a] and "heldout" in done[a][r] for a in ARMS)]
    for arm in ARMS:  # the runs both arms finished: a floor drop is symmetric
        docs = [done[arm][r] for r in both]
        if not docs:
            continue
        seeds.update(d["run"] for d in docs)
        gate_calls = [d["calls"].get("confirm", 0) for d in docs]
        gate_pairs = [sum(r["verdict"]["n"] for r in read_jsonl(R2_LOGS / "gate_verdicts.jsonl")
                          if r["arm"] == arm and r["run"] == d["run"]) for d in docs]
        for name, xs in (
            ("heldout_gain", [d["heldout"]["gain"] for d in docs]),
            ("best_test_score", [d["heldout"]["best_score"] for d in docs]),
            ("edits_kept", [d["edits_kept"] for d in docs]),
            ("gepa_metric_calls", [d["gepa_metric_calls"] for d in docs]),
            ("gate_calls", gate_calls),
            ("gate_pairs", gate_pairs),
        ):
            metrics[f"{arm}.{name}"] = mean_metric(np.array(xs, dtype=float))
        per_run[arm] = [{k: d[k] for k in ("run", "edits_kept", "best_idx", "gepa_metric_calls", "calls", "heldout",
                                           "val_aggregate_scores", "gate_verdicts") if k in d} for d in docs]
    if not per_run:
        raise SystemExit("no finished R2 runs in results/logs/R2/")
    seed_scores = {d["run"]: (d["heldout"]["seed_score"], d["heldout"]["pairs"]) for v in per_run.values() for d in v}
    metrics["seed_instruction.test_score"] = mean_metric(np.array([s for s, _ in seed_scores.values()]))
    config = {
        **common_config(),
        "gepa": {"version": "0.1.4", "max_metric_calls": MAX_METRIC_CALLS, "use_merge": False,
                 "task_lm": "claude-haiku-5-5", "reflection_lm": "claude-haiku-5-5", "other_options": "default"},
        "ams_gate_arm": {"split": "confirm",
                         "seed_labels": "hook seed s of run r (fresh per gate, from r + 1): 1,000,000 r + s",
                         "max_pairs": CONFIRM_MAX_PAIRS,
                         "other": "gate defaults", "hook": "ams_gate.integrations.gepa"},
        "gate_looks": looks.audit_r2(),
        "heldout": "GEPA's best (val aggregate) minus the seed instruction on the test cases x the run's 3 held-out"
                   " labels; seed_instruction.test_score is its mean over runs",
        "gate_calls": "executor calls for the ams-gate arm's confirm pairs (fresh labels per gate: nothing reused"
                      " across gates)",
        "gate_pairs": "pairs the gate used, summed over its verdicts in the run",
        "ci": "mean +- 1.96 SE over runs (n = runs per arm)" + ("" if all(len(v) > 1 for v in per_run.values())
                                                                  else "; one run gives no interval (null bounds)"),
        "floors": read_jsonl(R2_LOGS / "floors.jsonl"),
        "runs_reported": "runs both arms finished: " + str(both),
        "runs": per_run,
        "throughput": throughput([R2_LOGS / f for f in ("gepa.jsonl", "reflection.jsonl", "confirm.jsonl",
                                                         "test.jsonl")]),
        "quota": quota_readings(R2_LOGS / "quota.jsonl"),
    }
    n = sum(len(v) for v in per_run.values())
    out = write_result("R2", config=config, seeds=sorted(seeds), n=n, metrics=metrics, pass_bar=R2_BAR, passed=None,
                       logs="results/logs/R2/", command=command)
    for arm, docs in per_run.items():
        g = metrics[f"{arm}.heldout_gain"]
        lo = "" if g["ci_low"] is None else f" (CI {g['ci_low']:+.3f} to {g['ci_high']:+.3f})"
        print(f"R2 {arm}: held-out gain {g['value']:+.3f}{lo}, edits kept {metrics[f'{arm}.edits_kept']['value']:.1f}"
              f" over {len(docs)} runs", file=sys.stderr)
    print(f"R2 -> {out}", file=sys.stderr)
