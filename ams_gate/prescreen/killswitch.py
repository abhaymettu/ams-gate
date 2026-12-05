"""The Stage-0 audit kill switch (I14): a constant-bet betting e-process folded only at stream rotations."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from ams_gate.prescreen.store import atomic_write_json

KILL_VERSION = "kill-1"
TRIP_E = 20.0
RHO_BETS = (0.05, 0.1, 0.2, 0.3, 0.45, 0.6, 0.8, 0.95)


def state_path(state_dir: str | Path) -> Path:
    return Path(state_dir) / "prescreen" / "killswitch.json"


def initial_state(eps_drop: float = 0.10) -> dict[str, Any]:
    return {
        "version": KILL_VERSION,
        "eps_drop": float(eps_drop),
        "logw": [0.0] * len(RHO_BETS),
        "pending": [],
        "n": 0,
        "e_value": 1.0,
        "tripped": False,
        "rotations": 0,
    }


def _valid_state(doc: Any) -> bool:
    if not isinstance(doc, dict) or doc.get("version") != KILL_VERSION:
        return False
    eps = doc.get("eps_drop")
    logw = doc.get("logw")
    pending = doc.get("pending")
    if isinstance(eps, bool) or not isinstance(eps, (int, float)) or not 0.0 < float(eps) < 1.0:
        return False
    if not isinstance(logw, list) or len(logw) != len(RHO_BETS):
        return False
    if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(float(x)) for x in logw):
        return False
    if not isinstance(pending, list) or any(x not in (0, 1) for x in pending):
        return False
    return (isinstance(doc.get("n"), int) and isinstance(doc.get("rotations"), int)
            and isinstance(doc.get("tripped"), bool)
            and isinstance(doc.get("e_value"), (int, float)) and math.isfinite(float(doc["e_value"])))


def load_state(state_dir: str | Path) -> dict[str, Any] | None:
    """The validated state, or None when no switch has been initialized. Corruption is an I/O failure."""
    path = state_path(state_dir)
    try:
        import json

        doc = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        raise OSError("prescreen kill switch is unreadable") from e
    if not _valid_state(doc):
        raise OSError("prescreen kill switch is invalid")
    doc["logw"] = [float(x) for x in doc["logw"]]
    doc["pending"] = [int(x) for x in doc["pending"]]
    doc["eps_drop"] = float(doc["eps_drop"])
    doc["e_value"] = float(doc["e_value"])
    return doc


def save_state(state_dir: str | Path, state: dict[str, Any]) -> None:
    if not _valid_state(state):
        raise ValueError("refusing to write an invalid kill-switch state")
    atomic_write_json(state_path(state_dir), state)


def ensure_state(state_dir: str | Path, eps_drop: float, lock_sha: str | None = None) -> dict[str, Any]:
    """The switch of the current lock segment. A lock change (another eps_drop, or another lock sha once one is
    recorded) is a new segment: its switch starts fresh instead of betting on under the old null."""
    state = load_state(state_dir)
    changed = state is None or float(state["eps_drop"]) != float(eps_drop) or (
        lock_sha is not None and state.get("lock_sha") not in (None, lock_sha))
    if changed:
        state = initial_state(eps_drop)
    if lock_sha is not None and state.get("lock_sha") != lock_sha:
        state["lock_sha"] = lock_sha
        changed = True
    if changed:
        save_state(state_dir, state)
    return state


def _mixture(logw: list[float]) -> float:
    top = max(logw)
    return top + math.log(sum(math.exp(x - top) for x in logw) / len(logw))


def fold(state: dict[str, Any], xs: list[int]) -> None:
    """Fold audited outcomes into the constant-bet mixture for H0: d <= eps_drop, betting above eps_drop."""
    eps = float(state["eps_drop"])
    logw = [float(x) for x in state["logw"]]
    for x in xs:
        for k, rho in enumerate(RHO_BETS):
            lam = rho / eps
            logw[k] += math.log1p(lam * (float(x) - eps))
    state["logw"] = logw
    state["n"] = int(state["n"]) + len(xs)
    state["e_value"] = math.exp(min(_mixture(logw), 700.0))
    if state["e_value"] >= TRIP_E:
        state["tripped"] = True


def record_outcome(state_dir: str | Path, accepted: bool) -> None:
    """Record one audited drop's Stage-1 outcome as pending. The e-value and trip bit do not change here."""
    state = load_state(state_dir)
    if state is None:
        state = initial_state()
    state["pending"].append(1 if accepted else 0)
    save_state(state_dir, state)


def on_rotation(state_dir: str | Path) -> dict[str, Any] | None:
    """Fold pending outcomes and test the trip rule at a parent-stream rotation, never between rotations."""
    state = load_state(state_dir)
    if state is None:
        return None
    pending = [int(x) for x in state["pending"]]
    state["pending"] = []
    if pending:
        fold(state, pending)
    state["rotations"] = int(state["rotations"]) + 1
    save_state(state_dir, state)
    return state


def is_tripped(state_dir: str | Path) -> bool:
    state = load_state(state_dir)
    return bool(state and state["tripped"])
