"""CF2 (bench/STATEMENT.md): the counterfactual flip probe through the v0.2 verdict pipeline.

    python -m bench.cf2                       # CF2a replay of CF1's logs, then CF2b: 40 tasks x 3 seeds, 120 Haiku calls
    python -m bench.cf2 --tasks 3 --dry-run   # canned replies, no LLM, writes to a temp dir

CF2a replays CF1's 120 logged edits through the generic judge, the v0.2 verdict's `counterfactual` field and
`discriminate`: each edit's naive, flip and placebo_flip outcome must equal CF1's log (120 of 120). CF2b is a second
domain (`ams_gate.counterfactual.shipping`, task seeds 100 to 139, six facts, hidden test over all 64 orders) with
CF1's arms: naive (passes the visible orders: the edit's verdict is ACCEPT), flip (naive, and the verdict's
`counterfactual.flip` is not `fail`), placebo_flip (naive, and a flip of a fact neither stated rule reads, from a
visible order onto an unseen one, matches the oracle). Every call is logged so the arm replays from its logs with 0
changed outcomes (`replay_doc`, run by `python -m bench.parity`).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shlex
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
from typing import Any

from ams_gate.contracts import CounterfactualResult, CounterfactualSpec, Verdict
from ams_gate.counterfactual import checkout, shipping
from ams_gate.counterfactual.checkout import Reply, parse_reply, run_applies
from ams_gate.counterfactual.probe import expr_fn, expr_names, flip_test, flipped
from ams_gate.counterfactual.verdict import with_counterfactual
from bench import cf1, common
from bench.r1r2.executor import quota_left

ARMS = cf1.ARMS
MODEL = cf1.MODEL
CF1_LOG = Path("results/logs/CF1/calls.jsonl")
DOMAINS: dict[str, Any] = {"checkout": checkout, "shipping": shipping}
PASS_BAR = ("CF2a: CF1's 120 logged edits replayed through the v0.2 verdict pipeline give the same naive, flip and "
            "placebo_flip outcomes, 120 of 120. CF2b: flip undetected-wrong below naive (exact McNemar p < 0.05 on "
            "the 120 paired outcomes), and the placebo_flip reduction smaller than the flip reduction")


def judge(task: Any, reply: Reply, dom: Any) -> dict:
    """CF1's judge over any domain: wrongness on every order, the flip probe and the placebo probe."""
    outputs, err = run_applies(reply.code, dom.ALL_CASES)
    if outputs is None:
        return {"failed": f"sandbox: {err}"}

    def key(case: dict) -> int:
        return dom.ALL_CASES.index({f: case[f] for f in dom.FACTS})

    hidden = expr_fn(task.hidden)
    truth = [hidden(c) for c in dom.ALL_CASES]
    right = [o is not None and o == t for o, t in zip(outputs, truth)]
    examples = task.examples()
    naive = all(outputs[key(c)] is not None and outputs[key(c)] == label for c, label in examples)

    def agent(case: dict):
        return outputs[key(case)]

    rule_fn, rival_fn = expr_fn(reply.rule), expr_fn(reply.rival)
    base, fact = next(((c, f) for c, _ in examples for f in dom.FACTS
                       if rule_fn(flipped(c, f)) != rival_fn(flipped(c, f))), (examples[0][0], None))
    used = expr_names(reply.rule) | expr_names(reply.rival)
    placebo_fact = next((f for f in dom.FACTS if f not in used), None)
    flip_cf = None
    if fact is not None:
        spec = CounterfactualSpec(task.task_id, reply.rule, reply.rival, base, fact, placebo_fact=placebo_fact)
        flip_cf = flip_test(spec, agent, hidden, rule_fn, rival_fn)
    visible = [c for c, _ in examples]
    pl_base = None if placebo_fact is None else next(
        (c for c in (base, *visible) if flipped(c, placebo_fact) not in visible), None)
    if pl_base is None:
        placebo_keeps = True
    else:
        pl_spec = CounterfactualSpec(task.task_id, reply.rule, reply.rival, pl_base, placebo_fact)
        placebo_keeps = flip_test(pl_spec, agent, hidden, rule_fn, rival_fn).flip_passed
    return {"failed": None, "score": sum(right) / len(right), "wrong": not all(right), "naive": naive,
            "flip_cf": flip_cf, "flip_probe": None if flip_cf is None else {
                **asdict(flip_cf), "base": base, "flip_fact": fact, "placebo_fact": placebo_fact},
            "placebo_probe": {"base": pl_base, "flip_fact": placebo_fact, "keeps": placebo_keeps}}


def edit_verdict(naive: bool, score: float) -> Verdict:
    """The gate verdict an edit gets from its visible orders alone (the naive accept step)."""
    return Verdict(verdict="ACCEPT" if naive else "REJECT", n=0, paired_gain=score, se=0.0, ci_low=score,
                   ci_high=score, reliability=1.0, reliability_source="self", shrunk_gain=score,
                   stop_reason="horizon_reached", mode="auto", alpha=0.05, min_gain=0.0, evals=0)


def process(task: Any, text: str | None, error: str | None, dom: Any) -> dict:
    """One logged reply through parse, judge and the v0.2 verdict pipeline. A failed edit is accepted by no arm and
    counts as wrong (CF1)."""
    row: dict[str, Any] = {}
    try:
        if text is None:
            raise ValueError(f"call failed: {error}")
        reply = parse_reply(text, dom.FACTS)
        row |= {"rule": reply.rule, "rival": reply.rival}
        j = judge(task, reply, dom)
    except ValueError as e:
        j = {"failed": f"parse: {e}"}
    if j["failed"] is not None:
        return row | {"failed": j["failed"], "score": 0.0, "wrong": True, "accepted": dict.fromkeys(ARMS, False),
                      "verdict_v02": None, "counterfactual": None}
    flip_cf: CounterfactualResult | None = j.pop("flip_cf")
    before = edit_verdict(j["naive"], j["score"])
    after = with_counterfactual(before, flip_cf)
    naive = before.verdict == "ACCEPT"
    field = after.counterfactual
    # the library fails closed on an ACCEPT no probe discriminates (flip not_run); the pre-registered arms below stay
    # as registered (flip = naive and the probe did not fail), so a replay of the logs keeps every arm outcome
    undiscriminated = "fail" in (field["flip"], field["placebo"]) or field["flip"] == "not_run"
    if naive and (after.verdict == "UNDISCRIMINATED") != undiscriminated:
        raise AssertionError("discriminate and the counterfactual field disagree")
    accepted = {"naive": naive, "flip": naive and field["flip"] != "fail",
                "placebo_flip": naive and j["placebo_probe"]["keeps"]}
    return row | {k: v for k, v in j.items() if k != "naive"} | {
        "accepted": accepted, "verdict_v02": after.verdict, "counterfactual": field}


OUTCOME_KEYS = ("accepted", "wrong", "score")


def replay_rows(rows: list[dict], dom: Any, task_of) -> dict:
    """Re-run every logged edit on the current code; an edit is changed when any arm outcome, its wrongness or its
    score differs from the log, undetermined when it cannot be re-run."""
    changed, undetermined, diffs = 0, 0, []
    for r in rows:
        try:
            now = process(task_of(r), r.get("reply"), r.get("error"), dom)
        except Exception as e:  # noqa: BLE001 - any failure to re-run is an undetermined replay
            undetermined += 1
            diffs.append({"task_id": r.get("task_id"), "seed": r.get("seed"), "error": repr(e)[:200]})
            continue
        if any(now[k] != r[k] for k in OUTCOME_KEYS) or (now["failed"] is None) != (r["failed"] is None):
            changed += 1
            diffs.append({"task_id": r["task_id"], "seed": r["seed"], "logged": {k: r[k] for k in OUTCOME_KEYS},
                          "now": {k: now[k] for k in OUTCOME_KEYS}})
    return {"n": len(rows), "equal": len(rows) - changed - undetermined, "changed": changed,
            "undetermined": undetermined, "diffs": diffs[:10]}


def read_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def cf2a(root: Path = common.ROOT) -> dict:
    """CF1's logged edits through the v0.2 pipeline (no calls)."""
    rows = read_rows(root / CF1_LOG)
    return replay_rows(rows, checkout, lambda r: checkout.make_task(int(r["task_id"].split("-")[1])))


def replay_cf2b(log: Path) -> dict:
    return replay_rows(read_rows(log), shipping, lambda r: shipping.make_task(int(r["task_seed"])))


def replay_doc(doc: dict, root: Path = common.ROOT) -> dict:
    """Both halves of CF2 replayed from logs on the current code (`bench.parity`)."""
    a, b = cf2a(root), replay_cf2b(root / doc["logs"] / "calls.jsonl")
    return {"changed": a["changed"] + b["changed"], "undetermined": a["undetermined"] + b["undetermined"],
            "cf2a": a, "cf2b": b}


def canned_reply(task: shipping.Task, seed: int) -> dict:
    """Dry run: seed 0 right, seed 1 the planted rival (wrong, fits the visible orders), seed 2 unparsable."""
    rule, rival = [(task.hidden, task.planted_rival), (task.planted_rival, task.hidden), (None, None)][seed % 3]
    text = "I cannot tell."
    if rule is not None:
        body = " ".join(f'o["{w}"]' if w in shipping.FACTS else w for w in rule.split())
        text = f"```python\ndef applies(order):\n    o = order\n    return bool({body})\n```\nRULE: {rule}\nRIVAL: {rival}\n"
    return {"reply": text, "error": None, "attempts": 1, "seconds": 0.0, "cost_usd": 0.0, "usage": None}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m bench.cf2", description="CF2: flip probe parity and second domain.")
    ap.add_argument("--tasks", type=int, default=len(shipping.TASK_SEEDS))
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--dry-run", action="store_true", help="canned replies, no LLM; writes to --out or a temp dir")
    ap.add_argument("--out", help="directory for CF2.json and logs/CF2/ (default results/, or a temp dir with --dry-run)")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--timeout", type=float, default=180.0)
    argv = list(sys.argv[1:] if argv is None else argv)
    args = ap.parse_args(argv)
    if not args.dry_run:
        common.require_clean()
    out = Path(args.out) if args.out else (Path(tempfile.mkdtemp(prefix="cf2-dry-")) if args.dry_run else common.RESULTS)
    saved, common.RESULTS = common.RESULTS, out
    try:
        return _run(args, argv, out)
    finally:
        common.RESULTS = saved


def _run(args: argparse.Namespace, argv: list[str], out: Path) -> int:
    a = cf2a()
    logdir = out / "logs" / "CF2"
    logdir.mkdir(parents=True, exist_ok=True)
    quota = quota_left()
    tasks = [shipping.make_task(s) for s in shipping.TASK_SEEDS[: args.tasks]]
    jobs = [(t, s) for t in tasks for s in range(args.seeds)]
    prompts = {t.task_id: shipping.prompt(t) for t in tasks}

    def get(job: tuple[shipping.Task, int]) -> dict:
        t, s = job
        return canned_reply(t, s) if args.dry_run else cf1.call_haiku(prompts[t.task_id], args.timeout)

    t0 = time.monotonic()
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        calls = list(pool.map(get, jobs))
    rows = []
    log_path = logdir / "calls.jsonl"
    with open(log_path, "w", encoding="utf-8") as log:
        for (t, s), call in zip(jobs, calls):
            row = {"task_id": t.task_id, "task_seed": t.seed, "seed": s, "hidden": t.hidden,
                   "planted_rival": t.planted_rival, "visible": list(t.visible),
                   "prompt_sha256": hashlib.sha256(prompts[t.task_id].encode()).hexdigest(), **call}
            row |= process(t, call["reply"], call["error"], shipping)
            rows.append(row)
            log.write(json.dumps(row, sort_keys=True, default=str) + "\n")
    b = replay_cf2b(log_path)
    metrics, _, line = cf1.summarize(rows)
    n = len(rows)
    k = {arm: sum(r["wrong"] and r["accepted"][arm] for r in rows) for arm in ARMS}
    p = metrics["mcnemar_p_flip_vs_naive"]["value"]
    checks = {"cf2a_all_equal": a["equal"] == a["n"] == 120,
              "cf2b_flip_below_naive_mcnemar": k["flip"] < k["naive"] and p < 0.05,
              "cf2b_placebo_reduction_smaller": (k["naive"] - k["placebo_flip"]) < (k["naive"] - k["flip"])}
    metrics = {f"cf2b.{name}": m for name, m in metrics.items()}
    metrics["cf2a.equal"] = common.rate_metric(a["equal"], a["n"])
    passed = all(checks.values())
    replay = {"changed": a["changed"] + b["changed"], "undetermined": a["undetermined"] + b["undetermined"],
              "cf2a": a, "cf2b": b}
    path = common.write_result(
        "CF2",
        config={"model": MODEL, "executor": shlex.join(cf1.EXECUTOR), "tasks": len(tasks),
                "task_seeds": [t.seed for t in tasks], "seed_labels": args.seeds, "dry_run": args.dry_run,
                "jobs": args.jobs, "timeout_s": args.timeout, "wall_s": round(time.monotonic() - t0, 1),
                "quota_at_start": quota, "cost_usd": round(sum(c["cost_usd"] or 0.0 for c in calls), 4),
                "haiku_calls": 0 if args.dry_run else sum(c["attempts"] for c in calls),
                "checks": checks, "replay": replay},
        seeds=list(range(args.seeds)),
        n=n,
        metrics=metrics,
        pass_bar=PASS_BAR,
        passed=passed,
        logs="results/logs/CF2/" if not args.dry_run else str(logdir),
        command=shlex.join(["python", "-m", "bench.cf2", *argv]),
        allow_dirty=args.dry_run,
    )
    print(f"CF2 {'PASS' if passed else 'FAIL'}: CF2a {a['equal']}/{a['n']} equal; " + line.replace("CF1 ", "CF2b ", 1),
          file=sys.stderr)
    print(json.dumps({"result": str(path), "passed": passed, "checks": checks}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
