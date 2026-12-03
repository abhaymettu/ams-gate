"""Composition tests for S6: integrations (hillclimb, gepa, harness2) and install CLI lifecycle."""

from __future__ import annotations

import hashlib
import importlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from ams_gate import gate, install
from ams_gate.contracts import EvalRecord, Verdict
from ams_gate.integrations import hillclimb

VALID_HOSTS = {"claude-code", "codex", "opencode", "cursor", "generic"}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _snapshot(root: Path, *, ignore_kelley: bool = False) -> dict[str, bytes]:
    snap: dict[str, bytes] = {}
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root)
        if ignore_kelley and ".ams-gate" in rel.parts:
            continue
        snap[rel.as_posix()] = p.read_bytes()
    return snap


def _run_kelley(cmd: str, repo: Path | None = None, *, pass_repo: bool = True) -> subprocess.CompletedProcess[str]:
    cwd = str(repo) if repo is not None else None
    args = [sys.executable, "-m", "ams_gate.cli", cmd]
    if repo is not None and pass_repo:
        args.append(str(repo))
    proc = subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=False)
    if proc.returncode == 2 and repo is not None and pass_repo:
        proc = subprocess.run([sys.executable, "-m", "ams_gate.cli", cmd], cwd=cwd, capture_output=True, text=True, check=False)
    return proc


def test_integration_module_contracts() -> None:
    for host in ("gepa", "harness2"):
        mod = importlib.import_module(f"ams_gate.integrations.{host}")
        assert isinstance(mod.UPSTREAM_MODULES, list) and len(mod.UPSTREAM_MODULES) >= 1
        assert all(isinstance(m, str) for m in mod.UPSTREAM_MODULES)
        assert isinstance(mod.ACCEPT_STEP, str) and "." in mod.ACCEPT_STEP
        assert callable(mod.patch) and callable(mod.unpatch)


def test_hillclimb_confirm_win_composes_with_gate() -> None:
    cases = [f"c{i:02d}" for i in range(40)]
    selection = [
        EvalRecord("parent", "c00", 0, "selection", 0.2),
        EvalRecord("child", "c00", 0, "selection", 0.9),
    ]

    def make_eval(delta: float):
        def _eval(cand: str, case: str, seed: int) -> float:
            idx = int(case[1:])
            noise = 0.05 if (idx + seed) % 2 == 0 else -0.05
            spread = 0.02 if idx % 2 == 0 else -0.02
            return 0.5 + noise + ((delta + spread) if cand == "child" else 0.0)
        return _eval

    v_win = hillclimb.confirm_win(make_eval(0.35), cases, selection, mode="fixed", max_pairs=40, min_pairs=20)
    v_gate = gate(evaluate=make_eval(0.35), cases=cases, selection=selection, mode="fixed", max_pairs=40, min_pairs=20)
    assert isinstance(v_win, Verdict)
    assert v_win.verdict == "ACCEPT" and v_win.verdict == v_gate.verdict
    assert v_win.paired_gain == pytest.approx(v_gate.paired_gain, abs=1e-9)
    assert v_win.se == pytest.approx(v_gate.se, abs=1e-9)
    assert v_win.selection_seeds == [0] and set(v_win.fresh_seeds).isdisjoint({0})
    assert v_win.selection_gain == pytest.approx(0.7, abs=1e-9)

    v_null = hillclimb.confirm_win(make_eval(0.0), cases, selection, mode="fixed", max_pairs=40, min_pairs=20)
    assert v_null.verdict != "ACCEPT"


def test_install_exports_and_selftest() -> None:
    for fn_name in ("cli_doctor", "cli_init", "cli_verify", "cli_selftest", "cli_uninstall"):
        assert callable(getattr(install, fn_name))
    assert install.cli_selftest([]) == 0
    proc = _run_kelley("selftest")
    assert proc.returncode == 0, proc.stderr


def test_install_lifecycle_and_byte_exact_uninstall(tmp_path: Path) -> None:
    repo = tmp_path / "claude_repo"
    (repo / ".claude").mkdir(parents=True)
    (repo / "src").mkdir(parents=True)
    (repo / "CLAUDE.md").write_text("# Project Claude Guide\nKeep tests green.\n", encoding="utf-8")
    (repo / ".claude" / "settings.json").write_text('{"existing": true}\n', encoding="utf-8")
    (repo / "AGENTS.md").write_text("# Agents\nOriginal content.\n", encoding="utf-8")
    (repo / "src" / "app.py").write_text("def run():\n    return 42\n", encoding="utf-8")

    before = _snapshot(repo)

    doc = _run_kelley("doctor", repo)
    assert doc.returncode == 0, doc.stderr
    assert doc.stdout.strip()

    init_proc = _run_kelley("init", repo)
    assert init_proc.returncode == 0, init_proc.stderr

    manifest_path = repo / ".ams-gate" / "manifest.json"
    assert manifest_path.is_file()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert {"ams_gate_version", "host", "root", "files"}.issubset(manifest.keys())
    assert manifest["host"] == "claude-code" and manifest["host"] in VALID_HOSTS
    assert isinstance(manifest["files"], list) and len(manifest["files"]) >= 1
    assert (repo / "src" / "app.py").read_bytes() == before["src/app.py"]

    for entry in manifest["files"]:
        assert entry["action"] in ("create", "modify")
        target = repo / entry["path"]
        assert target.is_file()
        assert _sha256(target) == entry["sha256_after"]
        if entry["action"] == "modify":
            assert entry["backup_path"] is not None
            backup_file = Path(entry["backup_path"])
            if not backup_file.is_absolute():
                backup_file = repo / backup_file
            assert backup_file.is_file()
            assert backup_file.read_bytes() == before[entry["path"]]

    ver_ok = _run_kelley("verify", repo)
    assert ver_ok.returncode == 0, ver_ok.stderr

    first_target = repo / manifest["files"][0]["path"]
    post_init_bytes = first_target.read_bytes()
    tampered_bytes = post_init_bytes + b"\n# external edit\n"
    first_target.write_bytes(tampered_bytes)

    ver_bad = _run_kelley("verify", repo)
    assert ver_bad.returncode != 0

    reinit = _run_kelley("init", repo)
    assert reinit.returncode != 0
    assert first_target.read_bytes() == tampered_bytes

    first_target.write_bytes(post_init_bytes)
    assert _run_kelley("verify", repo).returncode == 0

    uninst = _run_kelley("uninstall", repo)
    assert uninst.returncode == 0, uninst.stderr

    for entry in manifest["files"]:
        if entry["action"] == "create":
            assert not (repo / entry["path"]).exists()
    assert _snapshot(repo, ignore_kelley=True) == before


def test_install_lifecycle_generic_repo(tmp_path: Path) -> None:
    repo = tmp_path / "plain_repo"
    repo.mkdir()
    (repo / "README.md").write_text("# Plain Repo\n", encoding="utf-8")
    before = _snapshot(repo)

    assert _run_kelley("doctor", repo).returncode == 0
    assert _run_kelley("init", repo).returncode == 0
    manifest = json.loads((repo / ".ams-gate" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["host"] == "generic"
    assert _run_kelley("verify", repo).returncode == 0
    assert _run_kelley("uninstall", repo).returncode == 0
    assert _snapshot(repo, ignore_kelley=True) == before
