"""H1v2 (bench/STATEMENT.md H1, rerun in v0.2.0): `harness2-demo` with the v0.2 hook (mode auto) on its adopt step.

Same demo, confirm ledgers and control as v0.1.0 H1 (`bench.h1`); the hook now runs `gate(mode="auto")` with the
outcome declared binary (the eval scores 1 when the harness prints the exact signed total, else 0), so adoptions
route to EXACT on 40 distinct confirm cases; the Harness² hook runs with the cache off (DESIGN-V02 6). Pass: the
demo's own checks pass with the hook installed and every verdict is logged (results/logs/H1v2/verdicts.jsonl).

    .venv/bin/python -m bench.h1v2               # results/H1v2.json (refuses a dirty tree)
    .venv/bin/python -m bench.h1v2 --out DIR     # dry run to DIR (dirty tree allowed)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

from ams_gate.integrations import harness2 as hook
from bench import common
from bench.h1 import CASES, Run, _relative, make_eval

GATE: dict[str, Any] = {"alpha": 0.05, "max_pairs": 200, "outcome": "binary"}
PASS_BAR = ("the demo's own checks pass with the v0.2 hook installed, and the gate's verdicts are logged in "
            "results/H1v2.json")


def run_demo(out: Path, *, signed: bool = True, k: int = 2) -> Run:
    from harness2.cli.demo import main as demo_main

    scripts: set[str] = set()
    evaluate = make_eval(out / "confirm", signed=signed, scripts=scripts)
    hook.patch(evaluate=evaluate, cases=CASES, **GATE)
    try:
        rc = demo_main(["--output", str(out / "demo"), "--k", str(k)])
        verdicts = list(hook.verdicts)
    finally:
        hook.unpatch()
    report = out / "demo" / "demo.json"
    demo = json.loads(report.read_text(encoding="utf-8")) if report.is_file() else {}
    base = hashlib.sha256((out / "demo" / "base" / "scripts" / "summarize.py").read_bytes()).hexdigest()
    return Run(rc, demo, verdicts, len(scripts - {base}))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m bench.h1v2")
    ap.add_argument("--out", help="dry run: directory for H1v2.json and logs (dirty tree allowed)")
    argv = list(sys.argv[1:] if argv is None else argv)
    args = ap.parse_args(argv)
    if not args.out:
        common.require_clean()
    out = Path(args.out) if args.out else common.RESULTS
    logs = out / "logs" / "H1v2"
    logs.mkdir(parents=True, exist_ok=True)
    runs: dict[str, Run] = {}
    with tempfile.TemporaryDirectory(prefix="ams-gate-h1v2-") as tmp:
        for name, signed in (("primary", True), ("control", False)):
            runs[name] = run_demo(Path(tmp) / name, signed=signed)
        demo_log = _relative({n: {"exit_code": r.rc, "demo": r.demo} for n, r in runs.items()}, str(Path(tmp).resolve()))
        demo_log = _relative(demo_log, tmp)
    with (logs / "verdicts.jsonl").open("w", encoding="utf-8") as f:
        for name, r in runs.items():
            for label, v in r.verdicts:
                f.write(json.dumps({"run": name, "selection": label, **v.to_dict()}, sort_keys=True,
                                   default=lambda x: None) + "\n")
    (logs / "demo.json").write_text(json.dumps(demo_log, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    p, c = runs["primary"], runs["control"]
    p_acc = sum(v.verdict == "ACCEPT" for _, v in p.verdicts)
    c_acc = sum(v.verdict == "ACCEPT" for _, v in c.verdicts)
    demo_ok = p.rc == 0 and p.demo.get("failed") == 0 and p.demo.get("done") == p.demo.get("n_tasks")
    checks = {"demo_checks_pass": bool(demo_ok), "verdicts_logged": bool(p.verdicts)}
    seeds = sorted({s for r in runs.values() for _, v in r.verdicts for s in v.fresh_seeds})
    metrics = {
        "demo_checks_passed": common.metric(float(demo_ok), n=1),
        "demo_tasks_done": common.metric(float(p.demo.get("done", 0)), n=p.demo.get("n_tasks")),
        "gate_verdicts_logged": common.metric(float(len(p.verdicts)), n=len(p.verdicts)),
        "independent_comparisons": common.metric(float(p.comparisons), n=p.comparisons),
        "gate_accept_rate": common.rate_metric(p_acc, len(p.verdicts)),
        "mean_calls": common.metric(sum(v.calls or 0 for _, v in p.verdicts) / max(1, len(p.verdicts)),
                                    n=len(p.verdicts)),
        "control_accept_rate": common.rate_metric(c_acc, len(c.verdicts)),
    }
    config = {"gate": GATE, "confirm_cases": len(CASES), "routes": sorted({str(v.route) for _, v in p.verdicts}),
              "cache": "off (Harness2 hook, DESIGN-V02 6)", "accept_step": hook.ACCEPT_STEP,
              "control": "positive-only confirm ledgers: parent and child agree, the gate must not accept",
              "checks": checks}
    saved, common.RESULTS = common.RESULTS, out
    try:
        path = common.write_result("H1v2", config=config, seeds=seeds, n=p.comparisons, metrics=metrics,
                                   pass_bar=PASS_BAR, passed=all(checks.values()),
                                   logs="results/logs/H1v2/" if not args.out else str(logs),
                                   command="python -m bench.h1v2", allow_dirty=bool(args.out))
    finally:
        common.RESULTS = saved
    print(f"H1v2 {'PASS' if all(checks.values()) else 'FAIL'}: demo exit {p.rc}, {p_acc}/{len(p.verdicts)} adoptions "
          f"accepted; control {c_acc}/{len(c.verdicts)}; {path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
