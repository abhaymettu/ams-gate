"""I14 audit sampling and the rotation-only kill switch."""

from __future__ import annotations

import pytest
from jev_test_support import fixed_input

from ams_gate.contracts import EvalRecord
from ams_gate.prescreen import PreScreenInput, make_screen
from ams_gate.prescreen import on_rotation as exported_on_rotation
from ams_gate.prescreen.killswitch import ensure_state, load_state, on_rotation, record_outcome, save_state
from ams_gate.prescreen.lock import MODEL_ID

EVIDENCE = {"n_good": 29}


def high_transport(url, body, key, timeout_s):
    import json

    request = json.loads(body.decode("utf-8"))
    response = {
        "model": MODEL_ID,
        "answers": {name: {"type": "noul", "noul": 0.95} for name in request["questions"]},
        "usage": {"input_tokens": 10, "output_tokens": 0},
    }
    return 200, {}, json.dumps(response).encode("utf-8")


def audit_results(tmp_path, monkeypatch, count=100):
    monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
    screen = make_screen("jev", mode="enforce", state_dir=tmp_path, allow_egress="typesafe",
                         shadow_evidence=EVIDENCE, _transport=high_transport)
    assert screen is not None
    out = []
    for i in range(count):
        base = fixed_input()
        inp = PreScreenInput(f"def solve(value):\n    return normalize(value)  # {i}\n", base.parent_text,
                             f"{base.diff}\n# probe {i}\n", base.task_brief, base.kind, traces=base.traces)
        out.append(screen(inp))
    return out


def test_audit_selection_is_deterministic_and_independent_of_rows(tmp_path, monkeypatch):
    results = audit_results(tmp_path, monkeypatch)
    audited = [r for r in results if r.audited]
    drops = [r for r in results if r.action == "DROP"]
    assert audited and drops
    first = audited[0]
    assert first.action == "PASS" and first.status == "ok"

    monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
    state2 = tmp_path / "rows"
    screen = make_screen("jev", mode="enforce", state_dir=state2, allow_egress="typesafe",
                         shadow_evidence=EVIDENCE, _transport=high_transport)
    assert screen is not None
    rows = tuple(EvalRecord("child", f"case{i}", 0, "selection", 1.0) for i in range(3))
    base = fixed_input()
    plain = screen(PreScreenInput(f"audit probe {base.candidate_text}", base.parent_text, f"{base.diff}\n# rows probe\n",
                                  base.task_brief, base.kind, traces=base.traces))
    with_rows = screen(PreScreenInput(f"audit probe {base.candidate_text}", base.parent_text, f"{base.diff}\n# rows probe\n",
                                      base.task_brief, base.kind, selection=rows, traces=base.traces))
    assert (plain.action, plain.audited) == (with_rows.action, with_rows.audited)


def test_pending_outcomes_fold_only_on_rotation(tmp_path):
    state = ensure_state(tmp_path, 0.10)
    before = (state["n"], state["e_value"], state["tripped"], list(state["logw"]))
    record_outcome(tmp_path, True)
    parked = load_state(tmp_path)
    assert parked is not None
    assert (parked["n"], parked["e_value"], parked["tripped"], list(parked["logw"])) == before
    assert parked["pending"] == [1]
    rotated = on_rotation(tmp_path)
    assert exported_on_rotation is on_rotation
    assert rotated is not None
    assert rotated["pending"] == [] and rotated["n"] == 1 and rotated["e_value"] > 1.0
    assert not rotated["tripped"]


def test_tripped_switch_passes_disabled_shadow_revert(tmp_path, monkeypatch):
    state = ensure_state(tmp_path, 0.10)
    state["tripped"] = True
    save_state(tmp_path, state)
    monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
    screen = make_screen("jev", mode="enforce", state_dir=tmp_path, allow_egress="typesafe",
                         shadow_evidence=EVIDENCE, _transport=high_transport)
    assert screen is not None
    r = screen(fixed_input())
    assert (r.action, r.status) == ("PASS", "disabled:shadow_revert")


def test_enforce_jev_requires_shadow_evidence_floor(tmp_path):
    with pytest.raises(ValueError, match="n_good >= 29"):
        make_screen("jev", mode="enforce", state_dir=tmp_path, allow_egress="typesafe")
    screen = make_screen("jev", mode="enforce", state_dir=tmp_path, allow_egress="typesafe",
                         shadow_evidence={"n_good": 29})
    assert screen is not None
