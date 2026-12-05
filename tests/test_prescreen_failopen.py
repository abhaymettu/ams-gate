"""I13 fail-open: every runtime screen failure passes; only valid ok DROPs in enforce mode drop."""

from __future__ import annotations

import json
import os

import pytest

from ams_gate import gate
from ams_gate.prescreen import PreScreenInput, PreScreenResult, make_screen

CASES = [f"c{i}" for i in range(10)]


def ev(candidate: str, case: str, seed: int) -> float:
    return float(candidate == "child")


def result(action="PASS", status="ok"):
    return PreScreenResult(action=action, stage="lint", reason=None, scores={}, max_score=None, model_id=None,
                           lock_sha=None, latency_ms=0.0, status=status)


def baseline():
    return gate(evaluate=ev, cases=CASES, outcome="binary", horizon=8, seeds=[3], state_dir=None)


def strip(v):
    d = v.to_dict()
    d.pop("prescreen", None)
    return json.dumps(d, sort_keys=True)


def run(screen):
    return gate(evaluate=ev, cases=CASES, outcome="binary", horizon=8, seeds=[3], state_dir=None,
                prescreen=screen, prescreen_input=PreScreenInput("child", "parent"), prescreen_mode="enforce")


@pytest.mark.parametrize("exc", [Exception("x"), TimeoutError("x"), OSError("x"), ValueError("x")])
def test_exceptions_pass_with_error_class(exc) -> None:
    """C188: an exception inside the screen is PASS and leaves the gate verdict unchanged."""
    def screen(inp):
        raise exc

    v = run(screen)
    assert strip(v) == strip(baseline())
    assert v.prescreen["action"] == "PASS"
    assert v.prescreen["status"] == f"error:{type(exc).__name__}"


@pytest.mark.parametrize("bad", [None, object(), "PASS"])
def test_wrong_result_type_passes(bad) -> None:
    """C188: a malformed screen result is PASS and leaves the gate verdict unchanged."""
    v = run(lambda inp: bad)
    assert strip(v) == strip(baseline())
    assert v.prescreen["action"] == "PASS"
    assert v.prescreen["status"].startswith("error:")


def test_accept_action_is_malformed_and_passes() -> None:
    """C176, C188: Stage-0 can never return ACCEPT; an ACCEPT result is PASS."""
    v = run(lambda inp: result(action="ACCEPT"))
    assert strip(v) == strip(baseline())
    assert v.prescreen["status"] == "error:malformed"


def test_drop_with_non_ok_status_passes() -> None:
    """C186, C188: a DROP whose status is not ok is PASS."""
    v = run(lambda inp: result(action="DROP", status="error:schema"))
    assert strip(v) == strip(baseline())
    assert (v.prescreen["action"], v.prescreen["status"]) == ("PASS", "error:schema")


def test_keyboard_interrupt_is_not_caught() -> None:
    def screen(inp):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run(screen)


@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root can write a read-only directory")
def test_unwritable_lock_dir_passes_error_io(tmp_path) -> None:
    """C193: a lock write failure is PASS with error:io."""
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(0o500)
    try:
        screen = make_screen("lint", mode="enforce", state_dir=locked)
        r = screen(PreScreenInput(candidate_text="same", parent_text="same"))
        assert (r.action, r.status) == ("PASS", "error:io")
    finally:
        locked.chmod(0o700)


def test_no_input_never_judges_labels(tmp_path, monkeypatch):
    """Fail-open (I13): without host text the screen is not called; labels that differ only in case never drop."""
    from ams_gate import gate

    monkeypatch.chdir(tmp_path)
    calls = []

    def ev(candidate, case, seed):
        calls.append(candidate)
        return float((hash((candidate, case, seed)) % 2) == 0)

    v = gate(ev, parent="Prompt A", child="prompt a", cases=[str(i) for i in range(10)], seeds=range(10),
             outcome="binary", prescreen="lint", prescreen_mode="enforce", state_dir=None)
    assert v.verdict != "SCREENED"
    assert v.prescreen["status"] == "unavailable:no_input" and v.prescreen["action"] == "PASS"
    assert calls


def test_screen_result_with_unserializable_text_fields_fails_open(tmp_path, monkeypatch):
    """C188 (I13): a custom screen whose reason, model_id or lock_sha is not text is an invalid result: PASS with an
    error status, and the verdict still serializes."""
    from ams_gate import gate
    from ams_gate.prescreen.types import PreScreenInput, PreScreenResult

    monkeypatch.chdir(tmp_path)
    for field in ("reason", "model_id", "lock_sha"):
        def screen(inp, field=field):
            kw = {"action": "DROP", "stage": "lint", "reason": "x", "scores": {}, "max_score": None, "model_id": None, "lock_sha": None,
                      "latency_ms": 0.0, "status": "ok", "enforced": True}
            kw[field] = {"x"}
            return PreScreenResult(**kw)
        v = gate(lambda c, case, seed: float(c == "b"), parent="a", child="b", cases=[str(i) for i in range(10)],
                 seeds=range(10), outcome="binary", prescreen=screen, prescreen_mode="enforce", state_dir=None,
                 prescreen_input=PreScreenInput(candidate_text="b", parent_text="a"))
        assert v.verdict != "SCREENED" and v.prescreen["action"] == "PASS", field
        v.to_json()
