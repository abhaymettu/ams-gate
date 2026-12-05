"""Enforce-mode AC runner: one live loop unit under the frozen Stage-0 lock."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

from ams_gate.prescreen import make_screen
from ams_gate.prescreen.lint import LINT_VERSION
from ams_gate.prescreen.lock import (
    JEV_FIELDS,
    SHIP_DECISION_FILE,
    canonical_json,
    lock_document,
    lock_sha256,
    ship_decision,
    validate_lock,
)
from bench.ac.evidence import MARGIN_FILE, load_json
from bench.ac.labels import label_unit
from bench.ac.loop import LOG_ROOT, enforce_unit_dir, run_unit
from bench.ac.sandbox import Sandbox


def read_enforce_lock(path: str | Path) -> dict[str, Any]:
    doc = load_json(path)
    validate_lock(doc)
    if doc.get("mode") != "enforce" or "jev" not in doc.get("stages", []):
        raise ValueError("enforce lock must be a jev lock in enforce mode")
    return doc


def lock_kwargs(doc: dict[str, Any]) -> dict[str, Any]:
    return {key: copy.deepcopy(doc[key]) for key in JEV_FIELDS}


def screen_factory(lock_doc: dict[str, Any], *, transport: Any = None,
                   decision_dir: str | Path | None = None) -> tuple[Any, str]:
    """Make the per-unit screen factory, checking that reconstruction names the same frozen lock. Each unit's state dir
    gets a copy of the ship decision in decision_dir, so the screen's own ship check reads it."""
    if lock_doc.get("lint_version") != LINT_VERSION:  # the lint is code, not a lock field: no other version runs here
        raise ValueError(f"enforce lock records {lock_doc.get('lint_version')}; this tree runs {LINT_VERSION}, so it "
                         "cannot reconstruct that lock")
    kwargs = lock_kwargs(lock_doc)
    reconstructed = lock_document("jev", "enforce", **kwargs)
    expected = lock_sha256(lock_doc)
    if lock_sha256(reconstructed) != expected or canonical_json(reconstructed) != canonical_json(lock_doc):
        raise ValueError("enforce lock cannot be reconstructed by this prescreen lock version")

    def factory(state_dir: str | Path) -> Any:
        if decision_dir is not None:
            Path(state_dir).mkdir(parents=True, exist_ok=True)
            (Path(state_dir) / SHIP_DECISION_FILE).write_bytes((Path(decision_dir) / SHIP_DECISION_FILE).read_bytes())
        return make_screen("jev", mode="enforce", state_dir=state_dir, allow_egress="typesafe",
                           _transport=transport, **copy.deepcopy(kwargs))

    return factory, expected


def run_enforce_unit(task_name: str, run_seed: int, *, lock_path: str | Path, proposer: Any = None,
                     log_root: str | Path = LOG_ROOT, sandbox: Sandbox | None = None,
                     transport: Any = None) -> dict[str, Any]:
    """Run one enforce unit and compute its held-out labels with the same local evaluator as shadow units."""
    root = Path(log_root)
    if not (root / MARGIN_FILE).is_file():  # the statement freezes the G5 margin before the first enforce run
        raise FileNotFoundError("margin.json must exist before an enforce run; run python -m bench.ac margin")
    lock_doc = read_enforce_lock(lock_path)
    decision_dir = Path(lock_path).parent
    if ship_decision(decision_dir, lock_sha256(lock_doc)) != "passed":  # STATEMENT-V03 ship rule
        raise ValueError(f"an enforce run needs {SHIP_DECISION_FILE} beside the lock recording ship rule passed")
    factory, sha = screen_factory(lock_doc, transport=transport, decision_dir=decision_dir)
    sandbox = Sandbox() if sandbox is None else sandbox
    doc = run_unit(task_name, run_seed, proposer=proposer, log_root=root, sandbox=sandbox, enforce=True,
                   prescreen_factory=factory, prescreen_mode="enforce",
                   prescreen_meta={"mode": "enforce", "lock_sha256": sha, "audit": True})
    label_unit(enforce_unit_dir(root, task_name, run_seed), sandbox=sandbox)
    return doc


REPLAY_FIELDS = ("action", "stage", "status", "reason", "scores", "max_score", "audited", "trace_truncated")


def _recorded_transport(scores: dict[str, float]) -> Any:
    """Answer the replayed request with the Jev scores the run recorded (the run's answers were not stored)."""
    from ams_gate.prescreen.jev import MODEL_ID
    from ams_gate.prescreen.lock import canonical_json as cj

    def send(url: str, body: bytes, key: str, timeout_s: float) -> tuple[int, dict[str, str], bytes]:
        del url, key, timeout_s
        import json

        asked = json.loads(body.decode("utf-8"))["questions"]
        doc = {"model": MODEL_ID, "answers": {q: {"type": "noul", "noul": scores[q]} for q in asked},
               "usage": {"input_tokens": 0, "output_tokens": 0}}
        return 200, {}, cj(doc).encode("utf-8")

    return send


def replay_recorded(log_root: str | Path = LOG_ROOT) -> dict[str, Any]:
    """Bench-only replay of the recorded enforce runs under the frozen lock whose ship decision FAILED.

    The frozen AC enforce lock is kept byte for byte; ship-decision.json beside it records ship rule "failed" for its
    sha (G2, G3 and G4 failed), so the user-facing enforce path refuses it. This replay rebuilds every screened
    proposal's Stage-0 input from its logged rows, screens it on this tree with `_replay_failed_ship_lock`, answers
    Jev with the scores the run recorded, and compares the result with the recorded prescreen block. Every unit must
    name the lock file's own sha. The lock records the lint the runs used; this tree runs only its current lint, and
    the result names both (lint_reconstructed is False when they differ)."""
    import json
    import os
    import tempfile

    from bench.ac.corpus import loop_row
    from bench.ac.evidence import prescreen_input
    from bench.ac.tasks import TASKS

    root = Path(log_root)
    lock = read_enforce_lock(root / "prescreen.enforce.lock.json")
    want = lock_sha256(lock)
    if ship_decision(root, want) != "failed":
        raise ValueError("replay_recorded replays a lock whose ship decision failed; ship-decision.json does not "
                         f"record ship rule failed for lock {want}")
    rows_out: list[dict[str, Any]] = []
    old_key = os.environ.get("TYPESAFE_API_KEY")
    os.environ["TYPESAFE_API_KEY"] = "replay-no-network"
    try:
        for unit_path in sorted(root.glob("enforce/*/seed*/unit.json")):
            unit = json.loads(unit_path.read_text(encoding="utf-8"))
            got_sha = (unit.get("prescreen") or {}).get("lock_sha256")
            if got_sha != want:
                raise ValueError(f"{unit_path.parent} ran under lock {got_sha}, not the frozen lock {want}")
            task = TASKS[unit_path.parent.parent.name]
            for line in (unit_path.parent / "proposals.jsonl").read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                rec = (row.get("verdict") or {}).get("prescreen")
                if not rec:
                    continue
                # the corpus builder makes the exact input the run's loop built; the label is not part of it
                inp = prescreen_input(loop_row(task.name, unit, row, {"good": False}))
                with tempfile.TemporaryDirectory() as state:
                    screen = make_screen("jev", mode="enforce", state_dir=state, allow_egress="typesafe",
                                         _replay_failed_ship_lock=True,
                                         _transport=_recorded_transport(rec.get("scores") or {}),
                                         **lock_kwargs(lock))
                    got = screen(inp).to_dict()
                diffs = sorted(k for k in REPLAY_FIELDS if got.get(k) != rec.get(k))
                rows_out.append({"unit": f"{task.name}/seed{unit['run_seed']}", "iteration": row["iteration"],
                                 "recorded": {k: rec.get(k) for k in REPLAY_FIELDS},
                                 "replayed": {k: got.get(k) for k in REPLAY_FIELDS}, "differs": diffs})
    finally:
        if old_key is None:
            os.environ.pop("TYPESAFE_API_KEY", None)
        else:
            os.environ["TYPESAFE_API_KEY"] = old_key
    return {"replay_of_failed_ship_lock": True, "ship_rule": "failed", "lock_sha256": want,
            "lint_version_recorded": lock.get("lint_version"), "lint_version_replayed": LINT_VERSION,
            "lint_reconstructed": lock.get("lint_version") == LINT_VERSION,
            "screened_rows": len(rows_out), "reproduced": sum(not r["differs"] for r in rows_out), "rows": rows_out}
