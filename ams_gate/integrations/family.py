"""Budget the whole decision, including failed looks. A fresh seed need not be a fresh case.

Use one Family per decision, including retries and resumed runs. Supply the same
journal for multiple processes. Selection provenance, the case key, the absence
of external access, and the assumptions of the underlying test remain trusted.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import unicodedata
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any


class Unavailable(ValueError):
    """Insufficient fresh units or error budget. Never a successful verdict."""


def _identity(value: Any) -> str:
    if value is None or isinstance(value, bool):
        raise ValueError("missing case identity")
    if isinstance(value, (int, str)):
        text = unicodedata.normalize("NFC", str(value)).strip()
    else:
        text = json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"), ensure_ascii=False)
    if not text:
        raise ValueError("empty case identity")
    return hashlib.sha256(text.encode()).hexdigest()


def keys(case: Any, group: Callable[[Any], Any] | None = None) -> set[str]:
    """Check raw identity too, even if a caller supplies a different grouping."""
    ids = {_identity(case)}
    if isinstance(case, dict):
        for field in ("id", "case_id"):
            if field in case:
                ids.add(_identity(case[field]))
        content = {k: v for k, v in case.items() if k not in {"id", "case_id", "split", "group", "seed"}}
        if content:
            ids.add(_identity(content))
    if group is not None:
        ids.add("group:" + _identity(group(case)))
    return ids


def distinct(cases: Iterable[Any], selected: Iterable[Any], group: Callable | None = None) -> set[str]:
    unavailable = {k for x in selected for k in keys(x, group)}
    seen: set[str] = set()
    for case in cases:
        ids = keys(case, group)
        if unavailable & ids:
            raise Unavailable("confirmation overlaps selection or its group")
        if seen & ids:
            raise Unavailable("duplicate confirmation case, payload or group")
        seen.update(ids)
    if not seen:
        raise Unavailable("no eligible confirmation cases")
    return seen


class Family:
    """One level for all attempts at a decision.

    Fixed K uses alpha/K. Open-ended allocation uses alpha/(i*(i+1)), i starts
    at one. Adaptively proposed candidates require new, unexposed units each time.
    With target='seeds' the cases stay fixed and only randomness is new.
    No unseen-case claim follows from that target. Use gate_many for a single
    predeclared simultaneous set rather than sequentially reusing its holdout.
    """

    def __init__(self, attempts: int | None = None, *, alpha: float = 0.05, target: str = "cases",
                 group: Callable[[Any], Any] | None = None, journal: Path | str | None = None):
        if attempts is not None and (type(attempts) is not int or attempts < 1):
            raise ValueError("attempts must be a positive integer")
        if not 0 < alpha < 0.5 or target not in {"cases", "seeds"}:
            raise ValueError("expected alpha in (0, 0.5) and target cases or seeds")
        self._plan = (attempts, float(alpha), target)
        self.group = group
        self._journal = Path(journal) if journal is not None else None
        self._lock = threading.Lock()
        self._spent = 0
        self._used: set[str] = set()

    @property
    def target(self) -> str:
        return self._plan[2]

    def _level(self, i: int) -> float:
        attempts, alpha, _ = self._plan
        if attempts is not None and i > attempts:
            raise Unavailable("confirmation family exhausted")
        value = alpha / (attempts or (i * (i + 1)))
        if value <= 0 or 1 - value == 1:
            raise Unavailable("confirmation level below numerical precision")
        return value

    def reserve(self, cases: Sequence[Any], selection: Iterable[Any], *, seeds: Sequence[int] = ()) -> float:
        """Commit before evaluation. A timeout, rejected child or crash cannot refund the look."""
        selected = list(selection)
        units = distinct(cases, selected if self.target == "cases" else (), self.group)
        history = {key for case in selected for key in keys(case, self.group)} if self.target == "cases" else set()
        if self.target == "seeds":
            if not seeds or any(type(s) is not int for s in seeds) or len(set(seeds)) != len(seeds):
                raise Unavailable("provide distinct fresh confirmation seeds")
            units = {"seed:" + str(s) for s in seeds}
        with self._lock:
            if self._journal is None:
                level = self._level(self._spent + 1)
                if units & self._used:
                    raise Unavailable("confirmation units already exposed")
                self._spent += 1
                self._used.update(units | history)
                return level
            self._journal.parent.mkdir(parents=True, exist_ok=True)
            db = sqlite3.connect(self._journal, timeout=15)
            try:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    db.execute("CREATE TABLE IF NOT EXISTS family (plan TEXT NOT NULL, spent INTEGER NOT NULL)")
                    db.execute("CREATE TABLE IF NOT EXISTS exposed (unit TEXT PRIMARY KEY)")
                    row = db.execute("SELECT plan, spent FROM family").fetchone()
                    plan = json.dumps(self._plan)
                    if row is None:
                        db.execute("INSERT INTO family VALUES (?, 0)", (plan,))
                    elif row[0] != plan:
                        raise Unavailable("changed family budget or target")
                    level = self._level(1 + (row[1] if row else 0))
                    db.execute("UPDATE family SET spent = spent + 1")
                    db.executemany("INSERT INTO exposed VALUES (?)", ((x,) for x in units))
                    db.executemany("INSERT OR IGNORE INTO exposed VALUES (?)", ((x,) for x in history))
                return level
            except sqlite3.IntegrityError as exc:
                raise Unavailable("confirmation units already exposed") from exc
            finally:
                db.close()

    def options(self, kwargs: dict[str, Any], cases: Sequence[Any], selection: Iterable[Any],
                seeds: Sequence[int]) -> dict[str, Any]:
        if kwargs.get("alpha", self._plan[1]) != self._plan[1]:
            raise ValueError("set alpha on the family, not its individual attempts")
        if kwargs.get("records") is not None:
            raise ValueError("the live family owns confirmation records")
        level = self.reserve(cases, selection, seeds=seeds)
        kw = dict(kwargs, alpha=level)
        if kw.get("mode", "auto") == "auto":
            # Do not let a cached parent silently select a different stream.
            kw["cache"] = False
            kw["log_extra"] = dict(kw.get("log_extra") or {}, confirmation_target=self.target,
                                   family_alpha=self._plan[1], family_attempts=self._plan[0])
        return kw

    def compare(self, evaluate: Callable, *, parent: str, children: Sequence[str], cases: Sequence[str],
                selection: Sequence[Any], **kwargs: Any) -> tuple:
        """One simultaneous, frozen candidate set. gate_many divides this look's level by K."""
        from ams_gate.auto.many import gate_many

        if self.target != "cases":
            raise ValueError("a fixed fresh-case comparison needs target='cases'")
        cases, children, selection = list(cases), list(children), list(selection)
        if {"alpha", "cache", "records", "log_extra"} & kwargs.keys():
            raise ValueError("the family controls level, records and cache")
        if any(r.split != "selection" for r in selection):
            raise ValueError("only selection records may precede confirmation")
        level = self.reserve(cases, (r.case for r in selection))
        return gate_many(evaluate, parent=parent, children=children, cases=cases,
                         selection=selection, alpha=level, cache=False, **kwargs)


def automatic(alpha: float) -> Family:
    """Legacy hooks retest a fixed panel. Never advertise generalization to unseen cases."""
    return Family(alpha=alpha, target="seeds")
