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
    r = run(child="Follow the  instructions carefully.\n", parent="follow the instructions carefully.")
    assert (r.action, r.stage, r.reason, r.status) == ("DROP", "lint", "noop", "ok")


def test_empty_diff_is_noop_drop() -> None:
    r = run(child="child", parent="parent", diff=" \n\t")
    assert (r.action, r.reason) == ("DROP", "noop")


def test_answer_leak_drop() -> None:
    r = run(child=f"Solve it. The answer is {TARGET}.", parent="Solve it.", case_targets=(TARGET,))
    assert (r.action, r.reason) == ("DROP", "answer_leak")


def test_case_id_and_numbered_list_collision_pass() -> None:
    sel = tuple(EvalRecord("parent", str(i), 7, "selection", 1.0) for i in (1, 2, 3))
    r = run(child="1. first\n2. second\n3. third\n", parent="Plan.", case_targets=("1", "2", "3"), selection=sel)
    assert r.action == "PASS"


@pytest.mark.parametrize("target", ["1234567", "12345678", "abcdefg"])
def test_short_or_all_digit_target_not_matched(target: str) -> None:
    r = run(child=f"new {target} text", parent="old text", case_targets=(target,))
    assert r.action == "PASS"


def test_target_inside_longer_word_not_matched() -> None:
    r = run(child=f"xx{TARGET}yy", parent="clean", case_targets=(TARGET,))
    assert r.action == "PASS"


def test_target_already_in_parent_not_matched() -> None:
    r = run(child=f"new {TARGET}", parent=f"old {TARGET}", case_targets=(TARGET,))
    assert r.action == "PASS"


def test_case_targets_none_reports_rule_off() -> None:
    r = run(child="child text", parent="parent text", case_targets=None)
    assert (r.action, r.reason) == ("PASS", "answer_leak_off:no_case_targets")


def test_lint_and_none_make_zero_network_calls(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    calls = []

    def connect(self, address):
        calls.append(address)
        raise OSError("network forbidden")

    monkeypatch.setattr(socket.socket, "connect", connect)
    assert make_screen("none", state_dir=tmp_path) is None
    screen = make_screen("lint", mode="enforce", state_dir=tmp_path)
    assert screen is not None
    assert LINT_VERSION == "lint-1"
    screen(PreScreenInput(candidate_text="child", parent_text="parent"))
    assert calls == []
