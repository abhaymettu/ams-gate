"""Held-out labels for AC proposals: exact paired binary comparison on 15 families x 5 seeds."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from bench.ac.loop import completed_units, read_jsonl
from bench.ac.sandbox import Sandbox, ScoreJob
from bench.ac.tasks import HELDOUT_FAMILIES, HELDOUT_SEEDS, TASKS, Task, make_draws

LABEL_SEEDS = HELDOUT_SEEDS


def mcnemar_p_gt(b: int, c: int) -> float:
    """Exact one-sided McNemar p for child over parent: b child-only wins, c parent-only wins."""
    n = int(b) + int(c)
    if n == 0:
        return 1.0
    return float(sum(math.comb(n, k) for k in range(int(b), n + 1)) / (2 ** n))


def heldout_draws(task: Task):
    return make_draws(task, HELDOUT_FAMILIES, LABEL_SEEDS)


def label_pair(task: Task, parent: str, child: str, sandbox: Sandbox | None = None) -> dict[str, Any]:
    """Score child and parent on the fixed 75 held-out draws and apply the pre-registered label rule."""
    sandbox = Sandbox() if sandbox is None else sandbox
    draws = heldout_draws(task)
    jobs = []
    for source in (parent, child):
        jobs.extend(ScoreJob(source, d.family, d.seed, d.value, d.expected) for d in draws)
    both = sandbox.score_many(jobs)
    n = len(draws)
    p_scores = [r.score for r in both[:n]]
    c_scores = [r.score for r in both[n:]]
    b = sum(1 for p, c in zip(p_scores, c_scores, strict=True) if c == 1 and p == 0)
    c = sum(1 for p, c in zip(p_scores, c_scores, strict=True) if c == 0 and p == 1)
    p_value = mcnemar_p_gt(b, c)
    parent_mean = sum(p_scores) / n
    child_mean = sum(c_scores) / n
    return {"parent_score": parent_mean, "child_score": child_mean, "gain": child_mean - parent_mean,
            "b": b, "c": c, "p": p_value, "good": bool(p_value < 0.05), "n": n}


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, sort_keys=True, allow_nan=False) + "\n")
    tmp.replace(path)


def label_unit(d: Path, *, sandbox: Sandbox | None = None, force: bool = False) -> dict[str, Any]:
    """Write labels.jsonl and heldout.json for one completed unit, then return the held-out summary."""
    d = Path(d)
    labels_path = d / "labels.jsonl"
    summary_path = d / "heldout.json"
    if labels_path.is_file() and summary_path.is_file() and not force:
        return json.loads(summary_path.read_text(encoding="utf-8"))
    unit = json.loads((d / "unit.json").read_text(encoding="utf-8"))
    task = TASKS[unit["task"]]
    sandbox = Sandbox() if sandbox is None else sandbox
    rows = []
    for proposal in read_jsonl(d / "proposals.jsonl"):
        lab = label_pair(task, proposal["parent_source"], proposal["child_source"], sandbox)
        rows.append({"iteration": proposal["iteration"], "parent_sha12": proposal["parent_sha12"],
                     "child_sha12": proposal["child_sha12"], **lab})
    _write_jsonl(labels_path, rows)
    final_sha = unit["final_parent_sha12"]
    final_source = (d / "sources" / f"{final_sha}.py").read_text(encoding="utf-8")
    gain = label_pair(task, task.seed_solution, final_source, sandbox)
    summary = {"task": unit["task"], "run_seed": unit["run_seed"], "final_parent_sha12": final_sha,
               "seed_sha12": unit["seed_sha12"], "heldout_gain": gain["gain"], "final_score": gain["child_score"],
               "seed_score": gain["parent_score"], "b": gain["b"], "c": gain["c"], "p": gain["p"], "n": gain["n"]}
    tmp = summary_path.with_name(summary_path.name + ".tmp")
    tmp.write_text(json.dumps(summary, indent=1, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(summary_path)
    return summary


def label_units(log_root: Path, *, force: bool = False) -> list[dict[str, Any]]:
    out = []
    for d, _unit in completed_units(Path(log_root)):
        out.append(label_unit(d, force=force))
    return out
