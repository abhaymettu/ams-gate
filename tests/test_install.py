"""S6 installer: fixture homes for Claude Code, Codex, OpenCode, Cursor and a generic repo, each through doctor, init,
verify, selftest and uninstall with a byte-identical restore. Claim IDs from .design-gate/CLAIMS.lock.md."""

from __future__ import annotations

import dataclasses
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from ams_gate import install
from ams_gate.cli import main

ROOT = Path(__file__).resolve().parent.parent

HOMES = {
    "claude-code": {".claude/settings.json": b'{"model": "x"}\n', "CLAUDE.md": b"# Guide\n", "src/app.py": b"x = 1\n"},
    "codex": {".codex/config.toml": b"model = 'x'\n", "AGENTS.md": b"# Agents\nKeep tests green.\n"},
    "opencode": {"opencode.json": b'{"$schema": "x"}\n', "main.py": b"print(1)\n"},
    "cursor": {".cursor/rules/style.mdc": b"---\n---\nBe brief.\n", "AGENTS.md": b"no trailing newline"},
    "generic": {"README.md": b"# Plain\n"},
}
EXPECT_FILES = {
    "claude-code": {install.SKILL_PATH: "create"},
    "codex": {"AGENTS.md": "modify"},
    "opencode": {"AGENTS.md": "create"},
    "cursor": {"AGENTS.md": "modify"},
    "generic": {"AGENTS.md": "create"},
}


def make_home(tmp_path: Path, host: str) -> Path:
    root = tmp_path / host
    for rel, data in HOMES[host].items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(data)
    return root


def snapshot(root: Path, *, skip_state: bool = False) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*"))
            if p.is_file() and not (skip_state and install.STATE_DIR in p.relative_to(root).parts)}


def dirs(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_dir()}


def ams(capsys, *argv: str) -> tuple[int, dict, str]:
    code = main(list(argv))
    out, err = capsys.readouterr()
    return code, json.loads(out), err


# Claims: C69, C70, C71, C72
@pytest.mark.parametrize("host", list(HOMES))
def test_fixture_home_lifecycle_c69_c70_c71_c72(tmp_path, capsys, host):
    root = make_home(tmp_path, host)
    before, before_dirs = snapshot(root), dirs(root)

    code, doc, err = ams(capsys, "doctor", str(root))  # C69: detects, plans, writes nothing
    assert code == 0 and doc["host"] == host and err.startswith("ams-gate doctor:")
    assert {p["path"]: p["action"] for p in doc["plan"]} == EXPECT_FILES[host]
    assert snapshot(root) == before

    code, doc, _ = ams(capsys, "init", str(root))  # C70: additive, backup, manifest
    assert code == 0
    manifest = json.loads((root / install.MANIFEST).read_text())
    assert manifest == doc["manifest"] and manifest["host"] == host
    assert {f["path"]: f["action"] for f in manifest["files"]} == EXPECT_FILES[host]
    for f in manifest["files"]:
        data = (root / f["path"]).read_bytes()
        assert install._sha256(data) == f["sha256_after"]
        if f["action"] == "modify":
            assert re.fullmatch(r"\.ams-gate/backup/\d{8}T\d{12}Z/" + re.escape(f["path"]), f["backup_path"])
            assert (root / f["backup_path"]).read_bytes() == before[f["path"]]
            assert data.startswith(before[f["path"]]) and install.AGENTS_BLOCK.encode() in data
        else:
            assert f["backup_path"] is None and f["path"] not in before
    for rel in before:
        if rel not in EXPECT_FILES[host]:
            assert (root / rel).read_bytes() == before[rel]

    assert ams(capsys, "init", str(root))[0] == 0  # idempotent: nothing changed, nothing written
    assert ams(capsys, "verify", str(root))[0] == 0
    code, doc, _ = ams(capsys, "selftest")  # C72
    assert code == 0 and doc["ok"] and len(doc["vectors"]) == 8  # five gate vectors plus three lint vectors

    target = root / manifest["files"][0]["path"]
    installed = target.read_bytes()
    target.write_bytes(installed + b"user edit\n")
    code, doc, err = ams(capsys, "init", str(root))  # C70: refuses a file whose hash it did not write
    assert code == 1 and "will not overwrite" in err and target.read_bytes() == installed + b"user edit\n"
    code, doc, _ = ams(capsys, "verify", str(root))
    assert code == 1 and doc["changed"] == [manifest["files"][0]["path"]]
    assert ams(capsys, "uninstall", str(root))[0] == 1  # refuses to discard the user's edit
    target.write_bytes(installed)

    code, doc, _ = ams(capsys, "uninstall", str(root))  # C71: byte-for-byte restore
    assert code == 0
    assert snapshot(root) == before and dirs(root) == before_dirs


# Claims: C71
def test_uninstall_force_discards_edit_and_restores_original_c71(tmp_path, capsys):
    root = make_home(tmp_path, "codex")
    before = snapshot(root)
    assert ams(capsys, "init", str(root))[0] == 0
    (root / "AGENTS.md").write_bytes(b"rewritten by someone\n")
    assert ams(capsys, "uninstall", "--force", str(root))[0] == 0
    assert snapshot(root) == before


# Claims: C70
def test_init_refuses_foreign_entry_file_c70(tmp_path, capsys):
    root = make_home(tmp_path, "claude-code")
    foreign = root / install.SKILL_PATH
    foreign.parent.mkdir(parents=True)
    foreign.write_bytes(b"someone else's skill\n")
    before = snapshot(root)
    code, doc, _ = ams(capsys, "doctor", str(root))
    assert code == 0 and {p["path"]: p["action"] for p in doc["plan"]} == {install.SKILL_PATH: "conflict"}
    code, doc, err = ams(capsys, "init", str(root))
    assert code == 1 and "will not overwrite" in err
    assert snapshot(root) == before


def test_init_refuses_symlinked_entry_file(tmp_path, capsys):
    outside = tmp_path / "outside.md"
    outside.write_bytes(b"outside\n")
    root = make_home(tmp_path, "generic")
    (root / "AGENTS.md").symlink_to(outside)
    assert ams(capsys, "init", str(root))[0] == 1
    assert outside.read_bytes() == b"outside\n" and not (root / install.STATE_DIR).exists()


def test_uninstall_refuses_manifest_paths_outside_root(tmp_path, capsys):
    root = make_home(tmp_path, "generic")
    victim = tmp_path / "victim.txt"
    victim.write_bytes(b"keep\n")
    manifest = {"ams_gate_version": "0", "host": "generic", "root": str(root), "files": [
        {"path": "../victim.txt", "action": "create", "sha256_after": install._sha256(b"keep\n"), "backup_path": None}]}
    (root / install.STATE_DIR).mkdir()
    (root / install.MANIFEST).write_text(json.dumps(manifest))
    assert ams(capsys, "uninstall", str(root))[0] == 1
    assert victim.read_bytes() == b"keep\n"


def test_verify_without_manifest_fails(tmp_path, capsys):
    root = make_home(tmp_path, "generic")
    code, doc, _ = ams(capsys, "verify", str(root))
    assert code == 1 and not doc["ok"]


# Claims: C72
def test_selftest_fails_when_a_vector_misses_its_expect_c72(monkeypatch, capsys):
    import ams_gate

    real = ams_gate.gate

    def accept_everything(**kw):
        return dataclasses.replace(real(**kw), verdict="ACCEPT")

    monkeypatch.setattr(ams_gate, "gate", accept_everything)
    code, doc, err = ams(capsys, "selftest")
    assert code == 1 and not doc["ok"]
    assert {r["name"] for r in doc["vectors"] if not r["ok"]} == {"null_edit", "selection_only"}
    assert "FAIL null_edit" in err


# Claims: C69
def test_doctor_finds_accept_steps_outside_tests_c69(tmp_path, capsys):
    root = tmp_path / "loops"
    (root / "tests").mkdir(parents=True)
    (root / "gepa_run.py").write_text('import gepa\n"""optimize(x) in a docstring"""\nr = gepa.optimize(seed)\n')
    (root / "h2.py").write_text("from harness2.core import schedule\nschedule.run_domain('d', [], 1)\n")
    (root / "climb.py").write_text("best_score = 0\nfor s in xs:\n    if s.score >= best_score:\n        pass\n")
    (root / "plain.py").write_text("def optimize(x):\n    return x\noptimize(1)\n")  # no gepa import
    (root / "tests" / "test_loop.py").write_text("import gepa\ngepa.optimize(1)\n")
    before = snapshot(root)
    code, doc, err = ams(capsys, "doctor", str(root))
    assert code == 0 and snapshot(root) == before
    assert [(s["kind"], s["file"], s["line"]) for s in doc["accept_steps"]] == [
        ("hill-climb", "climb.py", 3), ("gepa", "gepa_run.py", 3), ("harness2", "h2.py", 2)]
    assert "patch: acceptance_criterion=AmsGateAcceptance(evaluate, confirm, seed=<this call's seed>, family=family" in err


def test_cli_entry_point_subprocess_lifecycle(tmp_path):
    """The installed `python -m ams_gate.cli` path: JSON on stdout, human line on stderr."""
    root = make_home(tmp_path, "opencode")
    before = snapshot(root)
    for cmd in ("doctor", "init", "verify", "uninstall"):
        r = subprocess.run([sys.executable, "-m", "ams_gate.cli", cmd, str(root)], capture_output=True, text=True,
                           check=False)
        assert r.returncode == 0, (cmd, r.stderr)
        assert json.loads(r.stdout)["ok"] and r.stderr.startswith(f"ams-gate {cmd}")
    assert snapshot(root) == before


def test_entry_files_are_the_installer_text():
    agents = (ROOT / "AGENTS.md").read_text()
    assert agents.endswith("\n\n" + install.AGENTS_BLOCK) and agents.count(install.BEGIN) == 1
    assert (ROOT / "skills" / "ams_gate" / "SKILL.md").read_text() == install.SKILL_TEXT
    steps = [line for line in install.INSTRUCTIONS.splitlines() if line.strip()]
    assert len(steps) == 5
    for needle in ("ams-gate doctor .", "patch", "ams-gate selftest", "own tests", "revert"):
        assert needle in install.INSTRUCTIONS
    assert "\u2014" not in install.INSTRUCTIONS + install.SKILL_TEXT


def test_install_md_prompt_block():
    text = (ROOT / "INSTALL.md").read_text()
    prompt = text.split("## Hand this repo to your agent", 1)[1].split("```text\n", 1)[1].split("```", 1)[0]
    for needle in ("uv tool install git+https://github.com/abhaymettu/ams-gate", "ams-gate doctor .",
                   "ams-gate init .", "ams-gate selftest", "ams-gate uninstall ."):
        assert needle in prompt
    assert len(prompt.strip().splitlines()) <= 6
    assert "\u2014" not in text


# Open R3, plain #1: the printed hill-climb patch hands the loop's selection to the gate, in one line.
def test_hillclimb_patch_carries_the_selection_in_one_line():
    patch = install.PATCHES["hill-climb"]
    assert "\n" not in patch
    for needle in ("confirmed_score(", "selected_on=", "is not None", "parent=", "child="):
        assert needle in patch
    assert "selected_on=" in (ROOT / "INSTALL.md").read_text()


# Plain #8: argparse exits become exit codes, like cli_run and cli_plan.
@pytest.mark.parametrize("cmd", ["doctor", "init", "verify", "selftest", "uninstall"])
def test_cli_commands_return_codes_instead_of_exiting(cmd, capsys):
    fn = getattr(install, f"cli_{cmd}")
    assert fn(["--help"]) == 0
    assert fn(["--no-such-flag"]) == 2
    capsys.readouterr()


# Plain #9: containment and symlinks are checked before any read or write.
def test_symlinked_agents_md_is_never_read(tmp_path):
    secret = tmp_path / "secret.md"
    secret.write_bytes(b"secret\n")
    root = make_home(tmp_path, "generic")
    (root / "AGENTS.md").symlink_to(secret)
    with pytest.raises(install.Refused):
        install.entry_files(root, ["generic"])


def test_symlinked_backup_dir_refused_before_any_write(tmp_path, capsys):
    outside = tmp_path / "outside"
    outside.mkdir()
    root = make_home(tmp_path, "codex")
    before = snapshot(root)
    (root / install.STATE_DIR).mkdir()
    (root / install.STATE_DIR / "backup").symlink_to(outside, target_is_directory=True)
    assert ams(capsys, "init", str(root))[0] == 1
    assert not list(outside.rglob("*"))
    assert snapshot(root, skip_state=True) == before
