"""Stage 2 Wave 2 P6A regression tests: skill frontmatter and spec candidate kind."""

from __future__ import annotations

import re
import typing
from pathlib import Path

from ams_gate.gate import cli_run
from ams_gate.prescreen import PreScreenInput, lint
from ams_gate.prescreen.jev import asked_questions
from ams_gate.prescreen.lock import lock_document
from ams_gate.prescreen.types import PreScreenKind

ROOT = Path(__file__).resolve().parent.parent


def test_skill_frontmatter_description_is_one_quoted_yaml_line() -> None:
    text = (ROOT / "skills" / "ams_gate" / "SKILL.md").read_text(encoding="utf-8")
    parts = text.split("---\n", 2)
    assert len(parts) == 3 and parts[0] == ""
    frontmatter = parts[1]
    matches = re.findall(r"^description:\s*(.*)$", frontmatter, flags=re.MULTILINE)
    assert len(matches) == 1
    raw = matches[0]
    assert len(raw) >= 2 and raw[0] == raw[-1] == '"'
    assert "\n" not in raw
    assert "candidate:" in raw
    assert not re.search(r"^\s{2,}candidate:\s", frontmatter, flags=re.MULTILINE)


def test_cli_run_accepts_spec_kind(capsys) -> None:
    rc = cli_run([
        "--records",
        "definitely-missing-records.jsonl",
        "--mode",
        "sequential",
        "--kind",
        "spec",
    ])
    err = capsys.readouterr().err
    assert rc == 2
    assert "invalid choice" not in err
    assert "spec" not in err or "invalid choice" not in err


def test_spec_is_a_declared_prescreen_kind_with_text_semantics() -> None:
    assert "spec" in typing.get_args(PreScreenKind)
    inp = PreScreenInput(
        candidate_text="Accept  only calibrated spec edits.\n",
        parent_text="accept only calibrated spec edits.",
        kind="spec",
    )
    assert lint(inp).reason == "noop"
    changed = PreScreenInput(
        candidate_text="Accept only calibrated and replicated spec edits.",
        parent_text="accept only calibrated spec edits.",
        kind="spec",
    )
    assert lint(changed).action == "PASS"


def test_spec_jev_questions_cover_text_risks_without_code_check_question() -> None:
    lock = lock_document("jev", "enforce")
    asked = asked_questions(
        PreScreenInput(candidate_text="new spec", parent_text="old spec", kind="spec", task_brief="improve the spec"),
        lock,
    )
    assert set(asked) == {"degenerate", "answer_leak", "off_task"}
    assert "weakens_check" not in asked
