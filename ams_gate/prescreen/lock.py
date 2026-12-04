"""The frozen Stage-0 lock (I11): canonical JSON, a sha in every verdict, never a silent overwrite."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from ams_gate.prescreen.lint import LINT_VERSION

LOCK_VERSION = "prescreen-lock-1"
LOCK_FILE = "prescreen.lock.json"
JEV_FIELDS = ("model_id", "questions", "tau", "max_chars", "timeout_s", "rho", "eps_drop", "scrubber_version",
              "spend_cap_usd", "shadow_evidence")


def canonical_json(doc: dict[str, Any]) -> str:
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), allow_nan=False)


def lock_sha256(doc: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json(doc).encode()).hexdigest()


def lock_document(name: str, mode: str, **jev_kwargs: Any) -> dict[str, Any]:
    """The v0.3 slice-1 lock document. Jev values are placeholders until the network stage lands."""
    stages = {"none": [], "lint": ["lint"], "jev": ["lint", "jev"]}[name]
    unknown = sorted(set(jev_kwargs) - set(JEV_FIELDS))
    if unknown:
        raise ValueError(f"unknown prescreen lock field(s): {', '.join(unknown)}")
    doc: dict[str, Any] = {"version": LOCK_VERSION, "stages": stages, "lint_version": LINT_VERSION, "mode": mode}
    for key in JEV_FIELDS:
        doc[key] = jev_kwargs.get(key)
    return doc


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def write_lock(state_dir: str | Path, name: str, mode: str, **jev_kwargs: Any) -> tuple[str, Path, dict[str, Any]]:
    """Write the lock before the first confirm row and return (sha, path, document).

    An existing different prescreen.lock.json is frozen: the new segment goes to prescreen.lock.<sha12>.json and the
    old file is left byte for byte unchanged.
    """
    doc = lock_document(name, mode, **jev_kwargs)
    sha = lock_sha256(doc)
    root = Path(state_dir)
    root.mkdir(parents=True, exist_ok=True)
    base = root / LOCK_FILE
    path = base
    if base.is_file():
        try:
            old_doc = json.loads(base.read_text(encoding="utf-8"))
            old_sha = lock_sha256(old_doc) if isinstance(old_doc, dict) else ""
        except (OSError, ValueError, TypeError):
            old_sha = ""
        if old_sha != sha:
            path = root / f"prescreen.lock.{sha[:12]}.json"
    if not path.is_file():
        _atomic_write(path, canonical_json(doc) + "\n")
    return sha, path, doc
