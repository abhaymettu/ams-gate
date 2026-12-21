"""G0 pass-all over the v0.2 simulation arms (bench/STATEMENT-V03.md G0).

    .venv/bin/python -m bench.passall              # every v0.2 sim arm: Stage 0 off writes results/<arm>.json,
                                                   # then the same arm reruns with Stage 0 forced pass-all
    .venv/bin/python -m bench.passall --smoke      # small runs to a temp dir (dirty tree allowed)

Each arm runs twice on the same seeds. The off run is the arm's own results run. The pass-all run puts a valid
enforce-mode PASS screen and an input on every `gate()` call the arm makes (the patched name in every loaded module,
and in the forked workers). Every verdict of both runs is recorded with a key built from the call's arguments; the
pass-all verdict, with its `prescreen` block removed, must equal the off verdict for the same key. A pass-all gate
whose screen did not return PASS with status ok counts as undetermined. The record is
results/logs/G0/passall.json; `python -m bench.parity --prescreen pass-all` fails unless it names the current tree,
every v0.2 sim arm, 0 changed and 0 undetermined.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import multiprocessing
import os
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

from bench import common

RECORD = common.ROOT / "results" / "logs" / "G0" / "passall.json"
SMOKE = {"N0v2": ["--smoke", "40"], "K1v2": ["--smoke", "40"], "S1v2": ["--smoke", "4"], "G2": ["--smoke", "4"],
         "H1v2": []}
_TMP = re.compile(re.escape(tempfile.gettempdir()) + r"/[^/'\"\x1f]+")
_REC_DIR: str | None = None  # set before the arm runs; forked workers inherit it


def _module(arm: str) -> str:
    return "bench." + arm.lower()


def _key(args: tuple, kwargs: dict[str, Any]) -> str:
    """The call's identity across the two runs: every argument that is not a callable or a prescreen field."""
    parts = [repr(a) for a in args if not callable(a)]
    parts += [f"{k}={v!r}" for k, v in sorted(kwargs.items()) if not callable(v) and not k.startswith("prescreen")]
    text = _TMP.sub("<tmp>", "\x1f".join(parts))  # each run's scratch directory has a fresh random name
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _pass_screen(_inp: Any) -> Any:
    from ams_gate.prescreen.types import PreScreenResult

    return PreScreenResult(action="PASS", stage="lint", reason="pass_all", scores={}, max_score=None, model_id=None,
                           lock_sha=None, latency_ms=0.0, status="ok", enforced=True)


def _wrap(orig: Any, pass_all: bool) -> Any:
    def gate(*args: Any, **kwargs: Any) -> Any:
        from ams_gate.prescreen.types import PreScreenInput

        key = _key(args, kwargs)
        if pass_all:
            kwargs.setdefault("prescreen", _pass_screen)
            kwargs.setdefault("prescreen_input", PreScreenInput(candidate_text="replay", parent_text="replay"))
            kwargs.setdefault("prescreen_mode", "enforce")
        v = orig(*args, **kwargs)
        doc = v.to_dict()
        ps = doc.pop("prescreen", None)
        undetermined = pass_all and not (isinstance(ps, dict) and ps.get("action") == "PASS"
                                         and ps.get("status") == "ok")
        line = json.dumps({"key": key, "verdict": doc, "undetermined": undetermined}, sort_keys=True, default=str)
        with open(os.path.join(str(_REC_DIR), f"{os.getpid()}.jsonl"), "a", encoding="utf-8") as f:
            f.write(line + "\n")
        return v

    gate.__wrapped__ = orig  # type: ignore[attr-defined]
    return gate


def _run(arm: str, argv: list[str], *, pass_all: bool) -> tuple[Counter, int, int]:
    """Run one arm with every gate() call recorded; returns (verdict multiset, verdicts, undetermined)."""
    global _REC_DIR
    importlib.import_module("ams_gate.gate")
    orig = sys.modules["ams_gate.gate"].gate  # the package re-exports the function under the submodule's name
    mod = importlib.import_module(_module(arm))
    wrapper = _wrap(orig, pass_all)
    patched = [m for m in list(sys.modules.values()) if getattr(m, "gate", None) is orig]
    with tempfile.TemporaryDirectory(prefix=f"passall-{arm}-") as rec:
        _REC_DIR = rec
        for m in patched:
            m.gate = wrapper  # type: ignore[attr-defined]
        try:
            rc = mod.main(argv)
        finally:
            for m in patched:
                m.gate = orig  # type: ignore[attr-defined]
            _REC_DIR = None
        if rc not in (0, 1):  # an arm that fails its own bar still ran; anything else is an error
            raise RuntimeError(f"{arm} exited {rc}")
        # Keep the full multiset, without also retaining every decoded verdict.
        seen: Counter[str] = Counter()
        undetermined = 0
        for path in Path(rec).glob("*.jsonl"):
            with path.open(encoding="utf-8") as rows:
                for line in rows:
                    d = json.loads(line)
                    seen[json.dumps({"key": d["key"], "verdict": d["verdict"]}, sort_keys=True)] += 1
                    undetermined += bool(d["undetermined"])
    return seen, seen.total(), undetermined


def check_arm(arm: str, *, smoke: bool, out: str | None) -> dict[str, Any]:
    sizes = list(SMOKE[arm]) if smoke else []
    off_argv = [*sizes, "--out", str(Path(out) / "off")] if out is not None else sizes  # full: results/<arm>.json
    with tempfile.TemporaryDirectory(prefix=f"passall-{arm}-out-") as tmp:
        off, n_off, _ = _run(arm, off_argv, pass_all=False)
        on, n_on, undetermined = _run(arm, [*sizes, "--out", tmp], pass_all=True)
    changed = sum((off - on).values()) + sum((on - off).values())
    return {"verdicts": n_on, "verdicts_off": n_off, "changed": changed, "undetermined": undetermined}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m bench.passall")
    ap.add_argument("--smoke", action="store_true", help="small runs to a temp dir (dirty tree allowed)")
    ap.add_argument("--arms", default=",".join(common.SIM_ARMS_V02))
    args = ap.parse_args(argv)
    arms = [a for a in args.arms.split(",") if a]
    if any(a not in common.SIM_ARMS_V02 for a in arms):
        raise SystemExit(f"--arms takes v0.2 sim arms only: {', '.join(common.SIM_ARMS_V02)}")
    multiprocessing.set_start_method("fork", force=True)  # workers inherit the patched gate name
    from ams_gate import parity

    out = tempfile.mkdtemp(prefix="passall-smoke-") if args.smoke else None
    got = {}
    for arm in arms:
        got[arm] = check_arm(arm, smoke=args.smoke, out=out)
        print(f"G0 pass-all {arm}: {got[arm]}", file=sys.stderr)
    doc = {"arms": got, "code_tree": parity.code_tree(common.ROOT), "smoke": bool(args.smoke),
           "statement_sha256": common.statement_sha256(common.STATEMENT_V03),
           "dirty": bool(parity.dirty_paths(common.ROOT))}
    path = Path(out) / "passall.json" if out else RECORD
    if not args.smoke:
        if doc["dirty"]:
            raise SystemExit("bench.passall writes its record from a clean tree: commit, then run")
        prev = json.loads(RECORD.read_text(encoding="utf-8")) if RECORD.is_file() else {"arms": {}}
        doc["arms"] = {**prev.get("arms", {}), **got} if prev.get("code_tree") == doc["code_tree"] else got
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {path}", file=sys.stderr)
    ok = all(r["changed"] == 0 and r["undetermined"] == 0 for r in got.values())
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
