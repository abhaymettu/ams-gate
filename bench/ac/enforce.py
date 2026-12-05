"""Enforce-mode AC runner: one live loop unit under the frozen Stage-0 lock."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

from ams_gate.prescreen import make_screen
from ams_gate.prescreen.lock import JEV_FIELDS, canonical_json, lock_document, lock_sha256, validate_lock
from bench.ac.evidence import MARGIN_FILE, frozen_lock_sha, load_json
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


def screen_factory(lock_doc: dict[str, Any], *, transport: Any = None) -> tuple[Any, str]:
    """Make the per-unit screen factory, checking that reconstruction names the same frozen lock."""
    kwargs = lock_kwargs(lock_doc)
    reconstructed = lock_document("jev", "enforce", **kwargs)
    expected = lock_sha256(lock_doc)
    if lock_sha256(reconstructed) != expected or canonical_json(reconstructed) != canonical_json(lock_doc):
        raise ValueError("enforce lock cannot be reconstructed by this prescreen lock version")

    def factory(state_dir: str | Path) -> Any:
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
    factory, sha = screen_factory(lock_doc, transport=transport)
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
    """Bench-only replay of the recorded enforce runs under a FAILED-SHIP lock.

    The frozen AC enforce lock records ship rule "failed" (G2 and G3 failed), so the user-facing enforce path refuses
    it. This replay rebuilds every gated proposal's Stage-0 input from its logged rows, screens it on this tree under
    the frozen lock with `_replay_failed_ship_lock`, answers Jev with the scores the run recorded, and compares the
    result with the recorded prescreen block. It checks that every unit names the lock as frozen (frozen_lock_sha)."""
    import json
    import os
    import tempfile

    from ams_gate.contracts import EvalRecord
    from ams_gate.prescreen import LINT_VERSION
    from bench.ac.loop import prescreen_input
    from bench.ac.tasks import TASKS

    root = Path(log_root)
    lock = read_enforce_lock(root / "prescreen.enforce.lock.json")
    if (lock.get("shadow_evidence") or {}).get("ship_rule") != "failed":
        raise ValueError("replay_recorded replays a lock whose ship rule failed; this lock's is not failed")
    want = frozen_lock_sha(lock)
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
                records = [EvalRecord(r["candidate"], r["case"], int(r["seed"]), r["split"], float(r["score"]))
                           for r in row["selection"]]
                inp = prescreen_input(task.brief, row["parent_source"], row["child_source"], row["draws"], records)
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
            "screened_rows": len(rows_out), "reproduced": sum(not r["differs"] for r in rows_out), "rows": rows_out}
