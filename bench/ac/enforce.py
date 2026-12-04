"""Enforce-mode AC runner: one live loop unit under the frozen Stage-0 lock."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

from ams_gate.prescreen import make_screen
from ams_gate.prescreen.lock import JEV_FIELDS, canonical_json, lock_document, lock_sha256, validate_lock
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
