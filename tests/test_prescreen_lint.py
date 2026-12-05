"""Stage-0a lint vectors: local, deterministic, boundary-correct and network-free."""

from __future__ import annotations

import socket

import pytest

from ams_gate.contracts import EvalRecord
from ams_gate.prescreen import LINT_VERSION, PreScreenInput, lint, make_screen

TARGET = "alpha42beta"


def run(**kw):
    return lint(PreScreenInput(candidate_text=kw.pop("child"), parent_text=kw.pop("parent"), **kw))


def test_noop_whitespace_case_and_unicode_nfkc_drop() -> None:
    """C169, C171: noop drops on whitespace and case differences with the named reason noop."""
    r = run(child="Follow the  instructions carefully.\n", parent="follow the instructions carefully.")
    assert (r.action, r.stage, r.reason, r.status) == ("DROP", "lint", "noop", "ok")


def test_empty_diff_is_noop_drop() -> None:
    """C169: an empty diff is a noop."""
    r = run(child="child", parent="parent", diff=" \n\t")
    assert (r.action, r.reason) == ("DROP", "noop")


def test_answer_leak_drop() -> None:
    """C170, C171: a pasted case target absent from the parent drops with reason answer_leak."""
    r = run(child=f"Solve it. The answer is {TARGET}.", parent="Solve it.", case_targets=(TARGET,))
    assert (r.action, r.reason) == ("DROP", "answer_leak")


def test_case_id_and_numbered_list_collision_pass() -> None:
    sel = tuple(EvalRecord("parent", str(i), 7, "selection", 1.0) for i in (1, 2, 3))
    r = run(child="1. first\n2. second\n3. third\n", parent="Plan.", case_targets=("1", "2", "3"), selection=sel)
    assert r.action == "PASS"


@pytest.mark.parametrize("target", ["1234567", "12345678", "abcdefg"])
def test_short_or_all_digit_target_not_matched(target: str) -> None:
    """C170: targets under 8 characters or all digits never match."""
    r = run(child=f"new {target} text", parent="old text", case_targets=(target,))
    assert r.action == "PASS"


def test_target_inside_longer_word_not_matched() -> None:
    """C170: a target inside a longer word never matches."""
    r = run(child=f"xx{TARGET}yy", parent="clean", case_targets=(TARGET,))
    assert r.action == "PASS"


def test_target_already_in_parent_not_matched() -> None:
    """C170: a target already in the parent never matches."""
    r = run(child=f"new {TARGET}", parent=f"old {TARGET}", case_targets=(TARGET,))
    assert r.action == "PASS"


def test_case_targets_none_reports_rule_off() -> None:
    """C170: with no case_targets the rule is off and says so."""
    r = run(child="child text", parent="parent text", case_targets=None)
    assert (r.action, r.reason) == ("PASS", "answer_leak_off:no_case_targets")


def test_lint_and_none_make_zero_network_calls(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    """C168, C209: Stage-0a is local and prescreen none and lint send zero network bytes."""
    calls = []

    def connect(self, address):
        calls.append(address)
        raise OSError("network forbidden")

    monkeypatch.setattr(socket.socket, "connect", connect)
    assert make_screen("none", state_dir=tmp_path) is None
    screen = make_screen("lint", mode="enforce", state_dir=tmp_path)
    assert screen is not None
    assert LINT_VERSION == "lint-5"
    screen(PreScreenInput(candidate_text="child", parent_text="parent"))
    assert calls == []


def test_noop_applies_nfkc_before_comparing() -> None:
    """C169: full-width letters equal their ASCII forms after NFKC, so the edit is a noop; a real edit still passes."""
    r = run(child="\uff26ollow  the\u3000Instructions", parent="follow the instructions")
    assert (r.action, r.reason) == ("DROP", "noop")
    assert run(child="follow the instructions twice", parent="follow the instructions").action == "PASS"


def test_case_id_target_is_never_matched() -> None:
    """C170: a selection case id is not a pasted answer even when it is long, non-numeric and new to the child."""
    case_id = "case-abc1234"
    sel = (EvalRecord("parent", case_id, 7, "selection", 1.0),)
    leak = run(child=f"see {case_id}", parent="Plan.", case_targets=(case_id,))
    assert (leak.action, leak.reason) == ("DROP", "answer_leak")
    assert run(child=f"see {case_id}", parent="Plan.", case_targets=(case_id,), selection=sel).action == "PASS"


def test_lint_exception_passes_with_error_lint(monkeypatch: pytest.MonkeyPatch) -> None:
    """C171: anything raising inside the rules is PASS with status error:lint, never a DROP or a crash."""
    import importlib

    lint_module = importlib.import_module("ams_gate.prescreen.lint")

    def boom(text):
        raise RuntimeError("rule failure")

    monkeypatch.setattr(lint_module, "_normal", boom)
    r = run(child="same", parent="same")
    assert (r.action, r.stage, r.status) == ("PASS", "lint", "error:lint")


def test_code_noop_keeps_case_and_indentation_and_ignores_comments() -> None:
    """C169: for kind="code" the noop rule compares the token stream: a case change or a re-indented statement is a
    real edit and PASSes; whitespace inside a line and comment-only rewrites are noops."""
    from ams_gate.prescreen.lint import lint
    from ams_gate.prescreen.types import PreScreenInput

    parent = "def f(xs):\n    total = 0\n    for x in xs:\n        total += x\n    return total\n"
    moved = "def f(xs):\n    total = 0\n    for x in xs:\n        total += x\n        return total\n"
    small = "SMALL = {'A', 'An', 'The'}\n"
    spaced = "def f(xs):\n    total=0  # running sum\n    for x in xs:\n        total  +=  x\n    return total\n"

    def act(c, p):
        return lint(PreScreenInput(candidate_text=c, parent_text=p, kind="code")).action

    assert act(moved, parent) == "PASS"
    assert act("SMALL = {'a', 'an', 'the'}\n", small) == "PASS"
    assert act(spaced, parent) == "DROP"
    assert act("def f(:\n  x\n", "def f(:\n  x   \n\n") == "DROP"  # untokenizable: line compare
    assert lint(PreScreenInput(candidate_text="Be Brief.", parent_text="be   brief.", kind="prompt")).action == "DROP"


def test_code_noop_is_ast_equality_up_to_a_consistent_rename_of_locals() -> None:
    """C169: a whitespace change plus a consistent rename of a function's locals (the planted noop class) is a noop;
    a string literal's exact text, a changed global name, a rename that captures another name, and a changed
    comment-like line in text that is not Python are real edits."""
    from ams_gate.prescreen.lint import lint
    from ams_gate.prescreen.types import PreScreenInput

    def act(c, p):
        return lint(PreScreenInput(candidate_text=c, parent_text=p, kind="code")).action

    parent = "def f(xs):\n    total = 0\n    for x in xs:\n        total += x\n    return total\n"
    renamed = "def f(xs):\n    Total = 0\n    for x in xs:\n        Total  +=  x\n    return Total\n"
    assert act(renamed, parent) == "DROP"
    assert act('def f():\n    return "..."\n', 'def f():\n    return "…"\n') == "PASS"
    assert act('S = "m2"\n', 'S = "m²"\n') == "PASS"
    assert act("def f(x):\n    return y\n", "def f(x):\n    return Y\n") == "PASS"  # free name, not a local
    capture = "def f(x):\n    n = x\n    return n + y\n"
    assert act("def f(x):\n    y = x\n    return y + y\n", capture) == "PASS"
    assert act("#define LIMIT 20\n", "#define LIMIT 10\n") == "PASS"


def test_code_parameter_rename_is_not_a_noop() -> None:
    """C169: a parameter's name is part of the call contract (keyword calls), so renaming one, even consistently and
    even when the body rebinds it, is a real edit; a consistent rename of a body local stays a noop."""

    def act(c, p):
        return lint(PreScreenInput(candidate_text=c, parent_text=p, kind="code")).action

    assert act("def score(text):\n    return len(text)\n", "def score(answer):\n    return len(answer)\n") == "PASS"
    assert act("def f(*, b=1):\n    b = b + 1\n    return b\n", "def f(*, a=1):\n    a = a + 1\n    return a\n") == "PASS"
    assert act("g = lambda t: t\n", "g = lambda s: s\n") == "PASS"
    assert act("def f(x):\n    m = x\n    return m\n", "def f(x):\n    n = x\n    return n\n") == "DROP"


def test_code_annotation_edit_is_not_a_noop() -> None:
    """plain-2: annotations are evaluated and observable (__annotations__, typing.get_type_hints), so an
    annotation-only edit is a real edit; a consistent local rename beside unchanged annotations stays a noop."""

    def act(c, p):
        return lint(PreScreenInput(candidate_text=c, parent_text=p, kind="code")).action

    assert act("def f(x: str):\n    return x\n", "def f(x: int):\n    return x\n") == "PASS"
    assert act("def f(*, k: str = 'a'):\n    return k\n", "def f(*, k: int = 'a'):\n    return k\n") == "PASS"
    assert act("def f(x) -> str:\n    return x\n", "def f(x) -> int:\n    return x\n") == "PASS"
    assert act("def f(x: int) -> int:\n    m = x\n    return m\n",
               "def f(x: int) -> int:\n    n = x\n    return n\n") == "DROP"
