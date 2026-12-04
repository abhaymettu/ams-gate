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
from bench.ac.loop import LOG_ROOT, completed_units, read_jsonl, run_unit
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
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    return int(args.fn(args))


if __name__ == "__main__":
    sys.exit(main())
