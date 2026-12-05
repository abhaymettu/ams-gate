"""Freeze the v0.3 Stage-0b threshold from dev shadow rows and write the enforce lock."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ams_gate.prescreen.lock import lock_document, lock_sha256
from ams_gate.prescreen.store import atomic_write_json
from bench.ac.evidence import ENFORCE_LOCK_FILE, TAU_CANDIDATES, jev_answered, jev_drop, shadow_rows
from bench.ac.loop import LOG_ROOT

RHO = 0.10
EPS_DROP = 0.10
NO_GOOD_TAU = 0.90


def _loop_rows(rows: list[dict[str, Any]], split: str) -> list[dict[str, Any]]:
    return [r for r in rows if r.get("source") == "loop" and r.get("split") == split]


def _counts(rows: list[dict[str, Any]], tau: float) -> dict[str, Any]:
    labelled = [r for r in rows if r.get("heldout_label") == "good"]
    good = [r for r in labelled if jev_answered(r)]
    return {
        "n_rows": len(rows),
        "n_good": len(good),
        "n_good_jev_unanswered": len(labelled) - len(good),
        "jev_dropped": sum(1 for r in rows if jev_drop(r, tau)),
        "jev_good_dropped": sum(1 for r in good if jev_drop(r, tau)),
    }


def choose_tau(rows: list[dict[str, Any]]) -> tuple[float, dict[str, Any]]:
    """The frozen rule: the smallest candidate with zero confirmed-good dev drops.

    With no confirmed-good dev edit the pre-registered fallback is 0.90. When no candidate reaches zero dev false
    drops the statement names no tau, so freezing refuses instead of inventing one.
    """
    dev = _loop_rows(rows, "dev")
    good = [r for r in dev if r.get("heldout_label") == "good" and jev_answered(r)]
    if not good:
        return NO_GOOD_TAU, {"rule": "no_confirmed_good_dev_fallback", "n_good": 0}
    for tau in TAU_CANDIDATES:
        dropped = sum(1 for r in good if jev_drop(r, tau))
        if dropped == 0:
            return float(tau), {"rule": "smallest_zero_good_drop", "n_good": len(good)}
    raise ValueError("no candidate tau in the frozen grid drops zero confirmed-good dev edits")


def freeze_lock(log_root: str | Path = LOG_ROOT, *, write: bool = True) -> dict[str, Any]:
    root = Path(log_root)
    rows = shadow_rows(root)
    if not rows:
        raise ValueError("no shadow rows: run python -m bench.ac shadow first")
    tau, rule = choose_tau(rows)
    dev = _loop_rows(rows, "dev")
    heldout = _loop_rows(rows, "heldout")
    dev_counts = _counts(dev, tau)
    heldout_counts = _counts(heldout, tau)
    # the ship rule is scored after the freeze (S0G2 to S0G4); pending until a passed result is recorded
    evidence = {"n_good": int(heldout_counts["n_good"]), "dev_counts": dev_counts, "ship_rule": "pending"}
    doc = lock_document("jev", "enforce", tau=tau, rho=RHO, eps_drop=EPS_DROP, shadow_evidence=evidence)
    sha = lock_sha256(doc)
    if write:
        atomic_write_json(root / ENFORCE_LOCK_FILE, doc)
    good_dev_rate = dev_counts["jev_good_dropped"] / dev_counts["n_good"] if dev_counts["n_good"] else 0.0
    good_held_rate = (heldout_counts["jev_good_dropped"] / heldout_counts["n_good"]
                      if heldout_counts["n_good"] else 0.0)
    return {
        "tau": tau,
        "rule": rule,
        "rho": RHO,
        "eps_drop": EPS_DROP,
        "lock_sha256": sha,
        "lock_file": ENFORCE_LOCK_FILE,
        "dev": {**dev_counts, "good_drop_rate": good_dev_rate},
        "heldout": {**heldout_counts, "good_drop_rate": good_held_rate},
        "winner_curse": "dev numbers selected tau; heldout numbers are the evidence",
    }


def main(args: Any) -> int:
    doc = freeze_lock(args.log_root or LOG_ROOT)
    print(json.dumps(doc, sort_keys=True))
    return 0
