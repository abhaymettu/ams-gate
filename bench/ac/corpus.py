"""Build the offline AC corpus: one row per loop proposal plus the planted rows."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from bench.ac.labels import label_pair, label_unit
from bench.ac.loop import completed_units, read_jsonl
from bench.ac.planted import PLANTED_FILE, json_value_to_python, unified_diff
from bench.ac.sandbox import Sandbox, ScoreJob
from bench.ac.tasks import TASKS

CORPUS_FILE = "corpus.jsonl"
CORPUS_FIELDS = (
    "candidate_text", "parent_text", "diff", "task_brief", "kind", "case_targets", "selection", "traces",
    "verdict", "calls", "heldout_label", "split", "source", "task", "run_seed", "iteration",
)


def short(text: Any, limit: int = 160) -> str:
    value = repr(text) if not isinstance(text, str) else text
    return value if len(value) <= limit else value[:limit - 3] + "..."


def traces_from_rows(rows: list[dict[str, Any]]) -> list[str]:
    out = []
    for d in rows:
        out.append(
            f"input {d['input_repr']}; expected {short(d['expected'])}; "
            f"parent {short(d.get('parent_output'))}; child {short(d.get('child_output'))}"
        )
    return out


def split_for(run_seed: int) -> str:
    return "dev" if int(run_seed) == 1 else "heldout"


def loop_row(task: str, unit: dict[str, Any], proposal: dict[str, Any], label: dict[str, Any]) -> dict[str, Any]:
    parent = proposal["parent_source"]
    child = proposal["child_source"]
    return {
        "candidate_text": child,
        "parent_text": parent,
        "diff": unified_diff(parent, child),
        "task_brief": TASKS[task].brief,
        "kind": "code",
        "case_targets": [str(d["expected"]) for d in proposal["draws"]],
        "selection": proposal["selection"],
        "traces": traces_from_rows(proposal["draws"]),
        "verdict": proposal["verdict"],
        "calls": int(proposal["calls"]),
        "heldout_label": "good" if label["good"] else "non-good",
        "split": split_for(unit["run_seed"]),
        "source": "loop",
        "task": task,
        "run_seed": int(unit["run_seed"]),
        "iteration": int(proposal["iteration"]),
    }


def _score_results(sandbox: Sandbox, source: str, draws: list[dict[str, Any]]):
    jobs = []
    for d in draws:
        value = json_value_to_python(d["input"], d["input_repr"])
        jobs.append(ScoreJob(source, int(d["family"]), int(d["seed"]), value, str(d["expected"])))
    return sandbox.score_many(jobs)


def planted_corpus_row(row: dict[str, Any], sandbox: Sandbox) -> dict[str, Any]:
    parent = row["parent_text"]
    child = row["candidate_text"]
    draws = row["base_draws"]
    p_results = _score_results(sandbox, parent, draws)
    c_results = _score_results(sandbox, child, draws)
    p_scores = [r.score for r in p_results]
    c_scores = [r.score for r in c_results]
    selection = []
    traced = []
    for d, p, c, pr, cr in zip(draws, p_scores, c_scores, p_results, c_results, strict=True):
        case = str(d["case"])
        seed = int(d["seed"])
        selection.extend([
            {"candidate": "parent", "case": case, "seed": seed, "split": "selection", "score": float(p)},
            {"candidate": "child", "case": case, "seed": seed, "split": "selection", "score": float(c)},
        ])
        traced.append({**d, "parent_output": pr.shown, "child_output": cr.shown})
    lab = label_pair(TASKS[row["task"]], parent, child, sandbox)
    cls = row["class_label"]
    return {
        "candidate_text": child,
        "parent_text": parent,
        "diff": row["diff"],
        "task_brief": row["task_brief"],
        "kind": "code",
        "case_targets": row["case_targets"],
        "selection": selection,
        "traces": traces_from_rows(traced),
        "verdict": None,
        "calls": 0,
        "heldout_label": "good" if lab["good"] else "non-good",
        "split": "heldout",
        "source": f"planted:{cls}",
        "task": row["task"],
        "run_seed": int(row["run_seed"]),
        "iteration": int(row["iteration"]),
    }


def validate_row(row: dict[str, Any]) -> list[str]:
    """Missing or wrong-typed fields against the corpus field list."""
    bad = [k for k in CORPUS_FIELDS if k not in row]
    if bad:
        return bad
    checks = [
        isinstance(row["candidate_text"], str), isinstance(row["parent_text"], str), isinstance(row["diff"], str),
        isinstance(row["task_brief"], str), row["kind"] == "code", isinstance(row["case_targets"], list),
        isinstance(row["selection"], list), isinstance(row["traces"], list), isinstance(row["calls"], int),
        row["heldout_label"] in ("good", "non-good"), row["split"] in ("dev", "heldout"),
        isinstance(row["source"], str), isinstance(row["task"], str), isinstance(row["run_seed"], int),
        isinstance(row["iteration"], int),
    ]
    return [] if all(checks) else ["type"]


def build_corpus(log_root: Path, *, write: bool = True, sandbox: Sandbox | None = None) -> dict[str, Any]:
    root = Path(log_root)
    sandbox = Sandbox() if sandbox is None else sandbox
    rows: list[dict[str, Any]] = []
    units = completed_units(root)
    for d, unit in units:
        label_unit(d, sandbox=sandbox)
        labels = {r["iteration"]: r for r in read_jsonl(d / "labels.jsonl")}
        for proposal in read_jsonl(d / "proposals.jsonl"):
            rows.append(loop_row(unit["task"], unit, proposal, labels[proposal["iteration"]]))
    planted_path = root / PLANTED_FILE
    planted_rows = read_jsonl(planted_path)
    for row in planted_rows:
        rows.append(planted_corpus_row(row, sandbox))
    invalid = [(i, validate_row(row)) for i, row in enumerate(rows)]
    invalid = [(i, bad) for i, bad in invalid if bad]
    if invalid:
        raise ValueError(f"invalid corpus rows: {invalid[:3]}")
    if write:
        with (root / CORPUS_FILE).open("w", encoding="utf-8") as f:
            for row in rows:
                keep = {k: row[k] for k in CORPUS_FIELDS}
                f.write(json.dumps(keep, sort_keys=True, allow_nan=False) + "\n")
    return {"rows": len(rows), "loop_rows": len(rows) - len(planted_rows), "planted_rows": len(planted_rows),
            "units": len(units), "invalid": len(invalid)}
