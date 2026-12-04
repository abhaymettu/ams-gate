"""Replay-parity check for `make verify` (DESIGN-V02 13, claims J1 and J2).

    python -m bench.parity                  check every v0.2 results file present; absent arms pass
    python -m bench.parity --require-all    also fail while any v0.2 arm has no results file
    python -m bench.parity --no-replay      check the live arms' replay records without replaying their logs

A simulation arm fails when its `code_tree` differs from the tree at HEAD. A live arm fails unless its file carries a
replay record with 0 changed and 0 undetermined verdicts and a replay of its logs on the current code agrees. Human
summary on stderr, one JSON document on stdout; exit 0 ok, 1 a problem.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable

from ams_gate import parity
from bench import common


def live_replays() -> dict[str, Callable[[dict], dict]]:
    from bench import cf2
    from bench.r2v2 import replay as r2v2

    return {"CF2": cf2.replay_doc, "R2v2": r2v2.replay_doc}


def _pass_all_replays(replays: dict[str, Callable[[dict], dict]]) -> dict[str, Callable[[dict], dict]]:
    """Run the same logged replays while Gate carries a valid enforce-mode PASS screen."""
    def wrap(fn: Callable[[dict], dict]) -> Callable[[dict], dict]:
        def replay(doc: dict) -> dict:
            from ams_gate.auto.engine import Gate
            from ams_gate.prescreen.types import PreScreenInput, PreScreenResult

            def screen(inp: PreScreenInput) -> PreScreenResult:
                return PreScreenResult(action="PASS", stage="lint", reason="pass_all", scores={}, max_score=None,
                                       model_id=None, lock_sha=None, latency_ms=0.0, status="ok", enforced=True)

            orig = Gate.__init__

            def init(self, *args, **kwargs):
                kwargs.setdefault("prescreen", screen)
                kwargs.setdefault("prescreen_input", PreScreenInput(candidate_text="replay", parent_text="replay"))
                kwargs.setdefault("prescreen_mode", "enforce")
                orig(self, *args, **kwargs)

            Gate.__init__ = init  # type: ignore[method-assign]
            try:
                return fn(doc)
            finally:
                Gate.__init__ = orig  # type: ignore[method-assign]
        return replay
    return {arm: wrap(fn) for arm, fn in replays.items()}


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    prescreen = None
    if "--prescreen" in argv:
        i = argv.index("--prescreen")
        if i + 1 >= len(argv):
            print("usage: python -m bench.parity [--require-all] [--no-replay] [--prescreen pass-all]", file=sys.stderr)
            return 2
        prescreen = argv[i + 1]
        del argv[i:i + 2]
    if prescreen not in (None, "pass-all") or any(a not in ("--require-all", "--no-replay") for a in argv):
        print("usage: python -m bench.parity [--require-all] [--no-replay] [--prescreen pass-all]", file=sys.stderr)
        return 2
    docs = {}
    for arm in common.ARMS_V02:
        path = common.RESULTS / f"{arm}.json"
        if path.is_file():
            docs[arm] = json.loads(path.read_text(encoding="utf-8"))
    replays = {} if "--no-replay" in argv else live_replays()
    if prescreen == "pass-all":
        replays = _pass_all_replays(replays)
    problems = parity.check_results(docs, current_tree=parity.code_tree(common.ROOT),
                                    statement_sha=common.statement_sha256(), sim_arms=common.SIM_ARMS_V02,
                                    live_arms=common.LIVE_ARMS_V02, replays=replays)
    for arm in common.LIVE_ARMS_V02:
        if arm in docs and "--no-replay" not in argv and arm not in replays:
            problems[arm].append("no replay registered in bench.parity.live_replays")
    if any(a in docs for a in common.SIM_ARMS_V02) and parity.dirty_paths(common.ROOT):
        problems.setdefault("tree", []).append("uncommitted changes under ams_gate/ or bench/: commit, then check")
    missing = [a for a in common.ARMS_V02 if a not in docs] if "--require-all" in argv else []
    ok = not any(problems.values()) and not missing
    print(f"bench.parity: v0.2 arms present: {', '.join(docs) or 'none'}", file=sys.stderr)
    for arm, ps in problems.items():
        for p in ps:
            print(f"  {arm}: {p}", file=sys.stderr)
    for a in missing:
        print(f"  results/{a}.json: missing; --require-all needs every v0.2 arm", file=sys.stderr)
    print(json.dumps({"ok": ok, "present": list(docs), "problems": problems, "missing": missing,
                  "prescreen": prescreen}))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
