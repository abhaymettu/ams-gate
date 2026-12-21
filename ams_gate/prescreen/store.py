"""Stage-0b response store and spend ledger (I11): atomic JSON files, no raw state at rest."""

from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
from pathlib import Path
from typing import Any

PRICE_PER_INPUT_TOKEN = 0.042 / 1_000_000.0


def atomic_write_json(path: Path, doc: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(doc, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n")
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def request_key(lock_sha: str, canonical_request: str) -> str:
    raw = (lock_sha + "\n" + canonical_request).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def store_path(state_dir: str | Path, key: str) -> Path:
    return Path(state_dir) / "prescreen" / "store" / f"{key}.json"


def read_response(state_dir: str | Path, key: str) -> dict[str, Any] | None:
    """A store hit. A missing, unparsable or shape-invalid entry is a miss, never an error (I11)."""
    try:
        doc = json.loads(store_path(state_dir, key).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(doc, dict) or set(doc) != {"request_hash", "response"}:
        return None
    if doc.get("request_hash") != key or not isinstance(doc.get("response"), dict):
        return None
    return doc["response"]


def write_response(state_dir: str | Path, key: str, response: dict[str, Any]) -> None:
    """Store only the request hash and the schema-normalized response. Never write request or state text here."""
    atomic_write_json(store_path(state_dir, key), {"request_hash": key, "response": response})


def spend_path(state_dir: str | Path) -> Path:
    return Path(state_dir) / "prescreen" / "spend.json"


def read_spend(state_dir: str | Path) -> dict[str, Any]:
    try:
        doc = json.loads(spend_path(state_dir).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"input_tokens": 0, "calls": 0, "total_usd": 0.0}
    except (OSError, ValueError) as e:
        raise OSError("prescreen spend ledger is unreadable") from e
    if not isinstance(doc, dict):
        raise OSError("prescreen spend ledger is invalid")
    try:
        tokens = int(doc["input_tokens"])
        calls = int(doc["calls"])
        total = float(doc["total_usd"])
    except (KeyError, TypeError, ValueError) as e:
        raise OSError("prescreen spend ledger is invalid") from e
    if tokens < 0 or calls < 0 or not math.isfinite(total) or total < 0.0:
        raise OSError("prescreen spend ledger is invalid")
    return {"input_tokens": tokens, "calls": calls, "total_usd": total}


def add_spend(state_dir: str | Path, input_tokens: int) -> dict[str, Any]:
    doc = read_spend(state_dir)
    doc["input_tokens"] += int(input_tokens)
    doc["calls"] += 1
    doc["total_usd"] += int(input_tokens) * PRICE_PER_INPUT_TOKEN
    atomic_write_json(spend_path(state_dir), doc)
    return doc
