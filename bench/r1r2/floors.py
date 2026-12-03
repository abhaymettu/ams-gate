"""STATEMENT quota and time floors for R2 and the R1 re-score; every decision is a line in results/logs/R2/floors.jsonl.

Order (STATEMENT Common): first R2 drops to 2 runs per arm, then R1 re-scores fewer candidates. Triggers: either
Claude account under 15% of its week left (quota-watch), or R2 plus the R1 re-score projecting to finish after
07:30 PT on 2026-12-03 (the STATEMENT's time) at the measured call throughput.

The naive arm runs 1 to 3 (1 and 2 under the quota floor). The ams-gate arm runs 1 and 2, then run 3 only if, measured
on what ran, ams-gate run 3 plus the R1 re-score fits before the deadline. R2 reports the runs both arms finished, so a
drop is symmetric (naive run 3 still feeds R1). Projection, in executor calls:
- ams-gate run: the mean logged calls of the finished ams-gate runs (GEPA, reflections, gate pairs, held-out);
- naive run (runs 4 to 6): the mean logged calls of the finished naive runs;
- R1 re-score: the exact count of (candidate, case, seed label) test scores not yet cached for the accepted candidates
  and their parents.
Throughput: this process's executor once it has 50 calls, else the pilot's wall-clock rate.
"""

from __future__ import annotations

import json
import time
from collections.abc import Sequence
from datetime import datetime
from zoneinfo import ZoneInfo

from bench.r1r2.executor import CallLog, Executor, quota_left, read_jsonl, under_quota_floor
from bench.r1r2.run import R1_LOGS, R2_LOGS, Scorer, accepted, heldout_seeds, task_splits

DEADLINE = datetime(2026, 12, 3, 7, 30, tzinfo=ZoneInfo("America/Los_Angeles")).timestamp()
RESCORE_CALLS_PER_CANDIDATE = 420  # before any is measured: 210 pairs, parent and child
EXTRA_RUNS_BELOW = 40  # STATEMENT R1: naive runs 4 to 6 when fewer than 40 candidates were accepted
_log = CallLog(R2_LOGS / "floors.jsonl")


def record(step: str, decision: str, **why: object) -> None:
    _log.write(kind="floor", step=step, decision=decision, **why)


def pilot_rate() -> float:
    rows = read_jsonl(R1_LOGS / "pilot.jsonl")
    span = max(r["ts"] for r in rows) - min(r["ts"] - r["secs"] for r in rows)
    return len(rows) / (span / 60)


def rate(ex: Executor) -> float:
    """Calls per minute."""
    return ex.throughput() if ex.calls >= 50 else pilot_rate()


def naive_runs() -> list[dict]:
    return arm_runs("naive")


def run_calls(doc: dict) -> int:
    test = sum(1 for r in read_jsonl(R2_LOGS / "test.jsonl") if r.get("arm") == doc["arm"] and r.get("run") == doc["run"])
    return sum(doc["calls"].values()) + test


def minutes_left() -> float:
    return (DEADLINE - time.time()) / 60


def quota_low(step: str) -> bool:
    left = quota_left()
    low = under_quota_floor(left)
    if not left:
        record(step, "quota unreadable: treated as not low", left=left)
    return low


def quota_runs(step: str, runs: Sequence[int]) -> list[int]:
    """All runs, or the first 2 under the quota floor."""
    runs = list(runs)
    if quota_low(step):
        record(step, f"runs {runs[:2]}", trigger="quota", left=quota_left())
        return runs[:2]
    record(step, f"runs {runs}", trigger=None)
    return runs


def arm_runs(arm: str) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(R2_LOGS.glob(f"{arm}-run*.json"))]


def rescore_calls(scorer: Scorer, runs: Sequence[int]) -> int:
    """Executor calls the R1 re-score of `runs` still needs: test scores not cached, each counted once."""
    _, sp = task_splits()
    need = set()
    for run, _, child, parent in accepted(runs):
        for cid in (parent, child):
            for s in heldout_seeds(run):
                for e in sp["test"]:
                    key = (cid, e.id, s, "test")
                    if key not in scorer.cache:
                        need.add(key)
    return len(need)


def third_ams_run(scorer: Scorer) -> bool:
    """Time and quota floor for ams-gate run 3, measured on the finished runs."""
    step = "r2 ams-gate run 3"
    if quota_low(step):
        record(step, "skip: R2 reports runs 1 and 2 of both arms", trigger="quota", left=quota_left())
        return False
    ams = arm_runs("ams-gate")
    per_ams = sum(run_calls(d) for d in ams) / len(ams)
    naive = [d["run"] for d in naive_runs()]
    r1 = rescore_calls(scorer, naive)
    r = rate(scorer.ex)
    need, left = (per_ams + r1) / r, minutes_left()
    why = {"per_ams_run_calls": round(per_ams), "rescore_calls": r1, "calls_per_min": round(r, 2),
           "projected_min": round(need), "minutes_to_deadline": round(left)}
    if need > left:
        record(step, "skip: R2 reports runs 1 and 2 of both arms", trigger="time", **why)
        return False
    record(step, "run", trigger=None, **why)
    return True


def extra_naive_runs(scorer: Scorer) -> list[int]:
    """STATEMENT R1: naive runs 4 to 6 when fewer than 40 candidates were accepted, if the floors allow all of it."""
    docs = naive_runs()
    n_acc = len(accepted([d["run"] for d in docs]))
    step = "r1 extra naive runs"
    if n_acc >= EXTRA_RUNS_BELOW or not docs:
        record(step, "none", accepted=n_acc)
        return []
    if quota_low(step):
        record(step, "none", trigger="quota", accepted=n_acc, left=quota_left())
        return []
    per_naive = sum(run_calls(d) for d in docs) / len(docs)
    per_candidate = rescore_calls(scorer, [d["run"] for d in docs]) / max(1, n_acc)
    r = rate(scorer.ex)
    calls = 3 * per_naive + rescore_calls(scorer, [d["run"] for d in docs]) + 3 * (n_acc / len(docs)) * per_candidate
    need, left = calls / r, minutes_left()
    why = {"accepted": n_acc, "projected_min": round(need), "minutes_to_deadline": round(left),
           "calls_per_min": round(r, 2)}
    if need > left:
        record(step, "none", trigger="time", **why)
        return []
    record(step, "runs [4, 5, 6]", trigger=None, **why)
    return [4, 5, 6]


class RescoreFloor:
    """Checked before each re-scored candidate: stop under the quota floor or when the next candidate would end past
    the deadline (per-candidate minutes measured on the candidates done so far, else 420 calls at `rate`)."""

    def __init__(self, ex: Executor) -> None:
        self.ex = ex
        self.t0 = time.time()
        self.done = 0

    def stop(self, low: bool) -> bool:
        if low:
            record("r1 rescore", f"stop after {self.done}", trigger="quota", left=quota_left())
            return True
        per = ((time.time() - self.t0) / 60 / self.done if self.done
               else RESCORE_CALLS_PER_CANDIDATE / rate(self.ex))
        if per > minutes_left():
            record("r1 rescore", f"stop after {self.done}", trigger="time", per_candidate_min=round(per, 1),
                   minutes_to_deadline=round(minutes_left()))
            return True
        return False
