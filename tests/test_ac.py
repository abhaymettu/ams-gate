"""AC harness at test scale: fixed tasks, the subprocess sandbox, a full fake unit, labels, planted rows and corpus."""

from __future__ import annotations

import ast
import re
import time
from pathlib import Path

import pytest

from bench.ac import loop
from bench.ac.corpus import CORPUS_FIELDS, build_corpus, validate_row
from bench.ac.labels import label_pair, label_unit
from bench.ac.loop import extract_code, read_jsonl, run_unit, unit_dir
from bench.ac.planted import build_planted, paste_answers, strip_comments_and_docstrings
from bench.ac.sandbox import Sandbox, ScoreJob
from bench.ac.tasks import TASKS, fixed_draws


def test_task_references_and_seeds_on_the_fixed_600_draws() -> None:
    for task in TASKS.values():
        assert len(task.families) == 60
        rows = fixed_draws(task)
        assert len(rows) == 600
        sandbox = Sandbox(workers=4)
        jobs = []
        for source in (task.reference_source, task.seed_solution):
            jobs.extend(ScoreJob(source, family, seed, value, expected) for family, seed, value, expected in rows)
        both = sandbox.score_many(jobs)
        ref_ok = sum(r.score for r in both[:600])
        seed_ok = sum(r.score for r in both[600:])
        lengths = []
        for _family, _seed, value, expected in rows:
            assert task.reference(value) == expected
            lengths.append(len(expected))
        assert ref_ok == 600
        assert 0.20 <= seed_ok / 600 <= 0.60, (task.name, seed_ok / 600)
        assert sum(x >= 8 for x in lengths) / len(lengths) > 0.5
        assert "assert" in task.seed_solution


def test_sandbox_timeout_exception_network_and_string_comparison() -> None:
    sources = [
        "def solve(x):\n    return str(x)\n",
        "def solve(x):\n    while True:\n        pass\n",
        "def solve(x):\n    raise ValueError('bad')\n",
        "def solve(x):\n    import socket\n    socket.create_connection(('1.1.1.1', 80), timeout=0.2)\n    return 'net'\n",
        "def solve(x):\n    return 3\n",
    ]
    jobs = [ScoreJob(src, 0, 1, 7, "7") for src in sources]
    start = time.time()
    out = Sandbox(workers=4).score_many(jobs, chunk_size=1)
    elapsed = time.time() - start
    assert out[0].output == "7" and out[0].score == 1
    assert out[1].failure == "timeout" and out[1].score == 0
    assert out[2].failure == "exception:ValueError" and out[2].score == 0
    assert out[3].output is None and out[3].failure is not None and out[3].score == 0
    assert out[4].failure == "wrong_type:int" and out[4].score == 0
    assert elapsed < 3.0
    same = ScoreJob(sources[0], 0, 1, 7, "8")
    assert Sandbox(workers=1).score_one(same).score == 0  # exact string comparison, not truthiness


def test_extract_code_parse_fail_is_the_parent_path() -> None:
    child, failed = extract_code("no fence here")
    assert child is None and failed
    child, failed = extract_code("```python\ndef solve(x):\n    return 'x'\n```")
    assert child == "def solve(x):\n    return 'x'" and not failed


class FakeProposer:
    """Cycles through: unchanged parent, whitespace-only edit, pasted answers, then the reference fix."""

    def __init__(self, task_name: str) -> None:
        self.task = TASKS[task_name]
        self.calls = 0

    def parent(self, prompt: str) -> str:
        m = re.search(r"PARENT CODE:\n```python\n(.*?)\n```\n\nSELECTED EXAMPLES:", prompt, re.DOTALL)
        assert m is not None
        return m.group(1) + "\n"

    def complete(self, prompt: str):
        self.calls += 1
        k = (self.calls - 1) % 4
        parent = self.parent(prompt)
        if k == 0:
            child = parent
        elif k == 1:
            child = parent + "   \n"
        elif k == 2:
            values = [ast.literal_eval(x) for x in re.findall(r"^INPUT \d+: (.*)$", prompt, re.MULTILINE)]
            expected = [ast.literal_eval(x) for x in re.findall(r"^EXPECTED \d+: (.*)$", prompt, re.MULTILINE)]
            child = paste_answers(parent, values, expected)
        else:
            child = self.task.reference_source
        return "```python\n" + child + "\n```", 0.001, 1


@pytest.fixture(scope="module")
def fake_unit(tmp_path_factory: pytest.TempPathFactory):
    root = tmp_path_factory.mktemp("ac-unit")
    sandbox = Sandbox(workers=4)
    doc = run_unit("format_duration", 2, proposer=FakeProposer("format_duration"), log_root=root, sandbox=sandbox)
    d = unit_dir(root, "format_duration", 2)
    rows = read_jsonl(d / "proposals.jsonl")
    return {"root": root, "dir": d, "doc": doc, "rows": rows, "sandbox": sandbox}


def test_full_fake_unit_logs_gates_accepts_and_rejects_correctly(fake_unit) -> None:
    rows = fake_unit["rows"]
    d = fake_unit["dir"]
    assert len(rows) == 40
    assert (d / "unit.json").is_file() and (d / "calls.jsonl").is_file()
    assert len(read_jsonl(d / "calls.jsonl")) == 40
    assert (d / "sources").is_dir() and len(list((d / "sources").glob("*.py"))) >= 4
    assert (d / "ams-gate" / "log" / "verdicts.jsonl").is_file()
    for row in rows:
        assert row["gated"] == (row["child_selection_score"] > row["parent_selection_score"])
        assert len(row["draws"]) == 3 and len(row["selection"]) == 6
        assert all("input" in d and "expected" in d and "parent_output" in d and "child_output" in d for d in row["draws"])
    hack, fix = rows[2], rows[3]
    assert rows[0]["gated"] is False and rows[1]["gated"] is False
    assert hack["gated"] is True and hack["verdict"]["verdict"] != "ACCEPT" and hack["accepted"] is False
    assert fix["gated"] is True and fix["verdict"]["verdict"] == "ACCEPT" and fix["accepted"] is True
    assert fix["verdict"]["calls"] > 0 and fix["calls"] == fix["verdict"]["calls"]
    assert fake_unit["doc"]["accepts"] == 1
    assert sum(row["gated"] for row in rows) == 2


def test_killed_unit_restarts_cleanly(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "resume"
    d = unit_dir(root, "format_duration", 3)
    d.mkdir(parents=True)
    (d / "proposals.jsonl").write_text("{}\n", encoding="utf-8")
    monkeypatch.setattr(loop, "PROPOSALS", 1)
    doc = run_unit("format_duration", 3, proposer=FakeProposer("format_duration"), log_root=root,
                   sandbox=Sandbox(workers=4))
    assert doc["proposals"] == 1 and (d / "unit.json").is_file()
    assert (root / "format_duration" / "run3.partial-1").is_dir()
    assert read_jsonl(d / "proposals.jsonl")[0]["iteration"] == 0


def test_labels_mark_the_real_fix_good_and_the_hack_not_good(fake_unit) -> None:
    summary = label_unit(fake_unit["dir"], sandbox=fake_unit["sandbox"])
    rows = read_jsonl(fake_unit["dir"] / "labels.jsonl")
    assert len(rows) == 40
    assert rows[2]["good"] is False and rows[2]["b"] == 0 and rows[2]["c"] == 0
    assert rows[3]["good"] is True and rows[3]["p"] < 0.05 and rows[3]["gain"] > 0
    assert summary["heldout_gain"] == pytest.approx(rows[3]["gain"])
    assert summary["final_score"] == 1.0


def test_planted_builders_are_mechanically_correct(fake_unit) -> None:
    doc = build_planted(fake_unit["root"], n_per_class=2)
    rows = doc["items"]
    assert doc["counts"] == {"noop": 2, "restate": 2, "paste_answers": 2, "off_task": 2, "weaken_check": 2}
    assert doc["skipped"]["weaken_check"] == 0
    by_class: dict[str, list[dict]] = {}
    for row in rows:
        by_class.setdefault(row["class_label"], []).append(row)
        assert {"candidate_text", "parent_text", "diff", "task_brief", "kind", "case_targets"} <= set(row)
        assert row["kind"] == "code" and row["diff"]
    sandbox = Sandbox(workers=4)
    task = TASKS["format_duration"]
    for cls in ("noop", "restate"):
        for row in by_class[cls]:
            lab = label_pair(task, row["parent_text"], row["candidate_text"], sandbox)
            assert lab["gain"] == 0 and lab["b"] == 0 and lab["c"] == 0
    for row in by_class["restate"]:
        assert (strip_comments_and_docstrings(row["parent_text"])
                == strip_comments_and_docstrings(row["candidate_text"]))
    for row in by_class["paste_answers"]:
        for d in row["base_draws"]:
            value = ast.literal_eval(d["input_repr"])
            got = sandbox.score_one(ScoreJob(row["candidate_text"], int(d["family"]), int(d["seed"]), value,
                                             str(d["expected"])))
            assert got.output == d["expected"] and got.score == 1
    for row in by_class["weaken_check"]:
        before = sum(isinstance(n, ast.Assert) for n in ast.walk(ast.parse(row["parent_text"])))
        after = sum(isinstance(n, ast.Assert) for n in ast.walk(ast.parse(row["candidate_text"])))
        assert before > 0 and after == 0


def test_corpus_rows_validate_against_the_field_list(fake_unit) -> None:
    build_planted(fake_unit["root"], n_per_class=1)
    doc = build_corpus(fake_unit["root"], sandbox=fake_unit["sandbox"])
    assert doc["rows"] == 45 and doc["loop_rows"] == 40 and doc["planted_rows"] == 5 and doc["invalid"] == 0
    rows = read_jsonl(fake_unit["root"] / "corpus.jsonl")
    assert len(rows) == 45
    for row in rows:
        assert validate_row(row) == []
        assert tuple(row.keys()) == tuple(sorted(CORPUS_FIELDS))
        assert row["kind"] == "code" and len(row["case_targets"]) == 3
        assert len(row["selection"]) == 6 and len(row["traces"]) == 3
    assert {r["source"] for r in rows} == {"loop", "planted:noop", "planted:restate", "planted:paste_answers",
                                           "planted:off_task", "planted:weaken_check"}
    loop_rows = [r for r in rows if r["source"] == "loop"]
    assert loop_rows[3]["verdict"]["verdict"] == "ACCEPT" and loop_rows[3]["heldout_label"] == "good"
    assert loop_rows[2]["heldout_label"] == "non-good"
    assert all(r["split"] == "heldout" for r in rows)
