"""Round-4 plumbing: the documented prescreen="jev" Python path takes allow_egress (plain-4), and the run-level
circuit breaker spans the gates of one run (plain-3, I13)."""

from __future__ import annotations

import pytest
from jev_test_support import fixed_input

from ams_gate import gate
from ams_gate.auto.many import gate_many
from ams_gate.prescreen import jev as jev_mod


def ev(candidate: str, case: str, seed: int) -> float:
    return 0.6 + 0.01 * (hash((candidate, case, seed)) % 3)


CASES = [f"c{i}" for i in range(24)]


def failing_transport(calls):
    def send(url, body, key, timeout_s):
        del url, body, key, timeout_s
        calls.append(1)
        return 500, {}, b"error"
    return send


@pytest.fixture
def jev_env(monkeypatch, tmp_path):
    calls: list[int] = []
    monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
    monkeypatch.setattr(jev_mod, "_urllib_transport", failing_transport(calls))
    monkeypatch.chdir(tmp_path)
    return calls


@pytest.mark.parametrize("mode", ["auto", "sequential"])
def test_gate_threads_allow_egress_to_the_jev_screen(jev_env, tmp_path, mode):
    v = gate(ev, parent="p", child="c", cases=CASES, mode=mode, prescreen="jev", prescreen_input=fixed_input(),
             allow_egress="typesafe", state_dir=str(tmp_path / "s"))
    assert v.prescreen is not None
    assert v.prescreen["status"] != "unavailable:egress_not_acknowledged"
    assert v.prescreen["status"].startswith("error:http_500")
    assert jev_env  # the request was attempted


def test_gate_without_allow_egress_still_refuses(jev_env, tmp_path):
    v = gate(ev, parent="p", child="c", cases=CASES, prescreen="jev", prescreen_input=fixed_input(),
             state_dir=str(tmp_path / "s"))
    assert v.prescreen["status"] == "unavailable:egress_not_acknowledged"
    assert jev_env == []


def test_gate_many_threads_allow_egress(jev_env, tmp_path):
    _w, verdicts = gate_many(ev, parent="p", children=["a", "b"], cases=CASES, prescreen="jev",
                             prescreen_inputs={"a": fixed_input(), "b": fixed_input()}, allow_egress="typesafe",
                             state_dir=str(tmp_path / "s"))
    assert all(v.prescreen["status"] != "unavailable:egress_not_acknowledged" for v in verdicts.values())


def test_circuit_state_spans_the_gates_of_one_run(jev_env, tmp_path):
    """I13: three consecutive errors open the circuit for the rest of the run, across separate gate calls."""
    sd = str(tmp_path / "s")
    got = []
    for _ in range(4):
        v = gate(ev, parent="p", child="c", cases=CASES, prescreen="jev", prescreen_input=fixed_input(),
                 allow_egress="typesafe", state_dir=sd)
        got.append(v.prescreen["status"])
    assert got[:3] == ["error:http_500"] * 3
    assert got[3] == "disabled:circuit"
