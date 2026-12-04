"""The packaged selftest carries the three lint golden vectors and stays green."""

from __future__ import annotations

import subprocess
import sys

from ams_gate.install import selftest_report


def test_lint_golden_vectors_in_selftest() -> None:
    """C232: the golden vectors cover one noop drop, one answer_leak drop and one id-collision PASS."""
    rows = {r["name"]: r for r in selftest_report()}
    for name in ("lint_noop", "lint_answer_leak", "lint_case_collision"):
        assert rows[name]["ok"] is True
    assert rows["lint_noop"]["verdict"] == "DROP"
    assert rows["lint_answer_leak"]["verdict"] == "DROP"
    assert rows["lint_case_collision"]["verdict"] == "PASS"


def test_ams_gate_selftest_cli_green() -> None:
    proc = subprocess.run([sys.executable, "-m", "ams_gate.cli", "selftest"], capture_output=True, text=True,
                          check=False)
    assert proc.returncode == 0, proc.stderr + proc.stdout
