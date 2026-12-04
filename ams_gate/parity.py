"""Replay parity (DESIGN-V02 13, invariant I8).

Every v0.2 results file records `code_tree` (the git tree hashes of `ams_gate/` and `bench/` at HEAD),
`statement_sha256` and `dirty: false`. A bench run refuses a tree with uncommitted changes under those paths, so the
recorded hashes are the code that ran. `check_results` is the `make verify` half: a simulation arm whose `code_tree`
differs from the current tree fails (J1), and a live arm must carry a replay record with 0 changed and 0 undetermined
verdicts (J2). Doc-only commits leave both tree hashes unchanged, so they need no rerun.
"""

from __future__ import annotations

import hashlib
import subprocess
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path

CODE_PATHS = ("ams_gate", "bench")


class DirtyTree(RuntimeError):
    pass


def _git(root: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=False)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip() or r.returncode}")
    return r.stdout


def code_tree(root: Path) -> dict[str, str]:
    """Tree hashes of the code paths at HEAD (`git rev-parse HEAD:ams_gate`, `HEAD:bench`)."""
    return {p: _git(root, "rev-parse", f"HEAD:{p}").strip() for p in CODE_PATHS}


def dirty_paths(root: Path) -> list[str]:
    """Uncommitted changes (staged, unstaged or untracked, ignored files excluded) under the code paths."""
    out = _git(root, "status", "--porcelain", "--untracked-files=all", "--", *CODE_PATHS)
    return [line[3:] for line in out.splitlines() if line.strip()]


def require_clean(root: Path) -> None:
    """Raise DirtyTree when the code paths hold uncommitted changes: the result would not match its code_tree."""
    dirty = dirty_paths(root)
    if dirty:
        shown = ", ".join(dirty[:5]) + (f" and {len(dirty) - 5} more" if len(dirty) > 5 else "")
        raise DirtyTree(f"refusing a bench run on a dirty tree ({shown}); commit first")


def statement_sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def stamp(root: Path, statement: Path, *, allow_dirty: bool = False) -> dict:
    """The parity fields of a v0.2 results file. `allow_dirty` is for dry runs only: the file then says
    `dirty: true` and `check_results` rejects it."""
    dirty = bool(dirty_paths(root))
    if dirty and not allow_dirty:
        require_clean(root)
    return {"code_tree": code_tree(root), "statement_sha256": statement_sha256(statement), "dirty": dirty}


def check_results(docs: Mapping[str, dict], *, current_tree: Mapping[str, str], statement_sha: str,
                  sim_arms: Iterable[str], live_arms: Iterable[str],
                  replays: Mapping[str, Callable[[dict], dict]] | None = None) -> dict[str, list[str]]:
    """Problems per present v0.2 arm (an empty list is a pass). `replays` maps a live arm to a function that replays
    it from its logs on the current tree and returns {"changed": int, "undetermined": int, ...}."""
    sims, lives = set(sim_arms), set(live_arms)
    out: dict[str, list[str]] = {}
    for arm, doc in docs.items():
        problems = []
        if "code_tree" not in doc:
            problems.append("no code_tree: not a v0.2 results file")
        if doc.get("dirty") is not False:
            problems.append(f"dirty is {doc.get('dirty')!r}, must be false")
        if doc.get("statement_sha256") != statement_sha:
            problems.append("statement_sha256 does not match bench/STATEMENT.md")
        if arm in sims and doc.get("code_tree") != dict(current_tree):
            problems.append(f"code_tree {doc.get('code_tree')} differs from the current tree {dict(current_tree)}: "
                            "rerun the simulation arms (make sims)")
        if arm in lives:
            rec = (doc.get("config") or {}).get("replay")
            if not isinstance(rec, dict) or rec.get("changed") != 0 or rec.get("undetermined") != 0:
                problems.append(f"replay record {rec!r} must show 0 changed and 0 undetermined")
            fn = (replays or {}).get(arm)
            if fn is not None:
                now = fn(doc)
                if now.get("changed") != 0 or now.get("undetermined") != 0:
                    problems.append(f"replay on the current tree: {now.get('changed')} changed, "
                                    f"{now.get('undetermined')} undetermined")
        if arm not in sims | lives:
            problems.append("unknown v0.2 arm")
        out[arm] = problems
    return out
