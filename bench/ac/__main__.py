"""AC command line: live units are explicit commands and never run in `make verify`."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from bench.ac.corpus import build_corpus
from bench.ac.enforce import run_enforce_unit
from bench.ac.freeze import main as freeze_main
from bench.ac.labels import label_units
from bench.ac.loop import LOG_ROOT, completed_units, read_jsonl, run_unit, statement_v03_sha256
from bench.ac.margin import main as margin_main
from bench.ac.planted import PLANTED_FILE, PLANTED_SUMMARY, build_planted
from bench.ac.sandbox import Sandbox
from bench.ac.shadow import main as shadow_main
from bench.ac.tasks import TASKS
from bench.r1r2.executor import Executor, quota_left, under_quota_floor

RUN_SEEDS = (1, 2, 3, 4)


def _root(args: argparse.Namespace) -> Path:
    return Path(args.log_root) if args.log_root else LOG_ROOT


def _spent_account(left: dict[str, int]) -> dict[str, int]:
    """The floor reads the account `claude -p` spends: the CLAUDE_CONFIG_DIR basename when it names a quota-watch
    account, else every account (STATEMENT-V03, Common)."""
    name = Path(os.environ.get("CLAUDE_CONFIG_DIR", "")).name
    return {name: left[name]} if name in left else left


def cmd_run(args: argparse.Namespace) -> int:
    left = _spent_account(quota_left())
    if under_quota_floor(left):
        print(json.dumps({"stopped": "quota_floor", "left": left}))
        return 2
    ex = Executor()
    if args.enforce:
        doc = run_enforce_unit(args.task, args.seed, lock_path=args.enforce, proposer=ex, log_root=_root(args))
    else:
        doc = run_unit(args.task, args.seed, proposer=ex, log_root=_root(args))
    print(json.dumps(doc, sort_keys=True))
    return 0


def cmd_run_all(args: argparse.Namespace) -> int:
    ex = Executor()
    done = []
    seeds = (2, 3, 4) if args.enforce else RUN_SEEDS
    for task in TASKS:
        for seed in seeds:
            left = _spent_account(quota_left())
            if under_quota_floor(left):
                print(json.dumps({"stopped": "quota_floor", "left": left, "next": {"task": task, "seed": seed}}))
                return 2
            if args.enforce:
                done.append(run_enforce_unit(task, seed, lock_path=args.enforce, proposer=ex, log_root=_root(args)))
            else:
                done.append(run_unit(task, seed, proposer=ex, log_root=_root(args)))
    print(json.dumps({"units": len(done), "accepts": sum(u["accepts"] for u in done)}, sort_keys=True))
    return 0


def cmd_labels(args: argparse.Namespace) -> int:
    rows = label_units(_root(args), force=args.force)
    print(json.dumps({"units": len(rows), "heldout_gain": [r["heldout_gain"] for r in rows]}, sort_keys=True))
    return 0


def cmd_planted(args: argparse.Namespace) -> int:
    doc = build_planted(_root(args), n_per_class=args.n)
    out = {k: v for k, v in doc.items() if k != "items"}
    print(json.dumps(out, sort_keys=True))
    return 0


def cmd_corpus(args: argparse.Namespace) -> int:
    doc = build_corpus(_root(args), sandbox=Sandbox())
    print(json.dumps(doc, sort_keys=True))
    return 0


def summarize(root: Path) -> dict[str, object]:
    """AC.json content from the labelled shadow units: corpus size, gate traffic and each run's held-out gain."""
    import math

    from bench import common

    units = completed_units(root)
    if not units:
        raise ValueError(f"no completed AC units under {root}")
    per_unit, gains = [], []
    totals = {"proposals": 0, "gated": 0, "accepts": 0, "parse_fail": 0, "gate_calls": 0, "good": 0}
    for d, unit in units:
        if unit.get("statement_sha256") != statement_v03_sha256():
            raise ValueError(f"{d}: unit ran under another statement")
        held = json.loads((d / "heldout.json").read_text(encoding="utf-8"))
        props = read_jsonl(d / "proposals.jsonl")
        labels = read_jsonl(d / "labels.jsonl")
        row = {"task": unit["task"], "run_seed": unit["run_seed"], "proposals": len(props),
               "gated": sum(1 for r in props if r["gated"]), "accepts": sum(1 for r in props if r["accepted"]),
               "parse_fail": sum(1 for r in props if r["parse_fail"]), "gate_calls": sum(int(r["calls"]) for r in props),
               "good": sum(1 for r in labels if float(r["p"]) < 0.05), "heldout_gain": float(held["heldout_gain"])}
        per_unit.append(row)
        gains.append(row["heldout_gain"])
        for k in totals:
            totals[k] += int(row[k])
    metrics = {f"AC.{k}": common.metric(float(v), n=len(units)) for k, v in totals.items()}
    m = sum(gains) / len(gains)
    half = (1.959963984540054 * math.sqrt(sum((g - m) ** 2 for g in gains) / (len(gains) - 1)) / math.sqrt(len(gains))
            if len(gains) > 1 else None)
    metrics["AC.heldout_gain_mean"] = common.metric(m, m - half if half is not None else None,
                                                    m + half if half is not None else None, len(gains))
    metrics["AC.good_rate"] = common.rate_metric(totals["good"], totals["proposals"])
    return {"units": per_unit, "metrics": metrics, "n": totals["proposals"]}


def cmd_summary(args: argparse.Namespace) -> int:
    from bench import common

    got = summarize(_root(args))
    path = common.write_result("AC", config={"units": got["units"], "log_root": "results/logs/AC"}, seeds=[410],
                               n=int(got["n"]), metrics=got["metrics"],  # type: ignore[arg-type]
                               pass_bar="none: AC is the corpus for G2 to G5; it is reported, not gated",
                               passed=None, logs="results/logs/AC", command="python -m bench.ac summary")
    print(json.dumps({"wrote": str(path), "units": len(got["units"])}, sort_keys=True))  # type: ignore[arg-type]
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    root = _root(args)
    units = completed_units(root)
    partial = sorted(str(p) for p in root.glob("*/run*.partial-*")) if root.is_dir() else []
    labels = sum(1 for d, _u in units if (d / "labels.jsonl").is_file())
    planted = len(read_jsonl(root / PLANTED_FILE)) if (root / PLANTED_FILE).is_file() else 0
    corpus = len(read_jsonl(root / "corpus.jsonl")) if (root / "corpus.jsonl").is_file() else 0
    summary = {}
    if (root / PLANTED_SUMMARY).is_file():
        summary = json.loads((root / PLANTED_SUMMARY).read_text(encoding="utf-8"))
    print(json.dumps({"units": len(units), "labels": labels, "planted_rows": planted, "corpus_rows": corpus,
                      "partial": partial, "planted": summary}, sort_keys=True))
    return 0


def cmd_replay_enforce(args: argparse.Namespace) -> int:
    """Bench-only: replay the recorded enforce runs under the frozen lock whose ship rule FAILED (never a ship path)."""
    from bench.ac.enforce import replay_recorded

    got = replay_recorded(args.log_root or LOG_ROOT)
    print(json.dumps({k: v for k, v in got.items() if k != "rows"}, sort_keys=True))
    return 0 if got["reproduced"] == got["screened_rows"] else 1


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m bench.ac")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name: str, fn) -> argparse.ArgumentParser:
        q = sub.add_parser(name)
        q.set_defaults(fn=fn)
        q.add_argument("--log-root", default=None)
        return q

    r = add("run", cmd_run)
    r.add_argument("--task", required=True, choices=sorted(TASKS))
    r.add_argument("--seed", required=True, type=int)
    r.add_argument("--enforce", default=None, help="path to prescreen.enforce.lock.json")
    ra = add("run-all", cmd_run_all)
    ra.add_argument("--enforce", default=None, help="path to prescreen.enforce.lock.json")
    l = add("labels", cmd_labels)
    l.add_argument("--force", action="store_true")
    pl = add("planted", cmd_planted)
    pl.add_argument("-n", type=int, default=30)
    add("corpus", cmd_corpus)
    sh = add("shadow", shadow_main)
    sh.add_argument("--max-usd", type=float, default=None)
    add("freeze", freeze_main)
    add("margin", margin_main)
    add("status", cmd_status)
    add("summary", cmd_summary)
    add("replay-enforce", cmd_replay_enforce)
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    return int(args.fn(args))


if __name__ == "__main__":
    sys.exit(main())
