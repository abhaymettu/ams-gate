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


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if any(a not in ("--require-all", "--no-replay") for a in argv):
        print("usage: python -m bench.parity [--require-all] [--no-replay]", file=sys.stderr)
        return 2
    docs = {}
    for arm in common.ARMS_V02:
        path = common.RESULTS / f"{arm}.json"
        if path.is_file():
            docs[arm] = json.loads(path.read_text(encoding="utf-8"))
    replays = {} if "--no-replay" in argv else live_replays()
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
    print(json.dumps({"ok": ok, "present": list(docs), "problems": problems, "missing": missing}))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
