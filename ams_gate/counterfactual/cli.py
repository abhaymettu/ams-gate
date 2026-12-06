"""`ams-gate counterfactual` and `ams-gate placebo`. Human line on stderr, JSON on stdout."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import asdict
from typing import Any

from ams_gate.contracts import CounterfactualResult, CounterfactualSpec, read_jsonl
from ams_gate.counterfactual.probe import cmd_fn, flip_test, placebo_gate, probe_keeps

__all__ = ["cli_counterfactual", "cli_placebo"]

_SPEC_FIELDS = ("task_id", "rule", "rival", "base_case", "flip_fact", "placebo_fact", "oracle_cmd")


def _spec(d: Any) -> CounterfactualSpec:
    if not isinstance(d, dict):
        raise TypeError("a spec is a JSON object")
    unknown = sorted(set(d) - set(_SPEC_FIELDS))
    if unknown:
        raise ValueError(f"unknown spec field(s): {', '.join(unknown)}")
    missing = [k for k in _SPEC_FIELDS[:5] if k not in d]
    if missing:
        raise ValueError(f"spec {d.get('task_id', '?')} lacks {', '.join(missing)}")
    if not isinstance(d["base_case"], dict):
        raise TypeError("base_case is a JSON object of facts")
    return CounterfactualSpec(**{k: d[k] for k in _SPEC_FIELDS if k in d})


def _summary(spec: CounterfactualSpec, r: CounterfactualResult) -> str:
    if not r.discriminates:
        return (f"{r.task_id}: NOT DISCRIMINATING: rule and rival agree once {spec.flip_fact} flips, so the probe"
                " cannot tell them apart and vouches for nothing; pick a flip_fact where they disagree")
    if not r.flip_passed:
        return f"{r.task_id}: FAIL flip_failed: flipping {spec.flip_fact}, the agent disagrees with the oracle"
    if r.placebo_passed:
        return (f"{r.task_id}: FAIL placebo_matched: flipping {spec.placebo_fact}, which neither rule reads, moved the"
                f" output as flipping {spec.flip_fact} did")
    tail = f"; placebo flip of {spec.placebo_fact} left it alone" if spec.placebo_fact else ""
    return f"{r.task_id}: PASS: flipping {spec.flip_fact}, the agent matches the oracle where rule and rival disagree{tail}"


def cli_counterfactual(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(
        prog="ams-gate counterfactual",
        description="Flip one fact where an edit's stated rule and its rival disagree; check the agent against the"
        " oracle. Exit 0 when at least one probe discriminates and every discriminating probe passes, 1 otherwise,"
        " 2 on a usage error.",
    )
    ap.add_argument("--spec", required=True, help="JSON CounterfactualSpec, or a list of them; rule and rival are"
                    " Python boolean expressions over the case's facts")
    ap.add_argument("--agent-cmd", required=True, help="command reading a case JSON on stdin, printing its output")
    ap.add_argument("--oracle-cmd", help="the same for the expected output; overrides spec oracle_cmd")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 2
    try:
        with open(args.spec, encoding="utf-8") as f:
            raw = json.load(f)
        specs = [_spec(d) for d in (raw if isinstance(raw, list) else [raw])]
        agent = cmd_fn(args.agent_cmd)
        oracle = cmd_fn(args.oracle_cmd) if args.oracle_cmd else None
        results = [flip_test(s, agent, oracle) for s in specs]
    except (ValueError, TypeError, KeyError, OSError, subprocess.SubprocessError) as e:  # one line, exit 2
        print(f"ams-gate counterfactual: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    for s, r in zip(specs, results):
        print(_summary(s, r), file=sys.stderr)
    out = [asdict(r) for r in results]
    print(json.dumps(out if isinstance(raw, list) else out[0], sort_keys=True))
    return _exit_code(results)


def _exit_code(results: list[CounterfactualResult]) -> int:
    """0 when at least one probe discriminates and every discriminating probe keeps; no discriminating probe vouches
    for nothing, so it exits 1."""
    disc = [r for r in results if r.discriminates]
    return 0 if disc and all(probe_keeps(r) for r in disc) else 1


def cli_placebo(argv: list[str]) -> int:
    from ams_gate.cli import RUN_EXIT
    from ams_gate.gate import _eval_cmd, _parse_bounds
    from ams_gate.stats.bounds import BOUNDS

    ap = argparse.ArgumentParser(prog="ams-gate placebo",
                                 description="Gate an edit (child) against its placebo (parent) on fresh pairs."
                                 " Exit codes as `ams-gate run`.")
    ap.add_argument("--edit-cmd", required=True, help="'CMD {case} {seed}', score on the last stdout line")
    ap.add_argument("--placebo-cmd", required=True, help="the same for the placebo edit")
    ap.add_argument("--cases", required=True, help="file with one case per line")
    ap.add_argument("--selection", help="EvalRecord .jsonl of the runs that picked the edit (candidates edit, placebo)")
    ap.add_argument("--mode", choices=tuple(BOUNDS), default="sequential")
    ap.add_argument("--bounds", help="LO,HI score bounds (required for --mode betting)")
    ap.add_argument("--alpha", type=float, default=0.05)
    ap.add_argument("--min-gain", type=float, default=0.0)
    ap.add_argument("--max-pairs", type=int, default=200)
    ap.add_argument("--batch", type=int, default=10)
    ap.add_argument("--min-pairs", type=int, default=20)
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 2
    try:
        with open(args.cases, encoding="utf-8") as f:
            cases = [ln.strip() for ln in f if ln.strip()]
        edit, placebo = _eval_cmd(args.edit_cmd), _eval_cmd(args.placebo_cmd)
        v = placebo_gate(
            lambda c, s: edit("edit", c, s),
            lambda c, s: placebo("placebo", c, s),
            cases=cases,
            selection=read_jsonl(args.selection) if args.selection else (),
            mode=args.mode,
            bounds=_parse_bounds(args.bounds) if args.bounds else None,
            alpha=args.alpha,
            min_gain=args.min_gain,
            max_pairs=args.max_pairs,
            batch=args.batch,
            min_pairs=args.min_pairs,
        )
    except (ValueError, OSError, KeyError) as e:
        print(f"ams-gate placebo: {e}", file=sys.stderr)
        return 2
    print(f"edit vs placebo: {v.summary()}", file=sys.stderr)
    print(v.to_json())
    return RUN_EXIT[v.verdict]
