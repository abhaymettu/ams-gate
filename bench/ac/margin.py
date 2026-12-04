"""Write the frozen G5 non-inferiority margin from held-out shadow-run gains."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from ams_gate.prescreen.store import atomic_write_json
from bench.ac.evidence import MARGIN_FILE
from bench.ac.labels import label_unit
from bench.ac.loop import LOG_ROOT, completed_units
from bench.ac.sandbox import Sandbox


def stratified_between_run_se(gains: list[dict[str, Any]]) -> float:
    """Standard error of the mean of task means, using the pooled within-task run variance."""
    by_task: dict[str, list[float]] = {}
    for row in gains:
        by_task.setdefault(str(row["task"]), []).append(float(row["heldout_gain"]))
    if not by_task or any(len(xs) < 2 for xs in by_task.values()):
        raise ValueError("margin needs at least two held-out shadow runs per task")
    terms = []
    for xs in by_task.values():
        mean = sum(xs) / len(xs)
        var = sum((x - mean) ** 2 for x in xs) / (len(xs) - 1)
        terms.append(var / len(xs))
    return math.sqrt(sum(terms) / (len(by_task) ** 2))


def shadow_gain_rows(log_root: str | Path, *, sandbox: Sandbox | None = None) -> list[dict[str, Any]]:
    root = Path(log_root)
    rows = []
    for d, unit in completed_units(root):
        if int(unit["run_seed"]) not in (2, 3, 4):
            continue
        rows.append(label_unit(d, sandbox=sandbox))
    rows.sort(key=lambda r: (str(r["task"]), int(r["run_seed"])))
    return rows


def write_margin(log_root: str | Path = LOG_ROOT, *, sandbox: Sandbox | None = None) -> dict[str, Any]:
    root = Path(log_root)
    path = root / MARGIN_FILE
    if path.exists():
        raise FileExistsError(f"refusing to overwrite existing {MARGIN_FILE}")
    rows = shadow_gain_rows(root, sandbox=sandbox)
    se = stratified_between_run_se(rows)
    margin = 1.96 * se
    doc = {
        "version": "ac-margin-1",
        "margin": margin,
        "between_run_se": se,
        "multiplier": 1.96,
        "method": "per-task between-run variance; standard error of the mean of task means",
        "runs": [{"task": r["task"], "run_seed": int(r["run_seed"]), "heldout_gain": float(r["heldout_gain"])}
                 for r in rows],
    }
    atomic_write_json(path, doc)
    return doc


def main(args: Any) -> int:
    doc = write_margin(args.log_root or LOG_ROOT)
    print(json.dumps({k: v for k, v in doc.items() if k != "runs"}, sort_keys=True))
    return 0
