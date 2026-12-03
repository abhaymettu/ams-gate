"""H1 (bench/STATEMENT.md): `harness2-demo` with the ams-gate hook on its adopt step.

The demo's scripted editor drops the base harness's positive-only filter, so the adopted harness sums signed
ledgers. The hook gates each adoption on 40 fresh confirm ledgers the demo never saw (case x seed -> a deterministic
signed ledger), scoring 1 when the harness prints the exact signed total. A control run uses positive-only ledgers,
on which parent and child agree, so the gate has nothing to confirm and must not accept.

Each gated adoption draws seeds no other adoption used, so its verdict rests on its own fresh pairs. The demo's
scripted editor makes the same edit every time, so the verdicts replicate one harness comparison on disjoint data:
`independent_comparisons` counts the distinct (base, adopted) script pairs, the honest independent n.

    .venv/bin/python -m bench.h1
"""

from __future__ import annotations

import hashlib
import json
import random
import subprocess
import sys
import tempfile
from decimal import Decimal
from pathlib import Path
from typing import Any, NamedTuple

from ams_gate.contracts import Verdict
from ams_gate.integrations import harness2 as hook
from bench.common import RESULTS, metric, rate_metric, write_result

CASES = [f"confirm-{i:02d}" for i in range(40)]
GATE: dict[str, Any] = {"mode": "sequential", "alpha": 0.05, "max_pairs": 200, "batch": 10, "min_pairs": 20}
PASS_BAR = ("the demo's own checks pass with the hook installed, and the gate's verdicts are logged in "
            "results/H1.json")
LOGS = RESULTS / "logs" / "H1"


def ledger(case: str, seed: int, *, signed: bool = True) -> list[Decimal]:
    """A deterministic ledger for (case, seed): 3 to 6 amounts, each negative with probability 1/2 when signed."""
    rng = random.Random(f"{case}|{seed}")
    out = []
    for _ in range(rng.randint(3, 6)):
        amount = Decimal(rng.randint(1, 20000)) / 100
        out.append(-amount if signed and rng.random() < 0.5 else amount)
    return out


def make_eval(work: Path, *, signed: bool = True, scripts: set[str] | None = None):
    """evaluate(harness_dir, case, seed): 1.0 when the harness's summarize script prints the exact signed total.
    The eval is deterministic, so scores are cached by (script sha256, case, seed); the hook gives every adoption
    its own seeds, so no cached score is shared between two verdicts. `scripts`, when given, collects the sha256
    of every script it ran."""
    work.mkdir(parents=True, exist_ok=True)
    cache: dict[tuple[str, str, int], float] = {}
    seen: set[str] = scripts if scripts is not None else set()

    def evaluate(harness_dir: Path, case: str, seed: int) -> float:
        script = harness_dir / "scripts" / "summarize.py"
        sha = hashlib.sha256(script.read_bytes()).hexdigest()
        seen.add(sha)
        key = (sha, case, seed)
        if key not in cache:
            amounts = ledger(case, seed, signed=signed)
            src = work / f"{case}-{seed}.csv"
            src.write_text("amount\n" + "".join(f"{a}\n" for a in amounts), encoding="utf-8")
            proc = subprocess.run([sys.executable, str(script), str(src)], capture_output=True, text=True,
                                  timeout=30, check=False)
            cache[key] = float(proc.returncode == 0
                               and proc.stdout.strip() == f"Total: {sum(amounts, Decimal(0)):.2f}")
        return cache[key]

    return evaluate


class Run(NamedTuple):
    rc: int  # harness2-demo exit code
    demo: dict[str, Any]  # the demo's own demo.json
    verdicts: list[tuple[str, Verdict]]  # (selection label, verdict) per gated adoption
    comparisons: int = 0  # distinct (base, adopted) script pairs the verdicts compared


def run_demo(out: Path, *, signed: bool = True, k: int = 2) -> Run:
    """Run harness2-demo's own entry point with the hook installed; return (exit code, demo.json, verdicts,
    distinct comparisons)."""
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


def _relative(doc: Any, tmp: str) -> Any:
    """`doc` with every absolute path under the temp run dir or the repo written relative."""
    text = json.dumps(doc).replace(tmp, "<tmp>").replace(str(RESULTS.parent), ".")
    return json.loads(text)


def main() -> int:
    LOGS.mkdir(parents=True, exist_ok=True)
    runs: dict[str, Run] = {}
    with tempfile.TemporaryDirectory(prefix="ams-gate-h1-") as tmp:
        for name, signed in (("primary", True), ("control", False)):
            runs[name] = run_demo(Path(tmp) / name, signed=signed)
        demo_log = _relative({n: {"exit_code": r.rc, "demo": r.demo} for n, r in runs.items()}, str(Path(tmp).resolve()))
        demo_log = _relative(demo_log, tmp)
    with (LOGS / "verdicts.jsonl").open("w", encoding="utf-8") as f:
        for name, r in runs.items():
            for label, v in r.verdicts:
                f.write(json.dumps({"run": name, "selection": label, **v.to_dict()}, sort_keys=True) + "\n")
    (LOGS / "demo.json").write_text(json.dumps(demo_log, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    p, c = runs["primary"], runs["control"]
    p_acc = sum(v.verdict == "ACCEPT" for _, v in p.verdicts)
    c_acc = sum(v.verdict == "ACCEPT" for _, v in c.verdicts)
    demo_ok = p.rc == 0 and p.demo.get("failed") == 0 and p.demo.get("done") == p.demo.get("n_tasks")
    passed = bool(demo_ok and p.verdicts)
    seeds = sorted({s for r in runs.values() for _, v in r.verdicts for s in v.fresh_seeds})
    metrics = {
        "demo_checks_passed": metric(float(demo_ok), n=1),
        "demo_tasks_done": metric(float(p.demo.get("done", 0)), n=p.demo.get("n_tasks")),
        "gate_verdicts_logged": metric(float(len(p.verdicts)), n=len(p.verdicts)),
        "independent_comparisons": metric(float(p.comparisons), n=p.comparisons),
        "control_independent_comparisons": metric(float(c.comparisons), n=c.comparisons),
        "gate_accept_rate": rate_metric(p_acc, len(p.verdicts)),
        "mean_paired_gain": metric(sum(v.paired_gain for _, v in p.verdicts) / max(1, len(p.verdicts)),
                                   n=len(p.verdicts)),
        "control_accept_rate": rate_metric(c_acc, len(c.verdicts)),
        "control_demo_tasks_failed": metric(float(c.demo.get("failed", 0)), n=c.demo.get("n_tasks")),
    }
    config = {"gate": GATE, "confirm_cases": len(CASES), "demo_args": ["--output", "<tmp>/demo"],
              "control": "positive-only confirm ledgers: parent and child agree, the gate must not accept",
              "accept_step": hook.ACCEPT_STEP}
    out = write_result("H1", config=config, seeds=seeds, n=p.comparisons, metrics=metrics, pass_bar=PASS_BAR,
                       passed=passed, logs="results/logs/H1/", command="python -m bench.h1")
    print(f"H1 {'passed' if passed else 'FAILED'}: demo exit {p.rc}, {p.demo.get('done')}/"
          f"{p.demo.get('n_tasks')} tasks; {p_acc}/{len(p.verdicts)} adoptions accepted on disjoint fresh pairs "
          f"({p.comparisons} independent comparison(s)); control {c_acc}/{len(c.verdicts)} accepted, "
          f"{c.demo.get('failed')} task(s) failed. {out.relative_to(RESULTS.parent)}", file=sys.stderr)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
