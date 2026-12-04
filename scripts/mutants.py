"""Hand-written mutation testing for the Stage-0 prescreen.

Each mutant is an exact (file, old snippet, new snippet) triple applied to a temporary copy of the tree. A mutant is
killed only when its deciding prescreen tests fail. No network or TypeSafe key is involved: the tests use loopback
capture servers and synthetic fixtures.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

MUTANTS = [
    {
        "name": "tau boundary made exclusive",
        "file": "ams_gate/prescreen/jev.py",
        "old": 'action = "DROP" if max_score >= tau else "PASS"',
        "new": 'action = "DROP" if max_score > tau else "PASS"',
        "tests": ["tests/test_prescreen_egress.py::test_threshold_is_exact_and_trace_truncation"],
    },
    {
        "name": "tau boundary lowered",
        "file": "ams_gate/prescreen/jev.py",
        "old": 'action = "DROP" if max_score >= tau else "PASS"',
        "new": 'action = "DROP" if max_score > tau - 0.5 else "PASS"',
        "tests": ["tests/test_prescreen_egress.py::test_threshold_is_exact_and_trace_truncation"],
    },
    {
        "name": "boolean probabilities accepted",
        "file": "ams_gate/prescreen/jev.py",
        "old": "return type(x) in (int, float) and math.isfinite(float(x)) and 0.0 <= float(x) <= 1.0",
        "new": "return math.isfinite(float(x)) and 0.0 <= float(x) <= 1.0",
        "tests": ["tests/test_prescreen_failopen_live.py::test_schema_errors_pass_exactly"],
    },
    {
        "name": "redirects followed",
        "file": "ams_gate/prescreen/jev.py",
        "old": "urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirectHandler)",
        "new": "urllib.request.build_opener(urllib.request.ProxyHandler({}))",
        "tests": ["tests/test_prescreen_egress.py::test_redirect_is_not_followed_and_authorization_is_not_resent"],
    },
    {
        "name": "wrong model accepted",
        "file": "ams_gate/prescreen/jev.py",
        "old": 'doc.get("model") != MODEL_ID',
        "new": "False",
        "tests": ["tests/test_prescreen_failopen_live.py::test_schema_errors_pass_exactly"],
    },
    {
        "name": "exceptions drop instead of pass",
        "file": "ams_gate/prescreen/__init__.py",
        "old": 'return _error_pass(f"error:{type(e).__name__}")',
        "new": 'return replace(_error_pass(f"error:{type(e).__name__}"), action="DROP", status="ok")',
        "tests": ["tests/test_prescreen_failopen.py"],
    },
    {
        "name": "circuit threshold thirty",
        "file": "ams_gate/prescreen/__init__.py",
        "old": 'if circuit["errors"] >= 3:',
        "new": 'if circuit["errors"] >= 30:',
        "tests": ["tests/test_prescreen_failopen_live.py::test_circuit_opens_after_three_consecutive_errors"],
    },
    {
        "name": "audit fraction ignored",
        "file": "ams_gate/prescreen/jev.py",
        "old": 'if action == "DROP" and enforce and audit_selected(lock_sha, req_hash, rho):',
        "new": 'if action == "DROP" and enforce and False:',
        "tests": ["tests/test_prescreen_killswitch.py::test_audit_selection_is_deterministic_and_independent_of_rows"],
    },
    {
        "name": "kill switch folds outside rotation",
        "file": "ams_gate/prescreen/killswitch.py",
        "old": '    state["pending"].append(1 if accepted else 0)\n    save_state(state_dir, state)',
        "new": '    state["pending"].append(1 if accepted else 0)\n    fold(state, state["pending"])\n    state["pending"] = []\n    save_state(state_dir, state)',
        "tests": ["tests/test_prescreen_killswitch.py::test_pending_outcomes_fold_only_on_rotation"],
    },
    {
        "name": "noop normalization without casefold",
        "file": "ams_gate/prescreen/lint.py",
        "old": 'return " ".join(unicodedata.normalize("NFKC", text).split()).casefold()',
        "new": 'return " ".join(unicodedata.normalize("NFKC", text).split())',
        "tests": ["tests/test_prescreen_lint.py"],
    },
    {
        "name": "answer leak without token boundaries",
        "file": "ams_gate/prescreen/lint.py",
        "old": "if not _word_char(before) and not _word_char(after):",
        "new": "if True:",
        "tests": ["tests/test_prescreen_lint.py"],
    },
    {
        "name": "answer leak eight character floor removed",
        "file": "ams_gate/prescreen/lint.py",
        "old": "if len(target) < 8 or not any(not ch.isdigit() for ch in target) or target in case_ids:",
        "new": "if len(target) < 1 or not any(not ch.isdigit() for ch in target) or target in case_ids:",
        "tests": ["tests/test_prescreen_lint.py"],
    },
    {
        "name": "screened exit zero",
        "file": "ams_gate/cli.py",
        "old": '"ERROR": 15, "SCREENED": 16}',
        "new": '"ERROR": 15, "SCREENED": 0}',
        "tests": ["tests/test_prescreen_screened.py::test_cli_exit_16_and_missing_text_exit_2"],
    },
    {
        "name": "response store ignored",
        "file": "ams_gate/prescreen/jev.py",
        "old": "cached_response = read_response(state_dir, req_hash)",
        "new": "cached_response = None",
        "tests": ["tests/test_prescreen_store.py::test_replay_hits_store_with_zero_network_calls"],
    },
    {
        "name": "spend cap ignored",
        "file": "ams_gate/prescreen/jev.py",
        "old": 'if float(spend["total_usd"]) >= float(lock_doc["spend_cap_usd"]):',
        "new": 'if False and float(spend["total_usd"]) >= float(lock_doc["spend_cap_usd"]):',
        "tests": ["tests/test_prescreen_store.py::test_spend_cap_stops_later_sends"],
    },
    {
        "name": "traces not truncated",
        "file": "ams_gate/prescreen/jev.py",
        "old": "traces.append(clean(str(trace)[:TRACE_CHARS]))",
        "new": "traces.append(clean(str(trace)))",
        "tests": ["tests/test_prescreen_egress.py::test_threshold_is_exact_and_trace_truncation"],
    },
]


def copy_tree(dst: Path) -> None:
    for name in ("ams_gate", "tests", "bench", "scripts"):
        shutil.copytree(ROOT / name, dst / name, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    shutil.copy2(ROOT / "pyproject.toml", dst / "pyproject.toml")


def apply_mutant(tree: Path, mutant: dict) -> None:
    path = tree / mutant["file"]
    text = path.read_text(encoding="utf-8")
    if mutant["old"] not in text:
        raise RuntimeError(f"snippet not found in {mutant['file']}")
    path.write_text(text.replace(mutant["old"], mutant["new"], 1), encoding="utf-8")


def run_tests(tests: list[str], mutant: dict | None) -> tuple[int, str]:
    """Run tests on a temporary copy of the tree, with the mutant applied when one is given."""
    with tempfile.TemporaryDirectory(prefix="ams-gate-mutant-") as raw:
        tree = Path(raw)
        copy_tree(tree)
        if mutant is not None:
            apply_mutant(tree, mutant)
        env = os.environ.copy()
        env["PYTHONPATH"] = str(tree) + os.pathsep + env.get("PYTHONPATH", "")
        env.pop("TYPESAFE_API_KEY", None)
        cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *tests]
        proc = subprocess.run(cmd, cwd=tree, env=env, capture_output=True, text=True, timeout=300, check=False)
        return proc.returncode, "\n".join((proc.stdout + proc.stderr).splitlines()[-8:])


def run_one(mutant: dict) -> tuple[bool, str]:
    try:
        code, tail = run_tests(mutant["tests"], mutant)
    except RuntimeError as e:
        return False, str(e)
    return code != 0, tail


def main() -> int:
    # A kill only means something when the same tests pass on the unmutated tree.
    deciding = sorted({t for m in MUTANTS for t in m["tests"]})
    code, tail = run_tests(deciding, None)
    if code != 0:
        print(f"baseline: the unmutated tree fails its deciding tests; no mutant is scored\n{tail}", file=sys.stderr)
        return 2
    print(f"baseline: {len(deciding)} deciding test targets pass on the unmutated tree", flush=True)
    rows = []
    for mutant in MUTANTS:
        killed, detail = run_one(mutant)
        rows.append((mutant["name"], killed, detail))
        print(f"{'KILLED' if killed else 'SURVIVED'}  {mutant['name']}", flush=True)
    print("\nmutant kill table")
    print("mutant\tresult")
    for name, killed, _detail in rows:
        print(f"{name}\t{'killed' if killed else 'SURVIVED'}")
    survivors = [(name, detail) for name, killed, detail in rows if not killed]
    if survivors:
        print("\nsurvivor details:", file=sys.stderr)
        for name, detail in survivors:
            print(f"--- {name}\n{detail}", file=sys.stderr)
    print(f"{len(rows) - len(survivors)}/{len(rows)} mutants killed")
    return 0 if not survivors else 1


if __name__ == "__main__":
    raise SystemExit(main())
