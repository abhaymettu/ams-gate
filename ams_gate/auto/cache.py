"""Parent streams and the parent-score cache (DESIGN-V02 6, invariant I7).

Each incumbent P owns a stream of rows j = 1, 2, ...: the confirm pool in a permutation seeded by the stream id, and
seed labels `seed_j = H(stream_id, j)`. P's score on row j is computed once and cached in
`<root>/cache/<eval_config_sha>/<P.id>.jsonl`. A cached score enters a gate only when I7 (a) to (d) hold; otherwise
the parent is scored again on that row (2 calls). After any ACCEPT of a child of P the stream rotates (new
generation, new stream id, new rows).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import types
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

import numpy as np

_SAFE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
MASK63 = (1 << 63) - 1


def H(*parts: Any) -> int:
    """The fixed 63-bit hash: the first 8 bytes of sha256 over the parts joined by U+001F, masked to 63 bits."""
    raw = "\x1f".join(str(p) for p in parts).encode("utf-8")
    return int.from_bytes(hashlib.sha256(raw).digest()[:8], "big") & MASK63


def eval_config_sha(eval_id: str, confirm_pool: Iterable[str], scorer_version: str = "",
                    executor_flags: Any = None) -> str:
    """Hash of the eval command or callable identity, scorer version, executor flags and the confirm pool (I7 c)."""
    doc = {"eval": str(eval_id), "scorer_version": str(scorer_version),
           "executor_flags": executor_flags if executor_flags is not None else {},
           "confirm_pool": sorted(str(c) for c in confirm_pool)}
    return hashlib.sha256(json.dumps(doc, sort_keys=True, default=str).encode()).hexdigest()[:16]


def callable_id(fn: Any) -> str | None:
    """The eval identity of a plain module-level function: its name plus a hash of its code (I7 c). None for any
    callable whose behaviour its name and code do not fix (a closure, a function with defaults, a bound
    method, a callable instance): two such callables can share a name and score differently, so the cache needs an
    explicit `eval_id` for them and is off without one."""
    if not isinstance(fn, types.FunctionType) or fn.__closure__ or fn.__defaults__ or fn.__kwdefaults__:
        return None
    co = fn.__code__
    code = hashlib.sha256(repr((co.co_code, co.co_consts, co.co_names)).encode()).hexdigest()[:16]
    return f"{fn.__module__}.{fn.__qualname__}@{code}"


def _file_id(parent_id: str) -> str:
    return parent_id if _SAFE.match(parent_id) else f"h{H(parent_id):016x}"


class ParentStream:
    """P's stream over a confirm pool, with its cache file. Rows are drawn by the stream RNG only (I7 d)."""

    def __init__(self, parent_id: str, pool: Sequence[str], sha: str, root: str | Path = ".ams-gate"):
        if not pool:
            raise ValueError("a parent stream needs a non-empty confirm pool")
        self.parent_id = str(parent_id)
        self.sha = sha
        self.dir = Path(root) / "cache" / sha
        self.path = self.dir / f"{_file_id(self.parent_id)}.jsonl"
        self.meta_path = self.dir / f"{_file_id(self.parent_id)}.stream.json"
        self.pool = sorted({str(c) for c in pool})
        self.generation = self._read_generation()
        self.stream_id = f"{self.parent_id}#{self.generation}"
        rng = np.random.default_rng(H(self.stream_id, "permutation"))
        self.order = [self.pool[i] for i in rng.permutation(len(self.pool))]
        self._scores = self._load()

    def __len__(self) -> int:
        return len(self.order)

    def _read_generation(self) -> int:
        """0 for a stream never rotated; a stream file that exists but does not read is refused, never taken as
        generation 0 (that would reload rows scored before an ACCEPT, I7)."""
        try:
            text = self.meta_path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return 0
        except OSError as e:
            raise ValueError(f"parent stream {self.meta_path} is unreadable: {e}") from None
        try:
            gen = json.loads(text)["generation"]
        except (ValueError, KeyError, TypeError):
            gen = None
        if type(gen) is not int or gen < 0:
            raise ValueError(f"parent stream {self.meta_path} is corrupt; delete the cache directory to reset it")
        return gen

    def seed(self, j: int) -> int:
        return H(self.stream_id, j)

    def row(self, j: int) -> tuple[str, int]:
        """Row j (1-based): its case and seed label."""
        return self.order[j - 1], self.seed(j)

    def _valid(self, e: dict[str, Any]) -> bool:
        """I7 (b) own stream and seed label, (c) eval config, (d) drawn by the stream RNG."""
        try:
            j = int(e["j"])
            return (1 <= j <= len(self.order) and e.get("stream") == self.stream_id and int(e["seed"]) == self.seed(j)
                    and e.get("sha") == self.sha and e.get("drawn_by") == "stream" and e.get("case") == self.order[j - 1]
                    and isinstance(e.get("score"), (int, float)) and e["score"] in (0, 1))  # EXACT-only (6)
        except (KeyError, TypeError, ValueError):
            return False

    def _load(self) -> dict[int, float]:
        out: dict[int, float] = {}
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return out
        for ln in lines:
            try:
                e = json.loads(ln)
            except ValueError:
                continue
            if isinstance(e, dict) and self._valid(e) and int(e["j"]) not in out:
                out[int(e["j"])] = float(e["score"])
        return out

    def cached(self, j: int) -> float | None:
        return self._scores.get(j)

    def store(self, j: int, score: float) -> None:
        if j in self._scores:
            return
        case, seed = self.row(j)
        self.dir.mkdir(parents=True, exist_ok=True)
        entry = {"stream": self.stream_id, "j": j, "case": case, "seed": seed, "score": float(score), "sha": self.sha,
                 "drawn_by": "stream"}
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, sort_keys=True) + "\n")
        self._scores[j] = float(score)

    def eligible(self, sel_cases: set[str], sel_keys: set[tuple[str, int]]) -> list[int]:
        """Row indices whose case is in no selection record of P or the child (I7 a, case-level)."""
        return [j for j in range(1, len(self.order) + 1)
                if self.order[j - 1] not in sel_cases and self.row(j) not in sel_keys]

    def rotate(self) -> None:
        """Re-seed after an ACCEPT of a child of P: new generation, new stream id, new rows."""
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.meta_path.with_name(self.meta_path.name + f".{os.getpid()}.tmp")
        with open(tmp, "w", encoding="utf-8") as f:  # atomic: a crash leaves the old generation or the new one
            f.write(json.dumps({"generation": self.generation + 1, "parent": self.parent_id}))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.meta_path)
        self.__init__(self.parent_id, self.pool, self.sha, self.dir.parent.parent)  # type: ignore[misc]
