"""`ams-gate run` in mode auto (DESIGN-V02 11): the eval command, the human verdict line, offline steps, `--flip`."""

from __future__ import annotations

import json
import re
import shlex
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ams_gate.contracts import Verdict

_NUM = r"[+-]?(?:\d+\.?\d*(?:e[+-]?\d+)?|inf|nan)"


def human_line(v: Verdict, p_value: float | None = None) -> str:
    """One line (11.3). Every number on it is a JSON field at 4 significant digits; `parse_human_line` reads it back."""
    parts = [f"{v.verdict:<7} {v.paired_gain:+.4g}"]
    if v.stored_gain is not None:
        parts[0] += f" (stored {v.stored_gain:+.4g})"
    if v.verdict == "FUTILE" and v.min_effect is not None:
        parts[0] += f" < mde {v.min_effect:.4g}"
    if v.futility_e is not None and v.verdict == "FUTILE":
        parts.append(f"e_f {v.futility_e:.4g}")
    elif v.ci_low is not None and v.ci_low == v.ci_low and abs(v.ci_low) != float("inf"):
        parts.append(f"lcb {v.ci_low:+.4g}")
    parts.append(f"n {v.n}/{v.horizon}")
    parts.append(f"calls {v.calls} ({v.cached_parent_calls} cached)")
    if v.route == "EXACT" and p_value is not None:
        parts.append(f"exact McNemar p {p_value:.4g}")
    elif v.route:
        parts.append(f"{v.route} {v.guarantee}")
    cf = v.counterfactual or {}
    if cf.get("flip") not in (None, "not_run"):
        parts.append(f"flip {cf['flip']}")
    parts.append(f"stop {v.stop_reason}")
    return "  ".join(parts)


def parse_human_line(line: str) -> dict[str, Any]:
    """The JSON fields a human line carries (claim I2)."""
    out: dict[str, Any] = {}
    m = re.match(rf"^(\w+)\s+({_NUM})", line)
    if m:
        out["verdict"], out["paired_gain"] = m.group(1), float(m.group(2))
    for key, pat in (("stored_gain", rf"\(stored ({_NUM})\)"), ("min_effect", rf"< mde ({_NUM})"),
                     ("futility_e", rf"e_f ({_NUM})"), ("ci_low", rf"lcb ({_NUM})")):
        mm = re.search(pat, line)
        if mm:
            out[key] = float(mm.group(1))
    mm = re.search(r"n (\d+)/(\d+)", line)
    if mm:
        out["n"], out["horizon"] = int(mm.group(1)), int(mm.group(2))
    mm = re.search(r"calls (\d+) \((\d+) cached\)", line)
    if mm:
        out["calls"], out["cached_parent_calls"] = int(mm.group(1)), int(mm.group(2))
    mm = re.search(r"stop (\w+)", line)
    if mm:
        out["stop_reason"] = mm.group(1)
    return out


def parse_eval_output(stdout: str) -> Any:
    """The eval prints one JSON value on its last non-empty line: a number, a bool, or {"score": v, ...}."""
    lines = [ln for ln in stdout.splitlines() if ln.strip()]
    if not lines:
        raise ValueError("no output")
    v = json.loads(lines[-1])
    if isinstance(v, (bool, int, float)):
        return v
    if isinstance(v, dict) and isinstance(v.get("score"), (int, float)):
        return v
    raise ValueError(f"not a number, bool or {{\"score\": ...}}: {lines[-1]!r}")


def eval_command(template: str, log: dict[str, Any], timeout: float | None = None,
                 parse: Callable[[str], Any] = parse_eval_output) -> Any:
    """`--eval "<cmd with {candidate} {case} {seed}>"` (or v0.1 `--eval-cmd` with `parse=parse_float_output`): run
    without a shell for at most `timeout` seconds; a nonzero exit, a timeout or an unparsable line is retried once (the
    first completed score is kept), then EvalError ends the gate ERROR. Retries go to log["retries"]."""
    from ams_gate.auto.engine import EvalError
    from ams_gate.gate import EVAL_TIMEOUT_S, fill, validate_timeout

    limit = validate_timeout(EVAL_TIMEOUT_S if timeout is None else timeout)
    tokens = shlex.split(template)
    if not tokens:
        raise ValueError("--eval is empty")
    log.setdefault("retries", 0)

    def evaluate(candidate: str, case: str, seed: int) -> Any:
        argv = fill(tokens, candidate, case, seed)
        err = ""
        for attempt in range(2):
            if attempt:
                log["retries"] += 1
            try:
                proc = subprocess.run(argv, capture_output=True, text=True, check=False, timeout=limit)
            except subprocess.TimeoutExpired:
                err = f"timed out after {limit:g}s"
                continue
            if proc.returncode != 0:
                err = f"exit {proc.returncode}: {proc.stderr.strip()[-300:]}"
                continue
            try:
                return parse(proc.stdout)
            except ValueError as e:
                err = str(e)
        raise EvalError(f"eval failed twice on ({candidate}, {case}, {seed}): {err}")

    return evaluate


def run_flip(v: Verdict, spec_path: str) -> Verdict:
    """`--flip spec.json` after an ACCEPT: {"agent_cmd": ..., "oracle_cmd"?: ..., "specs": [...] or "spec": {...}}.
    A failed flip, a placebo match, or no discriminating probe turns ACCEPT into UNDISCRIMINATED (DESIGN 4.3) in the
    same record."""
    from dataclasses import replace

    from ams_gate.counterfactual.cli import _spec
    from ams_gate.counterfactual.probe import cmd_fn, discriminate, flip_test

    doc = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    raw = doc.get("specs") or [doc["spec"]]
    specs = [_spec(d) for d in raw]
    agent = cmd_fn(doc["agent_cmd"])
    oracle = cmd_fn(doc["oracle_cmd"]) if doc.get("oracle_cmd") else None
    results = [flip_test(s, agent, oracle) for s in specs]
    disc = [r for r in results if r.discriminates]
    flip = "pass" if disc and all(r.flip_passed for r in disc) else ("fail" if disc else "not_run")
    placebo_known = [r.placebo_passed for r in disc if r.placebo_passed is not None]
    placebo = "not_run" if not placebo_known else ("fail" if any(placebo_known) else "pass")
    out = discriminate(v, results)
    return replace(out, counterfactual={"flip": flip, "placebo": placebo})


def emit(v: Verdict, *, json_only: bool, p_value: float | None = None, pending: list[Any] | None = None) -> None:
    if not json_only:
        print(human_line(v, p_value) if v is not None else "KEEP_SAMPLING")
    print(v.to_json())
    del pending
    sys.stdout.flush()


def cli_run_auto(args: Any) -> int:
    """`ams-gate run` with mode auto: live (`--eval`, or v0.1 `--eval-cmd`) or offline (`--records`; with a case list,
    `--cases` or .ams-gate/confirm_cases.txt, a KEEP_SAMPLING step prints the next rows). The parent cache stays off
    here (DESIGN-V02 6)."""
    import os

    from ams_gate.auto import exact
    from ams_gate.auto.engine import gate_auto
    from ams_gate.cli import RUN_EXIT
    from ams_gate.contracts import read_jsonl
    from ams_gate.gate import _parse_bounds, parse_float_output

    log: dict[str, Any] = {}
    try:
        kw: dict[str, Any] = {
            "parent": args.parent, "child": args.child, "alpha": args.alpha, "min_gain": args.min_gain,
            "max_pairs": args.max_pairs, "bounds": _parse_bounds(args.bounds) if args.bounds else None,
            "selection": read_jsonl(args.selection) if args.selection else (), "outcome": args.outcome,
            "min_effect": args.min_effect, "alpha_f": args.alpha_f, "budget": args.budget, "horizon": args.horizon,
            "state_dir": args.state_dir, "cache": False, "log_extra": log, "return_state": True, "ledger": False,
            **getattr(args, "prescreen_kwargs", {}),
        }
        cases = None
        default_cases = os.path.join(args.state_dir, "confirm_cases.txt")
        cases_file = args.cases or (default_cases if os.path.exists(default_cases) else None)
        if cases_file:
            with open(cases_file, encoding="utf-8") as f:
                cases = [ln.strip() for ln in f if ln.strip()]
        if args.records:
            st, g = gate_auto(records=read_jsonl(args.records), cases=cases, **kw)
        else:
            if not cases:
                raise ValueError("live mode needs --cases (default .ams-gate/confirm_cases.txt)")
            ev = (eval_command(args.eval_json, log, args.timeout) if args.eval_json
                  else eval_command(args.eval_cmd, log, args.timeout, parse=parse_float_output))
            st, g = gate_auto(ev, cases=cases, **kw)
        if st.status == "KEEP_SAMPLING":
            rows = [{"case": r.case, "seed": r.seed} for r in st.pending]
            if not args.json:
                print(f"KEEP_SAMPLING  n {st.t}/{st.horizon}  next {len(rows)} row(s)")
            print(json.dumps({"status": "KEEP_SAMPLING", "t": st.t, "horizon": st.horizon, "next_rows": rows},
                             sort_keys=True))
            return RUN_EXIT["KEEP_SAMPLING"]
        v = st.verdict
        if args.flip and v.verdict == "ACCEPT":
            v = run_flip(v, args.flip)
        # the ledger line is written after --flip, so a downgrade to UNDISCRIMINATED is what the loop records (9)
        from ams_gate.auto.engine import gate_stats
        from ams_gate.auto.many import append_ledger

        append_ledger(args.state_dir, v, parent=args.parent, child=args.child, cache=False, in_contract=True,
                      stats=gate_stats(g) if g is not None else None, extra=log)
    except (ValueError, OSError, KeyError) as e:
        print(f"ams-gate run: {e}", file=sys.stderr)
        return 2
    p = None
    if v.route == "EXACT" and v.n and g is not None:
        p = exact.p_acc(int(g.st["b"][0]), int(g.st["c"][0]))
    emit(v, json_only=args.json, p_value=p)
    return RUN_EXIT[v.verdict]
