"""Composition tests for S7 (results/*.json schema) and S8 (report.render --check)."""

from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import ams_gate

VALID_ARMS = {"N0", "K1", "S1", "CF1", "R1", "R2", "H1"}
NULL_PASS_ARMS = {"R1", "R2"}
REQUIRED_RESULT_KEYS = {
    "arm", "statement_sha256", "git_commit", "command", "config",
    "seeds", "n", "metrics", "pass_bar", "passed", "logs",
}
REQUIRED_METRIC_KEYS = {"value", "ci_low", "ci_high", "n"}


def _repo_root() -> Path:
    pkg_root = Path(ams_gate.__file__).resolve().parent.parent
    if (pkg_root / "pyproject.toml").exists():
        return pkg_root
    return Path.cwd()


def _is_number(val: object) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and not math.isnan(float(val))


def _make_report_copy(tmp_path: Path) -> Path:
    root = _repo_root()
    if not (root / "report" / "render.py").is_file():
        pytest.skip("report/render.py not present yet")
    work = tmp_path / "repo_copy"
    work.mkdir()
    shutil.copytree(root / "report", work / "report")
    if (root / "results").is_dir():
        shutil.copytree(root / "results", work / "results")
    else:
        (work / "results").mkdir()
    if (root / "site").is_dir():
        shutil.copytree(root / "site", work / "site")
    else:
        (work / "site").mkdir()
    if (root / "bench").is_dir():
        shutil.copytree(root / "bench", work / "bench")
    if (root / "README.md").is_file():
        shutil.copy2(root / "README.md", work / "README.md")
    return work


def _run_render(work: Path, *args: str) -> subprocess.CompletedProcess[str]:
    root = _repo_root()
    env = dict(os.environ)
    existing = env.get("PYTHONPATH", "")
    parts = [str(work), str(root)] + ([existing] if existing else [])
    env["PYTHONPATH"] = os.pathsep.join(parts)
    return subprocess.run(
        [sys.executable, "-m", "report.render", *args],
        cwd=str(work),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_results_json_schema_if_present() -> None:
    root = _repo_root()
    results_dir = root / "results"
    files = sorted(results_dir.glob("*.json")) if results_dir.is_dir() else []
    if not files:
        pytest.skip("no results/*.json files present yet")

    stmt_path = root / "bench" / "STATEMENT.md"
    stmt_sha = hashlib.sha256(stmt_path.read_bytes()).hexdigest() if stmt_path.is_file() else None

    for path in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        assert isinstance(data, dict), f"{path.name} must be a JSON object"
        assert REQUIRED_RESULT_KEYS.issubset(data.keys()), f"{path.name} missing keys"
        assert data["arm"] == path.stem and data["arm"] in VALID_ARMS
        assert isinstance(data["statement_sha256"], str) and len(data["statement_sha256"]) == 64
        if stmt_sha is not None:
            assert data["statement_sha256"] == stmt_sha, f"{path.name} statement_sha256 mismatch"
        assert isinstance(data["git_commit"], str) and len(data["git_commit"]) > 0
        assert isinstance(data["command"], str) and len(data["command"]) > 0
        assert isinstance(data["config"], dict)
        assert isinstance(data["seeds"], list)
        assert isinstance(data["n"], int) and not isinstance(data["n"], bool) and data["n"] >= 0
        assert isinstance(data["pass_bar"], str)
        assert data["logs"] is None or isinstance(data["logs"], str)
        if data["arm"] in NULL_PASS_ARMS:
            assert data["passed"] is None, f"{path.name} must have passed=null"
        else:
            assert data["passed"] is None or isinstance(data["passed"], bool)

        metrics = data["metrics"]
        assert isinstance(metrics, dict) and len(metrics) >= 1
        for mname, metric in metrics.items():
            assert isinstance(metric, dict), f"{path.name}:{mname} must be an object"
            assert REQUIRED_METRIC_KEYS.issubset(metric.keys()), f"{path.name}:{mname} missing keys"
            assert _is_number(metric["value"]), f"{path.name}:{mname} value invalid"
            assert metric["ci_low"] is None or _is_number(metric["ci_low"])
            assert metric["ci_high"] is None or _is_number(metric["ci_high"])
            if metric["ci_low"] is not None and metric["ci_high"] is not None:
                assert float(metric["ci_low"]) <= float(metric["ci_high"])
            assert isinstance(metric["n"], int) and not isinstance(metric["n"], bool) and metric["n"] >= 0


def test_report_render_and_check_drift_detection(tmp_path: Path) -> None:
    work = _make_report_copy(tmp_path)

    rendered = _run_render(work)
    assert rendered.returncode == 0, rendered.stderr
    readme = work / "README.md"
    writeup = work / "site" / "writeup.md"
    assert readme.is_file() and writeup.is_file()

    check_clean = _run_render(work, "--check")
    assert check_clean.returncode == 0, check_clean.stderr

    readme.write_text(readme.read_text(encoding="utf-8") + "\n<!-- drift -->\n", encoding="utf-8")
    assert _run_render(work, "--check").returncode == 1

    assert _run_render(work).returncode == 0
    assert _run_render(work, "--check").returncode == 0

    writeup.write_text(writeup.read_text(encoding="utf-8") + "\n<!-- drift -->\n", encoding="utf-8")
    assert _run_render(work, "--check").returncode == 1


def test_report_check_rejects_unallowed_numeral_in_template(tmp_path: Path) -> None:
    work = _make_report_copy(tmp_path)
    templates = sorted((work / "report" / "templates").glob("*.md"))
    if not templates:
        pytest.skip("no report/templates/*.md files present")

    tpl = templates[0]
    tpl.write_text(tpl.read_text(encoding="utf-8") + "\nUnregistered measurement: 987654321.\n", encoding="utf-8")
    _run_render(work)
    check = _run_render(work, "--check")
    assert check.returncode == 1
