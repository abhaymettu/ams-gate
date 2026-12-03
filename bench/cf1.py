"""CF1 (STATEMENT): does the flip-one-fact probe catch wrong edits the visible examples let through?

    python -m bench.cf1                       # 40 tasks x 3 seeds, 120 Haiku calls, writes results/CF1.json
    python -m bench.cf1 --tasks 3 --dry-run   # canned replies, no LLM, writes to a temp dir

One edit per (task, seed label). Arms on the same edits: naive (passes the visible examples), flip (naive and the
flip-one-fact probe keeps it, `discriminate` semantics), placebo_flip (naive and a flip of a fact neither stated rule
reads, from a visible example onto an unseen order, matches the oracle). Wrong: disagrees with the hidden rule on any of the 32 orders.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shlex
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

from ams_gate.contracts import CounterfactualSpec
from ams_gate.counterfactual.checkout import ALL_CASES, FACTS, Reply, Task, make_task, parse_reply, prompt, run_applies
from ams_gate.counterfactual.probe import expr_fn, expr_names, flip_test, flipped, probe_keeps
from bench import common

ARMS = ("naive", "flip", "placebo_flip")
MODEL = "claude-haiku-5-5"
EXECUTOR = ["claude", "-p", "--model", MODEL, "--output-format", "json", "--max-turns", "1", "--tools", "",
            "--setting-sources", ""]
QUOTA = Path.home() / ".local/state/quota-watch/latest.txt"
PASS_BAR = ("flip undetected-wrong below naive (exact McNemar p < 0.05 on the 120 paired outcomes), and the "
            "placebo_flip reduction smaller than the flip reduction")


def _key(case: dict) -> int:
    return ALL_CASES.index({f: case[f] for f in FACTS})


def call_haiku(text: str, timeout: float) -> dict:
    """One single-turn Haiku call with the STATEMENT executor flags, from an empty directory; one retry."""
    err = ""
    for attempt in (1, 2):
        t0 = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="cf1-call-") as cwd:
            try:
                proc = subprocess.run(EXECUTOR, input=text, capture_output=True, text=True, timeout=timeout, cwd=cwd,
                                      check=False)
            except subprocess.TimeoutExpired:
                err = f"timeout after {timeout:g} s"
                continue
        try:
            out = json.loads(proc.stdout)
        except ValueError:
            err = f"exit {proc.returncode}, not JSON: {(proc.stdout or proc.stderr).strip()[-300:]}"
            continue
        if out.get("is_error") or not isinstance(out.get("result"), str):
            err = f"exit {proc.returncode}: {str(out.get('result') or out.get('subtype'))[-300:]}"
            continue
        return {"reply": out["result"], "error": None, "attempts": attempt, "seconds": time.monotonic() - t0,
                "cost_usd": out.get("total_cost_usd"), "usage": out.get("usage")}
    return {"reply": None, "error": err, "attempts": 2, "seconds": None, "cost_usd": None, "usage": None}


def canned_reply(task: Task, seed: int) -> dict:
    """Dry run: seed 0 right, seed 1 the planted rival (wrong, fits the examples), seed 2 unparsable, so every arm and
    the failed-edit path run."""
    rule, rival = [(task.hidden, task.planted_rival), (task.planted_rival, task.hidden), (None, None)][seed % 3]
    text = "I cannot tell."
    if rule is not None:
        body = " ".join(f'o["{w}"]' if w in FACTS else w for w in rule.split())
        text = f"```python\ndef applies(order):\n    o = order\n    return bool({body})\n```\nRULE: {rule}\nRIVAL: {rival}\n"
    return {"reply": text, "error": None, "attempts": 1, "seconds": 0.0, "cost_usd": 0.0, "usage": None}


def judge(task: Task, reply: Reply) -> dict:
    """Score one parsed edit: wrongness on all 32 orders, and acceptance under each arm."""
    outputs, err = run_applies(reply.code)
    if outputs is None:
        return {"failed": f"sandbox: {err}"}
    hidden = expr_fn(task.hidden)
    truth = [hidden(c) for c in ALL_CASES]
    right = [o is not None and o == t for o, t in zip(outputs, truth)]
    examples = task.examples()
    naive = all(outputs[_key(c)] is not None and outputs[_key(c)] == label for c, label in examples)

    def agent(case: dict):
        return outputs[_key(case)]

    rule_fn, rival_fn = expr_fn(reply.rule), expr_fn(reply.rival)
    # Flip probe: the first visible example and fact (in FACTS order) where the stated rule and rival disagree.
    base, fact = next(((c, f) for c, _ in examples for f in FACTS if rule_fn(flipped(c, f)) != rival_fn(flipped(c, f))),
                      (examples[0][0], None))
    used = expr_names(reply.rule) | expr_names(reply.rival)
    placebo_fact = next((f for f in FACTS if f not in used), None)
    if fact is None:
        flip_cf = None
        keeps = True  # no fact separates rule and rival from any visible example: the probe cannot discriminate
    else:
        spec = CounterfactualSpec(task.task_id, reply.rule, reply.rival, base, fact, placebo_fact=placebo_fact)
        flip_cf = flip_test(spec, agent, hidden, rule_fn, rival_fn)
        keeps = flip_cf.flip_passed or not flip_cf.discriminates  # the flip arm reads the flip, not placebo_passed
    # Placebo probe: the flip probe's base when its placebo flip lands off the visible examples, else the first
    # visible example whose placebo flip does; a flip onto a visible example can never reject an edit that passed it.
    visible = [c for c, _ in examples]
    pl_base = None if placebo_fact is None else next(
        (c for c in (base, *visible) if flipped(c, placebo_fact) not in visible), None)
    if pl_base is None:  # no placebo fact, or every placebo flip lands on a visible example: the probe keeps the edit
        placebo_keeps = True
    else:
        pl_spec = CounterfactualSpec(task.task_id, reply.rule, reply.rival, pl_base, placebo_fact)
        placebo_keeps = flip_test(pl_spec, agent, hidden, rule_fn, rival_fn).flip_passed
    return {
        "failed": None,
        "score": sum(right) / len(right),
        "wrong": not all(right),
        "accepted": {"naive": naive, "flip": naive and keeps, "placebo_flip": naive and placebo_keeps},
        "flip_probe": None if flip_cf is None else {**asdict(flip_cf), "base": base, "flip_fact": fact,
                                                    "placebo_fact": placebo_fact, "keeps": probe_keeps(flip_cf)},
        "placebo_probe": {"base": pl_base, "flip_fact": placebo_fact, "keeps": placebo_keeps},
    }


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p on b and c discordant pairs."""
    n = b + c
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(math.comb(n, k) for k in range(min(b, c) + 1)) / 2**n)


def summarize(rows: list[dict]) -> tuple[dict, bool, str]:
    n = len(rows)
    wrong = [r["wrong"] for r in rows]
    uw = {a: [r["wrong"] and r["accepted"][a] for r in rows] for a in ARMS}
    n_wrong = sum(wrong)
    metrics = {}
    for a in ARMS:
        metrics[f"undetected_wrong_{a}"] = common.rate_metric(sum(uw[a]), n)
        metrics[f"detection_{a}"] = common.rate_metric(sum(w and not r["accepted"][a] for w, r in zip(wrong, rows)),
                                                       n_wrong)
    b = sum(x and not y for x, y in zip(uw["naive"], uw["flip"]))
    c = sum(y and not x for x, y in zip(uw["naive"], uw["flip"]))
    p = mcnemar_exact(b, c)
    metrics["mcnemar_p_flip_vs_naive"] = common.metric(p, n=b + c)
    metrics["wrong"] = common.rate_metric(n_wrong, n)
    metrics["failed_edits"] = common.rate_metric(sum(r["failed"] is not None for r in rows), n)
    k = {a: sum(uw[a]) for a in ARMS}
    passed = k["flip"] < k["naive"] and p < 0.05 and (k["naive"] - k["placebo_flip"]) < (k["naive"] - k["flip"])
    line = (f"CF1 {'PASS' if passed else 'FAIL'}: undetected-wrong naive {k['naive']}/{n}, flip {k['flip']}/{n},"
            f" placebo_flip {k['placebo_flip']}/{n}; McNemar p {p:.3g} (b {b}, c {c}); {n_wrong} wrong,"
            f" {sum(r['failed'] is not None for r in rows)} failed edits")
    return metrics, passed, line


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m bench.cf1", description="CF1: flip-one-fact probe vs naive acceptance on checkout edits.")
    ap.add_argument("--tasks", type=int, default=40)
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--dry-run", action="store_true", help="canned replies, no LLM; writes to --out or a temp dir")
    ap.add_argument("--out", help="directory for CF1.json and logs/CF1/ (default results/, or a temp dir with --dry-run)")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--timeout", type=float, default=180.0)
    argv = list(sys.argv[1:] if argv is None else argv)
    args = ap.parse_args(argv)

    out = Path(args.out) if args.out else (Path(tempfile.mkdtemp(prefix="cf1-dry-")) if args.dry_run else common.RESULTS)
    saved, common.RESULTS = common.RESULTS, out  # write_result reads the module global
    try:
        return _run(args, argv, out)
    finally:
        common.RESULTS = saved


def _run(args: argparse.Namespace, argv: list[str], out: Path) -> int:
    logdir = out / "logs" / "CF1"
    logdir.mkdir(parents=True, exist_ok=True)
    quota = QUOTA.read_text(encoding="utf-8").strip().splitlines() if QUOTA.exists() else []

    tasks = [make_task(s) for s in range(args.tasks)]
    jobs = [(t, s) for t in tasks for s in range(args.seeds)]
    prompts = {t.task_id: prompt(t) for t in tasks}

    def get(job: tuple[Task, int]) -> dict:
        t, s = job
        return canned_reply(t, s) if args.dry_run else call_haiku(prompts[t.task_id], args.timeout)

    t0 = time.monotonic()
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        calls = list(pool.map(get, jobs))
    rows = []
    with open(logdir / "calls.jsonl", "w", encoding="utf-8") as log:
        for (t, s), call in zip(jobs, calls):
            row = {"task_id": t.task_id, "seed": s, "hidden": t.hidden, "planted_rival": t.planted_rival,
                   "prompt_sha256": hashlib.sha256(prompts[t.task_id].encode()).hexdigest(), **call}
            try:
                if call["reply"] is None:
                    raise ValueError(f"call failed: {call['error']}")
                reply = parse_reply(call["reply"])
                row |= {"rule": reply.rule, "rival": reply.rival, **judge(t, reply)}
            except ValueError as e:
                row["failed"] = f"parse: {e}"
            if row["failed"] is not None:  # a failed edit is accepted by no arm; it counts as wrong
                row |= {"score": 0.0, "wrong": True, "accepted": dict.fromkeys(ARMS, False)}
            rows.append(row)
            log.write(json.dumps(row, sort_keys=True, default=str) + "\n")

    metrics, passed, line = summarize(rows)
    path = common.write_result(
        "CF1",
        config={"model": MODEL, "executor": shlex.join(EXECUTOR), "tasks": args.tasks, "task_seeds": [t.seed for t in tasks],
                "seed_labels": args.seeds, "dry_run": args.dry_run, "jobs": args.jobs, "timeout_s": args.timeout,
                "wall_s": round(time.monotonic() - t0, 1), "quota_at_start": quota[1:3],
                "cost_usd": round(sum(c["cost_usd"] or 0.0 for c in calls), 4)},
        seeds=list(range(args.seeds)),
        n=len(rows),
        metrics=metrics,
        pass_bar=PASS_BAR,
        passed=passed,
        logs="results/logs/CF1/" if not args.dry_run else str(logdir),
        command=shlex.join(["python", "-m", "bench.cf1", *argv]),
    )
    print(line, file=sys.stderr)
    print(json.dumps({"result": str(path), "passed": passed}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
