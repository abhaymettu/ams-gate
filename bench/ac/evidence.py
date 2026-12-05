"""Shared evidence-pipeline helpers for the AC corpus, shadow rows and enforce lock."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ams_gate.contracts import EvalRecord
from ams_gate.prescreen.types import PreScreenInput
from bench.ac.loop import read_jsonl

CORPUS_FILE = "corpus.jsonl"
SHADOW_FILE = "shadow.jsonl"
ENFORCE_LOCK_FILE = "prescreen.enforce.lock.json"
MARGIN_FILE = "margin.json"
TAU_CANDIDATES = (0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95, 0.99)
LOOP = "loop"


def corpus_rows(log_root: str | Path) -> list[dict[str, Any]]:
    return read_jsonl(Path(log_root) / CORPUS_FILE)


def shadow_rows(log_root: str | Path) -> list[dict[str, Any]]:
    return read_jsonl(Path(log_root) / SHADOW_FILE)


def write_jsonl_atomic(path: str | Path, rows: list[dict[str, Any]]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, sort_keys=True, allow_nan=False) + "\n")
    tmp.replace(path)


def records_from_json(rows: list[dict[str, Any]]) -> tuple[EvalRecord, ...]:
    return tuple(EvalRecord.from_dict(row) for row in rows)


def prescreen_input(row: dict[str, Any]) -> PreScreenInput:
    """The corpus row in the exact seam type Stage-0 reads."""
    return PreScreenInput(
        candidate_text=str(row["candidate_text"]),
        parent_text=str(row["parent_text"]),
        diff=str(row["diff"]),
        task_brief=str(row["task_brief"]),
        kind="code",
        case_targets=tuple(str(x) for x in row["case_targets"]),
        selection=records_from_json(row["selection"]),
        traces=tuple(str(x) for x in row["traces"]),
    )


def stable_row_id(row: dict[str, Any], index: int) -> str:
    """Content-addressed id with the corpus index kept for collision-free replays."""
    import hashlib

    parts = [str(row.get(k, "")) for k in ("source", "task", "run_seed", "iteration", "parent_text", "candidate_text")]
    digest = hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:16]
    return f"ac{index:05d}-{digest}"


def validate_shadow_alignment(corpus: list[dict[str, Any]], shadow: list[dict[str, Any]]) -> None:
    if len(corpus) != len(shadow):
        raise ValueError(f"shadow row count {len(shadow)} does not match corpus row count {len(corpus)}")
    for i, (c, s) in enumerate(zip(corpus, shadow, strict=True)):
        if int(s.get("row_index", -1)) != i:
            raise ValueError(f"shadow row {i} has row_index {s.get('row_index')!r}")
        for key in ("source", "task", "run_seed", "iteration", "split", "heldout_label"):
            if s.get(key) != c.get(key):
                raise ValueError(f"shadow row {i} disagrees with corpus on {key}")


def joined_rows(log_root: str | Path) -> list[dict[str, Any]]:
    """Corpus rows with their shadow screen attached, checked row by row."""
    corpus = corpus_rows(log_root)
    shadow = shadow_rows(log_root)
    validate_shadow_alignment(corpus, shadow)
    return [{**c, "shadow": s} for c, s in zip(corpus, shadow, strict=True)]


def jev_drop(shadow: dict[str, Any], tau: float) -> bool:
    """The Stage-0b decision at an arbitrary locked tau, recomputed from the stored score."""
    if shadow.get("jev_status") != "ok":
        return False
    score = shadow.get("max_score")
    return isinstance(score, (int, float)) and not isinstance(score, bool) and float(score) >= float(tau)


def jev_answered(shadow: dict[str, Any]) -> bool:
    """Jev returned a valid answer for this row. A row it never answered was not screened: it cannot count as a good
    edit Jev kept (FRR, n_good), though it still counts as junk Jev missed (recall)."""
    return shadow.get("jev_status") == "ok"


def lint_drop(shadow: dict[str, Any]) -> bool:
    return shadow.get("lint_action") == "DROP"


def pipeline_drop(shadow: dict[str, Any], tau: float) -> bool:
    return lint_drop(shadow) or jev_drop(shadow, tau)


def loop_row(row: dict[str, Any]) -> bool:
    return row.get("source") == LOOP


def planted_class(row: dict[str, Any]) -> str | None:
    source = str(row.get("source", ""))
    return source.split(":", 1)[1] if source.startswith("planted:") else None


def selection_gain(row: dict[str, Any]) -> float:
    parent: list[float] = []
    child: list[float] = []
    for rec in row.get("selection", []):
        if rec.get("split") != "selection":
            continue
        if rec.get("candidate") == "parent":
            parent.append(float(rec["score"]))
        elif rec.get("candidate") == "child":
            child.append(float(rec["score"]))
    if not parent or not child:
        raise ValueError("corpus row has no paired selection records")
    return float(sum(child) / len(child) - sum(parent) / len(parent))


def load_json(path: str | Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def enforce_lock(log_root: str | Path) -> dict[str, Any]:
    return load_json(Path(log_root) / ENFORCE_LOCK_FILE)


def frozen_lock_sha(lock: dict[str, Any]) -> str:
    """The sha the enforce runs recorded. A ship rule of "failed" is a verdict written into the lock after those runs
    (G2 to G4 scored on them), so it is left out of the hash; "pending" and "passed" are frozen with the lock."""
    import copy

    from ams_gate.prescreen.lock import lock_sha256

    doc = copy.deepcopy(lock)
    ev = doc.get("shadow_evidence")
    if isinstance(ev, dict) and ev.get("ship_rule") == "failed":
        del ev["ship_rule"]
    return lock_sha256(doc)
