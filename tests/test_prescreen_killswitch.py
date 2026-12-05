"""I14 audit sampling and the rotation-only kill switch."""

from __future__ import annotations

import pytest
from jev_test_support import fixed_input

from ams_gate.contracts import EvalRecord
from ams_gate.prescreen import PreScreenInput, make_screen
from ams_gate.prescreen import on_rotation as exported_on_rotation
from ams_gate.prescreen.killswitch import ensure_state, load_state, on_rotation, record_outcome, save_state
from ams_gate.prescreen.lock import MODEL_ID

EVIDENCE = {"n_good": 29, "ship_rule": "passed"}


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
    """C177, C197: audit selection is a deterministic hash of lock and request, independent of every row."""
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
    """C178, C200, C234: outcomes fold into the e-process only at a stream rotation, never mid-epoch."""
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
    """C200: a tripped switch reverts the screen to shadow with disabled:shadow_revert."""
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
    """C203: enforce is not selectable below n_good = 29."""
    with pytest.raises(ValueError, match="n_good >= 29"):
        make_screen("jev", mode="enforce", state_dir=tmp_path, allow_egress="typesafe")
    screen = make_screen("jev", mode="enforce", state_dir=tmp_path, allow_egress="typesafe",
                         shadow_evidence={"n_good": 29, "ship_rule": "passed"})
    assert screen is not None


def test_lock_carries_the_frozen_parameters_at_their_defaults():
    """C175, C180, C190, C196, C197, C199: model, questions, tau 0.90, 3.0 s, rho 0.10, eps_drop 0.10, $2.00 cap."""
    from ams_gate.prescreen.lock import lock_document

    doc = lock_document("jev", "shadow")
    assert doc["model_id"] == "jev-1.14.0" and set(doc["questions"]) == {"degenerate", "answer_leak",
                                                                        "weakens_check", "off_task"}
    assert (doc["tau"], doc["max_chars"], doc["timeout_s"], doc["rho"], doc["eps_drop"], doc["spend_cap_usd"]) == \
        (0.90, 48_000, 3.0, 0.10, 0.10, 2.00)
    assert doc["scrubber_version"] and doc["lint_version"] and doc["shadow_evidence"] == {"n_good": 0}
    with pytest.raises(ValueError, match="n_good >= 29"):
        make_screen("jev", mode="enforce", state_dir=".", allow_egress="typesafe", shadow_evidence={"n_good": 28})


def test_audit_rule_is_the_fixed_hash_below_rho_times_1000():
    """C197: audited iff sha256(lock_sha + request_hash) mod 1000 < 1000 * rho, with no run-time randomness."""
    import hashlib

    from ams_gate.prescreen.jev import audit_selected

    lock_sha = "ab" * 32
    hashes = [hashlib.sha256(str(i).encode()).hexdigest() for i in range(3000)]
    picked = [audit_selected(lock_sha, h, 0.10) for h in hashes]
    assert picked == [int(hashlib.sha256((lock_sha + h).encode()).hexdigest(), 16) % 1000 < 100 for h in hashes]
    assert picked == [audit_selected(lock_sha, h, 0.10) for h in hashes]
    assert 0.07 < sum(picked) / len(picked) < 0.13
    assert not any(audit_selected(lock_sha, h, 0.0) for h in hashes)


def test_kill_switch_is_an_anytime_e_process_tripping_at_one_over_alpha():
    """C199: a betting e-process for H0 d <= eps_drop that trips at E >= 20 and stays quiet at d = eps_drop."""
    from ams_gate.prescreen.killswitch import TRIP_E, fold, initial_state

    assert TRIP_E == 1 / 0.05
    honest = initial_state(0.10)
    for i in range(500):
        fold(honest, [1 if i % 10 == 0 else 0])
        assert not honest["tripped"]
    bad = initial_state(0.10)
    fold(bad, [1, 1, 1])
    assert bad["tripped"] and bad["e_value"] >= TRIP_E


def test_lock_and_thresholds_are_not_tuned_by_the_run(tmp_path, monkeypatch):
    """C234: a run of screened edits changes neither the lock nor the kill-switch state between rotations."""
    from ams_gate.prescreen.lock import LOCK_FILE

    monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
    first = audit_results(tmp_path, monkeypatch, count=5)
    lock_bytes = (tmp_path / LOCK_FILE).read_bytes()
    state = load_state(tmp_path)
    audit_results(tmp_path, monkeypatch, count=60)
    assert first and (tmp_path / LOCK_FILE).read_bytes() == lock_bytes
    after = load_state(tmp_path)
    assert after is not None and state is not None
    assert (after["eps_drop"], after["n"], after["e_value"], after["tripped"]) == \
        (state["eps_drop"], state["n"], state["e_value"], state["tripped"])


def test_stage0a_drops_are_audited_and_a_trip_turns_lint_enforce_off(tmp_path) -> None:
    """C197, C200, C246: in enforce mode the audit covers every would-be DROP, Stage-0a ones included: a fixed share of
    lint drops pass with audited=True by H(lock_sha, input_digest), and a tripped switch passes every edit."""
    from ams_gate.prescreen import input_digest, make_screen
    from ams_gate.prescreen.jev import audit_selected
    from ams_gate.prescreen.killswitch import initial_state, save_state
    from ams_gate.prescreen.types import PreScreenInput

    screen = make_screen("lint", mode="enforce", state_dir=tmp_path)
    inps = [PreScreenInput(candidate_text=f"def f{i}(x):\n    return x\n", parent_text=f"def f{i}(x):\n    return x\n")
            for i in range(200)]
    outs = [screen(inp) for inp in inps]
    audited = [o for o in outs if o.audited]
    assert all(o.action == "DROP" for o in outs if not o.audited)
    assert all(o.action == "PASS" and o.stage == "lint" for o in audited)
    assert 5 <= len(audited) <= 40  # rho = 0.10 of 200
    sha = outs[0].lock_sha
    assert [o.audited for o in outs] == [audit_selected(sha, input_digest(i), 0.10) for i in inps]
    state = initial_state(0.10)
    state["tripped"] = True
    save_state(tmp_path, state)
    out = screen(inps[0])
    assert out.action == "PASS" and out.status == "disabled:shadow_revert"
    shadow = make_screen("lint", mode="shadow", state_dir=tmp_path / "s")
    assert not any(shadow(i).audited for i in inps)


def _audited_lint_input(sha: str):
    from ams_gate.prescreen import PreScreenInput, input_digest
    from ams_gate.prescreen.jev import audit_selected

    for i in range(10000):
        inp = PreScreenInput(candidate_text=f"same text {i}", parent_text=f"same text {i}")
        if audit_selected(sha, input_digest(inp), 0.10):
            return inp
    raise AssertionError("no audited input found")


def test_audited_outcome_reaches_the_switch_the_screen_reads_on_every_entry_point(tmp_path, monkeypatch) -> None:
    """C200, C245, C249: the outcome of an audited drop is recorded in the screen's own kill-switch state for a v0.1 mode
    with state_dir, a screen object built on another directory (gate and gate_many), and the Gate step API; nothing
    lands in the cwd."""
    from ams_gate import gate
    from ams_gate.auto.engine import Core, Gate, GateMeta
    from ams_gate.contracts import EvalRecord, Row
    from ams_gate.prescreen import make_screen
    from ams_gate.prescreen.killswitch import load_state
    from ams_gate.prescreen.lock import lock_document, lock_sha256

    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    inp = _audited_lint_input(lock_sha256(lock_document("lint", "enforce")))
    cases = [f"c{i}" for i in range(12)]

    def ev(candidate: str, case: str, seed: int) -> float:
        return float(candidate.startswith("child"))

    def folded(d) -> int:
        s = load_state(d)
        return int(s["n"]) if s else 0

    sd = tmp_path / "a"
    v = gate(ev, parent="p", child="child", cases=cases, seeds=range(3, 40), mode="sequential",
             prescreen="lint", prescreen_mode="enforce", prescreen_input=inp, state_dir=str(sd))
    assert v.prescreen["audited"] and folded(sd) == 1

    sdb = tmp_path / "b"
    v = gate(evaluate=ev, cases=cases, outcome="binary", horizon=8, seeds=[3],
             prescreen=make_screen("lint", mode="enforce", state_dir=sdb), prescreen_input=inp,
             prescreen_mode="enforce")
    assert v.prescreen["audited"] and folded(sdb) == 1

    sdc = tmp_path / "c"
    g = Gate(Core("EXACT", 8), parent="p", child="child", schedule=[Row(c, 1) for c in cases[:8]],
             meta=GateMeta(outcome="binary"), prescreen=make_screen("lint", mode="enforce", state_dir=sdc),
             prescreen_input=inp, prescreen_mode="enforce")
    st = g.state
    while st.status == "KEEP_SAMPLING":
        recs = []
        for row in st.pending:
            recs += [EvalRecord("p", row.case, row.seed, "confirm", 0.0),
                     EvalRecord("child", row.case, row.seed, "confirm", 1.0)]
        st = g.step(recs)
    assert g.prescreen.audited and folded(sdc) == 1

    from ams_gate import gate_many

    sdd = tmp_path / "d"
    _winner, out = gate_many(ev, parent="p", children=["child1"], cases=cases, outcome="binary", horizon=8, seeds=[3],
                             state_dir=None, cache=False,
                             prescreen=make_screen("lint", mode="enforce", state_dir=sdd),
                             prescreen_inputs={"child1": inp}, prescreen_mode="enforce")
    assert out["child1"].prescreen["audited"] and folded(sdd) == 1
    assert not (cwd / ".ams-gate").exists()


def test_a_new_lock_segment_starts_a_new_kill_switch(tmp_path) -> None:
    """C206, C207: the kill switch belongs to one lock segment; a lock with another eps_drop or sha starts fresh."""
    from ams_gate.prescreen.killswitch import ensure_state, fold, load_state, save_state

    st = ensure_state(tmp_path, 0.10, lock_sha="a" * 64)
    fold(st, [1, 1, 1])
    save_state(tmp_path, st)
    assert ensure_state(tmp_path, 0.10, lock_sha="a" * 64)["n"] == 3
    fresh = ensure_state(tmp_path, 0.05, lock_sha="a" * 64)
    assert fresh["n"] == 0 and fresh["eps_drop"] == 0.05
    fold(fresh, [1]); save_state(tmp_path, fresh)
    other = ensure_state(tmp_path, 0.05, lock_sha="b" * 64)
    assert other["n"] == 0 and load_state(tmp_path)["lock_sha"] == "b" * 64
