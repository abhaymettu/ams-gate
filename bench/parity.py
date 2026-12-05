"""Replay-parity check for `make verify` (DESIGN-V02 13, claims J1 and J2; v0.3 arms per bench/STATEMENT-V03.md).

    python -m bench.parity                  check every v0.2 and v0.3 results file present; absent arms pass
    python -m bench.parity --require-all    also fail while any v0.2 or v0.3 arm has no results file
    python -m bench.parity --no-replay      check the live arms' replay records without replaying their logs

A simulation arm fails when its `code_tree` differs from the tree at HEAD. A live arm fails unless its file carries a
replay record with 0 changed and 0 undetermined verdicts and a replay of its logs on the current code agrees. Human
summary on stderr, one JSON document on stdout; exit 0 ok, 1 a problem.

G0 (`--prescreen pass-all`): the live replays rerun with a pass-all screen, and the v0.2 simulation arms are checked
through results/logs/G0/passall.json (bench.passall), which must name the current tree, every arm, 0 changed and 0
undetermined verdicts.

v0.3: the simulation arms S0G1 and S0G8 fail when their `code_tree` differs from HEAD. The corpus arm AC and the
evidence arms S0G2 to S0G5 are recomputed from `results/logs/AC/` (recorded units, labels and stored Jev answers, no
network) on the current code, and fail unless the recomputed metrics and pass state equal the committed file.
"""

from __future__ import annotations

import json
import shlex
import shutil
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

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


def check_passall(record: dict | None, *, current_tree: dict) -> list[str]:
    """G0 pass-all over the v0.2 simulation arms: the bench.passall record of the current tree, every arm, 0 and 0."""
    if record is None:
        return ["results/logs/G0/passall.json missing: run python -m bench.passall (make sims)"]
    problems = []
    if record.get("smoke") is not False or record.get("dirty") is not False:
        problems.append("passall record is a smoke or dirty-tree run")
    if record.get("code_tree") != dict(current_tree):
        problems.append(f"passall code_tree {record.get('code_tree')} differs from the current tree: make sims")
    arms = record.get("arms") or {}
    for arm in common.SIM_ARMS_V02:
        r = arms.get(arm)
        if r is None:
            problems.append(f"{arm}: no pass-all run recorded")
        elif r.get("changed") != 0 or r.get("undetermined") != 0 or r.get("verdicts") != r.get("verdicts_off"):
            problems.append(f"{arm}: pass-all {r}")
    return problems


def recompute_v03(arm: str, doc: dict) -> dict:
    """The arm's metrics and pass state recomputed from its recorded logs on the current code."""
    if arm == "AC":
        from bench.ac.__main__ import summarize
        from bench.ac.loop import LOG_ROOT

        return {"metrics": summarize(LOG_ROOT)["metrics"], "passed": None}
    from bench import s0

    parts = shlex.split(str(doc.get("command") or ""))
    if parts[:3] != ["python", "-m", "bench.s0"] or len(parts) < 4:
        raise ValueError(f"command {doc.get('command')!r} is not a bench.s0 invocation")
    argv, skip = [], False
    for a in parts[3:]:
        if skip:
            skip = False
        elif a == "--out":
            skip = True
        elif not a.startswith("--out="):
            argv.append(a)
    tmp = tempfile.mkdtemp(prefix=f"parity-{arm}-")
    try:
        s0.main([*argv, "--out", tmp])
        now = json.loads((Path(tmp) / f"{arm}.json").read_text(encoding="utf-8"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return {"metrics": now["metrics"], "passed": now["passed"]}


def check_v03(docs: dict[str, dict], *, current_tree: dict, replay: bool = True,
              recompute: Callable[[str, dict], dict] = recompute_v03) -> dict[str, list[str]]:
    sha = common.statement_sha256(common.STATEMENT_V03)
    out: dict[str, list[str]] = {}
    for arm, doc in docs.items():
        problems = []
        if doc.get("dirty") is not False:
            problems.append(f"dirty is {doc.get('dirty')!r}, must be false")
        if doc.get("statement_sha256") != sha:
            problems.append("statement_sha256 does not match bench/STATEMENT-V03.md")
        if arm in common.SIM_ARMS_V03:
            if doc.get("code_tree") != dict(current_tree):
                problems.append(f"code_tree {doc.get('code_tree')} differs from the current tree {dict(current_tree)}: "
                                "rerun the v0.3 simulation arms (make sims-v03)")
        elif replay:
            try:
                now = recompute(arm, doc)
            except (OSError, ValueError, KeyError) as e:
                problems.append(f"recompute failed: {e}")
            else:
                if json.dumps(now["metrics"], sort_keys=True) != json.dumps(doc.get("metrics"), sort_keys=True):
                    diff = sorted(k for k in set(now["metrics"]) | set(doc.get("metrics") or {})
                                  if (now["metrics"].get(k) != (doc.get("metrics") or {}).get(k)))
                    problems.append(f"recomputed metrics differ: {diff[:8]}")
                if now["passed"] != doc.get("passed"):
                    problems.append(f"recomputed passed {now['passed']!r} != committed {doc.get('passed')!r}")
        out[arm] = problems
    return out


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
    docs3 = {}
    for arm in common.ARMS_V03:
        path = common.RESULTS / f"{arm}.json"
        if path.is_file():
            docs3[arm] = json.loads(path.read_text(encoding="utf-8"))
    if prescreen == "pass-all":  # the v0.2 sim arms under pass-all, from their bench.passall record
        from bench.passall import RECORD

        record = json.loads(RECORD.read_text(encoding="utf-8")) if RECORD.is_file() else None
        problems["G0-sims"] = check_passall(record, current_tree=parity.code_tree(common.ROOT))
    if prescreen is None:  # the pass-all run re-checks the v0.2 replays and sim arms only
        problems.update(check_v03(docs3, current_tree=parity.code_tree(common.ROOT),
                                  replay="--no-replay" not in argv))
        if "--require-all" in argv:
            missing += [a for a in common.ARMS_V03 if a not in docs3]
    ok = not any(problems.values()) and not missing
    print(f"bench.parity: v0.2 arms present: {', '.join(docs) or 'none'}; v0.3: {', '.join(docs3) or 'none'}",
          file=sys.stderr)
    for arm, ps in problems.items():
        for p in ps:
            print(f"  {arm}: {p}", file=sys.stderr)
    for a in missing:
        print(f"  results/{a}.json: missing; --require-all needs every pre-registered arm", file=sys.stderr)
    print(json.dumps({"ok": ok, "present": [*docs, *docs3], "problems": problems, "missing": missing,
                  "prescreen": prescreen}))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
