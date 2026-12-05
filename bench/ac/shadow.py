"""Run Stage-0 in shadow over every AC corpus row and write resumable evidence rows."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from ams_gate.prescreen import input_digest, run_screen
from ams_gate.prescreen.jev import prepare_request, screen_jev
from ams_gate.prescreen.lint import lint
from ams_gate.prescreen.lock import canonical_json, write_lock
from ams_gate.prescreen.store import read_response, read_spend, request_key
from bench.ac.evidence import SHADOW_FILE, corpus_rows, prescreen_input, stable_row_id, write_jsonl_atomic
from bench.ac.loop import LOG_ROOT


def shadow_state_dir(log_root: str | Path) -> Path:
    """The AC log root is the prescreen state dir, so the seam store is <root>/prescreen/store."""
    return Path(log_root)


def screen_corpus(log_root: str | Path = LOG_ROOT, *, max_usd: float | None = None,
                  transport: Any = None, write: bool = True) -> dict[str, Any]:
    """Screen the committed corpus order with one shadow lock.

    Stage-0a and Stage-0b are both evaluated on every row. Stage-0b is therefore scored as its own known-answer
    stage even on rows Stage-0a already drops; the enforce pipeline still treats a lint DROP as terminal.
    """
    root = Path(log_root)
    rows = corpus_rows(root)
    state_dir = shadow_state_dir(root)
    lock_sha, lock_path, lock_doc = write_lock(state_dir, "jev", "shadow")
    out: list[dict[str, Any]] = []
    stopped = False
    warned: set[str] = set()

    def warn(status: str) -> None:
        if status not in warned:
            warned.add(status)
            print(f"bench.ac shadow: {status}", file=sys.stderr)

    for index, row in enumerate(rows):
        inp = prescreen_input(row)
        lint_result = lint(inp)
        request = None
        req_hash = None
        canonical = None
        trace_truncated_prepare = False
        blocked = None
        try:
            request, trace_truncated_prepare, blocked = prepare_request(inp, lock_doc, state_dir)
            if request is not None:
                canonical = canonical_json(request)
                req_hash = request_key(lock_sha, canonical)
        except (OSError, ValueError):
            request, req_hash, blocked = None, None, "prepare"

        if max_usd is not None and req_hash is not None:
            needs_call = read_response(state_dir, req_hash) is None
            if needs_call:
                try:
                    spent = float(read_spend(state_dir)["total_usd"])
                except OSError:
                    spent = float("inf")
                if spent >= float(max_usd):
                    stopped = True
                    break

        def one_screen(one_input: Any) -> Any:
            return screen_jev(one_input, state_dir=state_dir, lock_sha=lock_sha, lock_doc=lock_doc,
                              allow_egress="typesafe", no_traces=False, enforce=False, _transport=transport,
                              warn=warn)

        jev_result = run_screen(one_screen, inp)
        out.append({
            "row_id": stable_row_id(row, index),
            "row_index": index,
            "source": row["source"],
            "task": row["task"],
            "run_seed": int(row["run_seed"]),
            "iteration": int(row["iteration"]),
            "split": row["split"],
            "heldout_label": row["heldout_label"],
            "lock_sha": lock_sha,
            "lint_action": lint_result.action,
            "lint_reason": lint_result.reason,
            "lint_status": lint_result.status,
            "jev_action": jev_result.action,
            "jev_reason": jev_result.reason,
            "jev_status": jev_result.status,
            "scores": dict(jev_result.scores),
            "max_score": jev_result.max_score,
            "request_hash": req_hash,
            # audit keys for the G4 replay under the enforce lock (I14): enforce hashes the same canonical request
            "request_canonical": canonical,
            "input_digest": input_digest(inp),
            "cached": bool(jev_result.cached),
            "audited": bool(jev_result.audited),
            "latency_ms": jev_result.latency_ms,
            "trace_truncated": bool(jev_result.trace_truncated or trace_truncated_prepare),
            "prepare_blocked": blocked,
        })

    if write:
        write_jsonl_atomic(root / SHADOW_FILE, out)
    errors = sum(1 for row in out if str(row["jev_status"]).startswith("error:"))
    unavailable = sum(1 for row in out if str(row["jev_status"]).startswith("unavailable:"))
    return {
        "rows": len(out),
        "corpus_rows": len(rows),
        "complete": len(out) == len(rows) and not stopped,
        "stopped_max_usd": stopped,
        "lock_sha": lock_sha,
        "lock_file": lock_path.name,
        "lint_drops": sum(1 for row in out if row["lint_action"] == "DROP"),
        "jev_drops_at_lock_tau": sum(1 for row in out if row["jev_action"] == "DROP"),
        "cached": sum(1 for row in out if row["cached"]),
        "errors": errors,
        "unavailable": unavailable,
        "jev_answered": sum(1 for row in out if row["jev_status"] == "ok"),
        "store": "prescreen/store",
    }


def main(args: Any) -> int:
    doc = screen_corpus(args.log_root or LOG_ROOT, max_usd=args.max_usd)
    import json

    print(json.dumps(doc, sort_keys=True))
    if doc["rows"] and not doc["jev_answered"]:
        print("bench.ac shadow: Jev answered no row; nothing was screened", file=sys.stderr)
        return 2
    return 0 if doc["complete"] else 2
