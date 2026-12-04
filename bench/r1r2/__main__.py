"""`python -m bench.r1r2 <step>`: pilot | r2 --arm A [--runs 1 2 3] | rescore [--runs ...] [--limit N] | write | replay | all
| pilot-v2 [--model haiku|local ...] (R2-v2b task pilots, `bench.r1r2.pilot_v2`).

`all` is the STATEMENT order: R2 naive, R2 ams-gate (run 3 only if the floors allow), naive runs 4 to 6 if R1 needs them
and the floors allow, the R1 re-score, then both results files. Quota and time floors (bench.r1r2.floors) are applied at each step and logged to
results/logs/R2/floors.jsonl. Steps resume from the logs.

Needs AMS_GATE_BBH_DIR (bbh/ folder of a BIG-Bench-Hard clone), AMS_GATE_GEPA_DIR (GEPA state, outside the repo) and
optionally AMS_GATE_EXEC_CWD (an empty folder for claude -p).
"""

from __future__ import annotations

import argparse
import json
import sys

from bench.r1r2 import floors, looks, report, run
from bench.r1r2.executor import Executor


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m bench.r1r2")
    sub = ap.add_subparsers(dest="step", required=True)
    sub.add_parser("pilot")
    p2 = sub.add_parser("r2")
    p2.add_argument("--arm", choices=run.ARMS, required=True)
    p2.add_argument("--runs", type=int, nargs="+", default=[1, 2, 3])
    pr = sub.add_parser("rescore")
    pr.add_argument("--runs", type=int, nargs="+", default=[1, 2, 3])
    pr.add_argument("--limit", type=int, default=None, help="re-score at most N candidates in all (time floor)")
    sub.add_parser("write")
    sub.add_parser("replay", help="add config.fixed_gate_replay: logged gate verdicts under the gate checked out now")
    sub.add_parser("all")
    pv = sub.add_parser("pilot-v2", help="R2-v2b task pilots (bench.r1r2.pilot_v2); logs to results/logs/R2v2/")
    pv.add_argument("--model", choices=("haiku", "local"), default="haiku")
    pv.add_argument("--url", help="local: llama-server base URL (OpenAI-compatible)")
    pv.add_argument("--gguf", help="local: the GGUF file, hashed with sha256")
    pv.add_argument("--gguf-sha256", help="local: the GGUF's sha256 when the file is on another machine")
    pv.add_argument("--name", help="local: model label in the logs (default 'local')")
    args = ap.parse_args(argv)
    step = " ".join(sys.argv[1:] if argv is None else argv)
    if args.step == "pilot-v2":
        from bench.r1r2 import pilot_v2

        return pilot_v2.main(args)
    if args.step == "replay":
        print(json.dumps(looks.add_fixed_gate_replay()))
        return 0
    if args.step == "write":  # the results carry the command of the last run step, not of this rewrite
        step = next((r["step"] for r in reversed(looks.ran_on()) if r["step"].split()[0] != "pilot"), step)
    else:
        looks.log_code(step)
    command = "heavy-slot run --max-s 40000 -- .venv/bin/python -m bench.r1r2 " + step  # the launch command

    if args.step == "write":
        report.write_r2(command)
        report.write_r1(command)
        return 0
    scorer = run.Scorer(Executor())
    if args.step == "pilot":
        print(json.dumps({k: v for k, v in run.pilot(scorer).items() if k != "splits"}))
    elif args.step == "r2":
        docs = run.r2_arm(scorer, args.arm, floors.quota_runs(f"r2 {args.arm}", args.runs))
        print(json.dumps([{"run": d["run"], "edits_kept": d["edits_kept"], "heldout": d["heldout"]} for d in docs]))
    elif args.step == "rescore":
        rows = run.rescore(scorer, args.runs, limit=args.limit, floor=floors.RescoreFloor(scorer.ex))
        print(json.dumps({"rescored": len(rows)}))
    else:
        out = {}
        naive = run.r2_arm(scorer, "naive", floors.quota_runs("r2 naive", [1, 2, 3]))
        ams = run.r2_arm(scorer, "ams-gate", [d["run"] for d in naive][:2])
        if len(naive) > 2 and floors.third_ams_run(scorer):
            ams += run.r2_arm(scorer, "ams-gate", [3])
        for arm, docs in (("naive", naive), ("ams-gate", ams)):
            out[arm] = [{"run": d["run"], "edits_kept": d["edits_kept"], "heldout": d["heldout"]} for d in docs]
        extra = floors.extra_naive_runs(scorer)
        if extra:
            run.r2_arm(scorer, "naive", extra)
        naive = [d["run"] for d in floors.naive_runs()]
        out["rescored"] = len(run.rescore(scorer, naive, floor=floors.RescoreFloor(scorer.ex)))
        report.write_r2(command)
        report.write_r1(command)
        print(json.dumps(out))
    print(f"{scorer.ex.calls} calls, {scorer.ex.throughput():.1f} calls/min", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
