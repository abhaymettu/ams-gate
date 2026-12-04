"""Replay parity, invariant I8 (DESIGN-V02 13). Claims C141 (results carry code_tree, statement hash, dirty false; a
dirty tree is refused) and C142 (J1: a code_tree mismatch fails verify; J2: a live arm needs a replay with 0 changed
and 0 undetermined; doc-only commits change nothing)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from ams_gate import parity
from bench import common
from bench import parity as bench_parity


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    for d in ("ams_gate", "bench", "results"):
        (r / d).mkdir(parents=True)
    (r / "ams_gate" / "core.py").write_text("x = 1\n", encoding="utf-8")
    (r / "bench" / "arm.py").write_text("y = 1\n", encoding="utf-8")
    (r / "bench" / "STATEMENT.md").write_text("v0.2 statement\n", encoding="utf-8")
    (r / "bench" / "STATEMENT-v0.1.md").write_text("v0.1 statement\n", encoding="utf-8")
    (r / "README.md").write_text("doc\n", encoding="utf-8")
    git(r, "init", "-q")
    git(r, "add", ".")
    git(r, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init")
    return r


def commit(repo: Path, msg: str) -> None:
    git(repo, "add", ".")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", msg)


# Claims: C141
def test_c141_code_tree_is_git_tree_hashes(repo: Path) -> None:
    assert parity.code_tree(repo) == {"ams_gate": git(repo, "rev-parse", "HEAD:ams_gate"),
                                      "bench": git(repo, "rev-parse", "HEAD:bench")}


# Claims: C141
def test_c141_dirty_tree_refused_modified_or_untracked(repo: Path) -> None:
    parity.require_clean(repo)
    (repo / "ams_gate" / "core.py").write_text("x = 2\n", encoding="utf-8")
    with pytest.raises(parity.DirtyTree, match="ams_gate/core.py"):
        parity.require_clean(repo)
    git(repo, "checkout", "-q", "--", "ams_gate/core.py")
    (repo / "bench" / "new.py").write_text("z = 1\n", encoding="utf-8")
    with pytest.raises(parity.DirtyTree, match="bench/new.py"):
        parity.stamp(repo, repo / "bench" / "STATEMENT.md")
    st = parity.stamp(repo, repo / "bench" / "STATEMENT.md", allow_dirty=True)
    assert st["dirty"] is True
    (repo / "bench" / "new.py").unlink()
    (repo / "README.md").write_text("doc edit\n", encoding="utf-8")  # outside the code paths
    assert parity.stamp(repo, repo / "bench" / "STATEMENT.md")["dirty"] is False


# Claims: C142
def test_c142_doc_only_commit_keeps_code_tree(repo: Path) -> None:
    before = parity.code_tree(repo)
    (repo / "README.md").write_text("doc edit\n", encoding="utf-8")
    commit(repo, "docs")
    assert parity.code_tree(repo) == before
    (repo / "bench" / "arm.py").write_text("y = 2\n", encoding="utf-8")
    commit(repo, "code")
    assert parity.code_tree(repo)["bench"] != before["bench"]


@pytest.fixture
def bench_repo(repo: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(common, "ROOT", repo)
    monkeypatch.setattr(common, "STATEMENT", repo / "bench" / "STATEMENT.md")
    monkeypatch.setattr(common, "STATEMENT_V01", repo / "bench" / "STATEMENT-v0.1.md")
    monkeypatch.setattr(common, "RESULTS", repo / "results")
    return repo


def write(arm: str, **kw) -> dict:
    path = common.write_result(arm, config=kw.pop("config", {}), seeds=[1], n=1,
                               metrics={"m": common.metric(0.5, n=1)}, pass_bar="bar", passed=True, **kw)
    return json.loads(path.read_text(encoding="utf-8"))


# Claims: C141
def test_c141_v02_results_carry_parity_fields_v01_do_not(bench_repo: Path) -> None:
    doc = write("G2")
    assert doc["code_tree"] == parity.code_tree(bench_repo) and doc["dirty"] is False
    assert doc["statement_sha256"] == parity.statement_sha256(bench_repo / "bench" / "STATEMENT.md")
    assert common.expected_statement_sha(doc) == doc["statement_sha256"]
    old = write("CF1")
    assert "code_tree" not in old and "dirty" not in old
    assert old["statement_sha256"] == parity.statement_sha256(bench_repo / "bench" / "STATEMENT-v0.1.md")
    assert common.expected_statement_sha(old) == old["statement_sha256"]


# Claims: C141
def test_c141_v02_write_refuses_dirty_tree(bench_repo: Path) -> None:
    (bench_repo / "bench" / "arm.py").write_text("y = 3\n", encoding="utf-8")
    with pytest.raises(parity.DirtyTree):
        write("CF2")
    with pytest.raises(parity.DirtyTree):
        common.require_clean()
    assert write("CF2", allow_dirty=True)["dirty"] is True


def run_check(bench_repo: Path, *args: str, replays=None, monkeypatch=None) -> tuple[int, dict]:
    if monkeypatch is not None:
        monkeypatch.setattr(bench_parity, "live_replays", lambda: replays or {})
    import contextlib
    import io

    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        code = bench_parity.main(list(args))
    return code, json.loads(out.getvalue())


# Claims: C142
def test_c142_absent_v02_arms_pass_unless_require_all(bench_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    code, doc = run_check(bench_repo, monkeypatch=monkeypatch)
    assert code == 0 and doc["present"] == []
    code, doc = run_check(bench_repo, "--require-all", monkeypatch=monkeypatch)
    assert code == 1 and doc["missing"] == [*common.ARMS_V02, *common.ARMS_V03]


# Claims: C142
def test_c142_j1_sim_arm_code_tree_mismatch_fails(bench_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write("G2")
    commit(bench_repo, "results")
    assert run_check(bench_repo, monkeypatch=monkeypatch)[0] == 0
    (bench_repo / "README.md").write_text("doc only\n", encoding="utf-8")
    commit(bench_repo, "docs")
    assert run_check(bench_repo, monkeypatch=monkeypatch)[0] == 0  # doc-only commit: no rerun needed
    (bench_repo / "ams_gate" / "core.py").write_text("x = 9\n", encoding="utf-8")
    commit(bench_repo, "code change")
    code, doc = run_check(bench_repo, monkeypatch=monkeypatch)
    assert code == 1 and "differs from the current tree" in doc["problems"]["G2"][0]


# Claims: C142
def test_c142_j2_live_arm_needs_clean_replay(bench_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clean = {"changed": 0, "undetermined": 0, "n": 120}
    write("CF2", config={"replay": clean})
    commit(bench_repo, "cf2")
    assert run_check(bench_repo, replays={"CF2": lambda d: clean}, monkeypatch=monkeypatch)[0] == 0
    # a code change does not fail a live arm by itself: its replay on the new code decides
    (bench_repo / "ams_gate" / "core.py").write_text("x = 5\n", encoding="utf-8")
    commit(bench_repo, "code")
    assert run_check(bench_repo, replays={"CF2": lambda d: clean}, monkeypatch=monkeypatch)[0] == 0
    code, doc = run_check(bench_repo, replays={"CF2": lambda d: {"changed": 1, "undetermined": 0}},
                          monkeypatch=monkeypatch)
    assert code == 1 and "1 changed" in doc["problems"]["CF2"][0]
    code, _ = run_check(bench_repo, replays={"CF2": lambda d: {"changed": 0, "undetermined": 2}},
                        monkeypatch=monkeypatch)
    assert code == 1
    code, doc = run_check(bench_repo, replays={}, monkeypatch=monkeypatch)
    assert code == 1 and "no replay registered" in doc["problems"]["CF2"][0]


# Claims: C142
@pytest.mark.parametrize("rec", [None, {"changed": 1, "undetermined": 0}, {"changed": 0, "undetermined": 3}])
def test_c142_j2_replay_record_required(rec, bench_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write("CF2", config={} if rec is None else {"replay": rec})
    commit(bench_repo, "cf2")
    code, doc = run_check(bench_repo, "--no-replay", monkeypatch=monkeypatch)
    assert code == 1 and "replay record" in doc["problems"]["CF2"][0]


# Claims: C142
def test_c142_dirty_or_stale_v02_file_fails(bench_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write("N0v2")
    commit(bench_repo, "n0")
    doc = json.loads((bench_repo / "results" / "N0v2.json").read_text(encoding="utf-8"))
    (bench_repo / "results" / "N0v2.json").write_text(json.dumps({**doc, "dirty": True}), encoding="utf-8")
    code, out = run_check(bench_repo, monkeypatch=monkeypatch)
    assert code == 1 and any("dirty" in p for p in out["problems"]["N0v2"])
    (bench_repo / "results" / "N0v2.json").write_text(json.dumps({**doc, "statement_sha256": "0" * 64}),
                                                      encoding="utf-8")
    code, out = run_check(bench_repo, monkeypatch=monkeypatch)
    assert code == 1 and any("statement" in p for p in out["problems"]["N0v2"])
