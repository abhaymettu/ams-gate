"""SCREENED verdicts, CLI exits, ledger exclusion, ordering, cache isolation and the frozen lock."""

from __future__ import annotations

import json
import subprocess
import sys

import pytest

from ams_gate import gate, gate_many
from ams_gate.auto.engine import Core, Gate, GateMeta
from ams_gate.auto.many import read_ledger, report
from ams_gate.contracts import Row
from ams_gate.prescreen import PreScreenInput, make_screen

CASES = [f"c{i}" for i in range(12)]


def ev(candidate: str, case: str, seed: int) -> float:
    return float(candidate.startswith("child"))


def drop_input() -> PreScreenInput:
    return PreScreenInput(candidate_text="same text", parent_text="same text")


def pass_input() -> PreScreenInput:
    return PreScreenInput(candidate_text="child text", parent_text="parent text")


def test_screened_schema_zero_calls_and_json_nulls(tmp_path) -> None:
    """C165, C241: a SCREENED verdict draws no rows and serializes the report fields as JSON null."""
    calls = []
    def counted(*args):
        calls.append(args)
        return 1.0
    v = gate(evaluate=counted, cases=CASES, outcome="binary", horizon=8, seeds=[3], state_dir=str(tmp_path),
             prescreen="lint", prescreen_input=drop_input(), prescreen_mode="enforce")
    assert (v.verdict, v.stop_reason, v.n, v.evals, v.calls, v.cached_parent_calls) == \
        ("SCREENED", "prescreen", 0, 0, 0, 0)
    assert calls == []
    d = v.to_dict()
    for key in ("paired_gain", "se", "ci_low", "ci_high", "reliability", "shrunk_gain"):
        assert d[key] is None
    assert d["prescreen"]["action"] == "DROP" and d["prescreen"]["enforced"] is True
    json.dumps(d, allow_nan=False)


def test_shadow_drop_is_recorded_but_not_enforced(tmp_path) -> None:
    """C202: shadow mode records the Stage-0 result, drops nothing and sends the edit to the gate."""
    v = gate(evaluate=ev, cases=CASES, outcome="binary", horizon=8, seeds=[3], state_dir=str(tmp_path),
             prescreen="lint", prescreen_input=drop_input(), prescreen_mode="shadow")
    assert v.verdict != "SCREENED"
    assert (v.prescreen["action"], v.prescreen["enforced"]) == ("DROP", False)


def test_gate_constructor_can_screen() -> None:
    g = Gate(Core("EXACT", 8), schedule=[Row(c, 1) for c in CASES[:8]], meta=GateMeta(outcome="binary"),
             prescreen="lint", prescreen_input=drop_input(), prescreen_mode="enforce")
    st = g.step([])
    assert (st.status, st.verdict.verdict, st.verdict.stop_reason) == ("SCREENED", "SCREENED", "prescreen")


def test_cli_exit_16_and_missing_text_exit_2(tmp_path) -> None:
    """C166, C242: the SCREENED exit is 16; enforce mode is spelled --prescreen-mode enforce."""
    cases = tmp_path / "cases.txt"
    cases.write_text("c1\nc2\n", encoding="utf-8")
    child = tmp_path / "child.txt"
    parent = tmp_path / "parent.txt"
    child.write_text("unchanged", encoding="utf-8")
    parent.write_text("unchanged", encoding="utf-8")
    eval_py = tmp_path / "eval.py"
    eval_py.write_text("import sys\nprint(1)\n", encoding="utf-8")
    base = [sys.executable, "-m", "ams_gate.cli", "run", "--eval-cmd", f"{sys.executable} {eval_py} {{candidate}} {{case}} {{seed}}",
            "--cases", str(cases), "--state-dir", str(tmp_path / "state")]
    bad = subprocess.run(base + ["--prescreen", "lint"], capture_output=True, text=True, check=False)
    assert bad.returncode == 2
    good = subprocess.run(base + ["--prescreen", "lint", "--prescreen-mode", "enforce", "--candidate-text", str(child),
                                  "--parent-text", str(parent)], capture_output=True, text=True, check=False)
    assert good.returncode == 16, good.stderr + good.stdout


def test_report_excludes_screened_and_counts_them(tmp_path) -> None:
    """C217, C218: the ledger counts SCREENED gates and reports the post-screen ACCEPT rate beside the pre-screen rate."""
    state = str(tmp_path)
    gate(evaluate=ev, cases=CASES, outcome="binary", horizon=8, seeds=[3], state_dir=state,
         prescreen="lint", prescreen_input=drop_input(), prescreen_mode="enforce")
    gate(evaluate=ev, cases=CASES, outcome="binary", horizon=8, seeds=[3], state_dir=state,
         prescreen="lint", prescreen_input=pass_input(), prescreen_mode="enforce")
    entries = read_ledger(state)
    assert [e["verdict"]["verdict"] for e in entries] == ["SCREENED", "ACCEPT"]
    r = report(state)
    assert (r["gates"], r["screened"], r["verdicts"]["SCREENED"]) == (1, 1, 1)
    assert r["false_keep_bound"] == entries[1]["verdict"]["alpha"]
    assert r["prescreen_pass_accept_rate"] == 1.0
    assert r["pre_screen_accept_rate"] == 0.5  # ACCEPTs over every proposed edit, measured before any is screened


def test_gate_many_screens_all_children_before_rows() -> None:
    """C179, C215: gate_many screens all K children before any row is drawn and keeps alpha / K."""
    events = []
    def screen(inp):
        events.append(("screen", inp.candidate_text))
        return make_screen("lint", state_dir=".")(inp) if False else __import__("ams_gate.prescreen").prescreen.types.PreScreenResult(
            action="PASS", stage="lint", reason=None, scores={}, max_score=None, model_id=None, lock_sha=None,
            latency_ms=0.0, status="ok")
    def scored(candidate, case, seed):
        events.append(("eval", candidate))
        return 1.0 if candidate.startswith("child") else 0.0
    inputs = {c: PreScreenInput(candidate_text=c, parent_text="parent") for c in ("child1", "child2", "child3")}
    _w, vs = gate_many(evaluate=scored, cases=CASES, parent="parent", children=list(inputs), state_dir=None,
                       prescreen=screen, prescreen_inputs=inputs, prescreen_mode="enforce", outcome="binary", horizon=8)
    assert [x for x in events[:3] if x[0] == "screen"] == [("screen", c) for c in inputs]
    assert all(v.alpha == 0.05 / 3 for v in vs.values())


def test_all_screened_gate_many_zero_eval_and_no_cache(tmp_path) -> None:
    """C216: a SCREENED child draws no rows and never touches the parent-score cache."""
    calls = []
    def scored(*args):
        calls.append(args)
        return 1.0
    inputs = {c: drop_input() for c in ("child1", "child2")}
    _w, vs = gate_many(evaluate=scored, cases=CASES, parent="parent", children=list(inputs), state_dir=str(tmp_path),
                       cache=True, prescreen="lint", prescreen_inputs=inputs, prescreen_mode="enforce",
                       outcome="binary", horizon=8)
    assert all(v.verdict == "SCREENED" for v in vs.values())
    assert calls == []
    assert not (tmp_path / "cache").exists()


def test_lock_written_before_first_eval_and_sha_in_verdict(tmp_path) -> None:
    """C180: the lock is written before the first confirm row and its SHA-256 is in the verdict."""
    seen = []
    def scored(candidate, case, seed):
        seen.append((tmp_path / "prescreen.lock.json").is_file())
        return 1.0 if candidate == "child" else 0.0
    v = gate(evaluate=scored, cases=CASES, outcome="binary", horizon=8, seeds=[3], state_dir=str(tmp_path),
             prescreen="lint", prescreen_input=pass_input(), prescreen_mode="enforce")
    assert seen and all(seen)
    from ams_gate.prescreen.lock import canonical_json, lock_sha256
    doc = json.loads((tmp_path / "prescreen.lock.json").read_text(encoding="utf-8"))
    assert v.prescreen["lock_sha"] == lock_sha256(doc)
    assert (tmp_path / "prescreen.lock.json").read_text(encoding="utf-8").strip() == canonical_json(doc)


def test_changed_lock_config_writes_new_segment(tmp_path) -> None:
    """C180, C175: a changed lock parameter writes a new segment and never mutates the existing lock."""
    s1 = make_screen("lint", state_dir=tmp_path)
    assert s1 is not None
    base = tmp_path / "prescreen.lock.json"
    before = base.read_bytes()
    s2 = make_screen("jev", state_dir=tmp_path, tau=0.91)
    assert s2 is not None
    segments = sorted(tmp_path.glob("prescreen.lock.*.json"))
    assert segments and base.read_bytes() == before


def _cli(tmp_path, *extra):
    cases = tmp_path / "cases.txt"
    cases.write_text("".join(f"c{i}\n" for i in range(12)), encoding="utf-8")
    same = tmp_path / "same.txt"
    same.write_text("unchanged", encoding="utf-8")  # a noop outside the rho audit slice of the lint-4 lock
    eval_py = tmp_path / "eval.py"
    eval_py.write_text("import sys\nprint(1)\n", encoding="utf-8")
    cmd = [sys.executable, "-m", "ams_gate.cli", "run", "--eval-cmd",
           f"{sys.executable} {eval_py} {{candidate}} {{case}} {{seed}}", "--cases", str(cases),
           "--state-dir", str(tmp_path / "state"), "--candidate-text", str(same), "--parent-text", str(same), *extra]
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def test_prescreen_seam_arguments_and_cli_choices_default_none_and_shadow(tmp_path) -> None:
    """C162, C242: gate, gate_many and Gate take prescreen= (default None); the CLI offers none, lint, jev, defaults
    to none and to shadow mode."""
    import inspect

    for fn in (gate, gate_many, Gate.__init__):
        param = inspect.signature(fn).parameters["prescreen"]
        assert param.default is None
    for fn in (gate, gate_many, Gate.__init__):
        assert inspect.signature(fn).parameters["prescreen_mode"].default == "shadow"
    assert inspect.signature(make_screen).parameters["mode"].default == "shadow"
    help_text = _cli(tmp_path, "--help").stdout
    assert "--prescreen {none,lint,jev}" in help_text and "--prescreen-mode {shadow,enforce}" in help_text
    assert _cli(tmp_path, "--prescreen", "bogus").returncode == 2
    assert _cli(tmp_path, "--prescreen-mode", "bogus").returncode == 2
    # identical texts would be a noop DROP, so exit 16 shows the screen ran in enforce mode only
    assert _cli(tmp_path, "--prescreen", "none", "--prescreen-mode", "enforce").returncode != 16
    assert _cli(tmp_path, "--prescreen", "lint").returncode not in (2, 16)
    assert _cli(tmp_path, "--prescreen", "lint", "--prescreen-mode", "enforce").returncode == 16


def test_screened_verdict_keeps_every_i3_key_and_is_not_accepted(tmp_path) -> None:
    """C165, C241: a SCREENED verdict carries every key an evaluated verdict carries, null report fields, evals 0."""
    kw = {"evaluate": ev, "cases": CASES, "outcome": "binary", "horizon": 8, "seeds": [3],
          "state_dir": str(tmp_path), "prescreen": "lint", "prescreen_mode": "enforce"}
    screened = gate(prescreen_input=drop_input(), **kw)
    evaluated = gate(prescreen_input=pass_input(), **kw)
    assert evaluated.verdict == "ACCEPT" and screened.verdict == "SCREENED"
    assert set(screened.to_dict()) == set(evaluated.to_dict())
    doc = json.loads(screened.to_json())
    assert doc["evals"] == 0 and doc["stop_reason"] == "prescreen" and doc["prescreen"]["action"] == "DROP"
    for key in ("paired_gain", "se", "ci_low", "ci_high", "reliability", "shrunk_gain"):
        assert key in doc and doc[key] is None


def test_screened_gates_leave_the_history_plan_and_stay_in_the_ledger(tmp_path) -> None:
    """C217: a SCREENED gate has no rows, so history plans ignore it, and it is still counted in the ledger."""
    from ams_gate.auto.planner import history_stats

    state = str(tmp_path)
    gate(evaluate=ev, cases=CASES, outcome="binary", horizon=8, seeds=[3], state_dir=state,
         prescreen="lint", prescreen_input=drop_input(), prescreen_mode="enforce")
    entries = read_ledger(state)
    assert len(entries) == 1 and entries[0]["verdict"]["verdict"] == "SCREENED" and entries[0]["stats"] is None
    assert history_stats(state, None) is None


def test_gate_many_alpha_over_all_children_when_some_are_screened() -> None:
    """C215, C236: Bonferroni stays alpha / K over every child, screened or not, never alpha / K'."""
    from ams_gate.prescreen.types import PreScreenResult

    def screen(inp):
        action = "DROP" if inp.candidate_text == "child1" else "PASS"
        return PreScreenResult(action=action, stage="lint", reason="noop" if action == "DROP" else None, scores={},
                               max_score=None, model_id=None, lock_sha=None, latency_ms=0.0, status="ok")

    inputs = {c: PreScreenInput(candidate_text=c, parent_text="parent") for c in ("child1", "child2", "child3")}
    _w, vs = gate_many(evaluate=lambda c, k, s: float(c.startswith("child")), cases=CASES, parent="parent",
                       children=list(inputs), state_dir=None, prescreen=screen, prescreen_inputs=inputs,
                       prescreen_mode="enforce", outcome="binary", horizon=8)
    assert vs["child1"].verdict == "SCREENED"
    assert {v.alpha for v in vs.values()} == {0.05 / 3}


def _kill_state_after_gate(tmp_path, audited: bool):
    from ams_gate.prescreen.killswitch import ensure_state, load_state
    from ams_gate.prescreen.types import PreScreenResult

    def screen(inp):
        return PreScreenResult(action="PASS", stage="jev", reason=None, scores={}, max_score=None, model_id=None,
                               lock_sha=None, latency_ms=0.0, status="ok", audited=audited)

    ensure_state(tmp_path, 0.10)
    v = gate(evaluate=ev, cases=CASES, outcome="binary", horizon=8, seeds=[3], state_dir=str(tmp_path), cache=True,
             prescreen=screen, prescreen_input=pass_input(), prescreen_mode="enforce")
    return v, load_state(tmp_path)


def test_accept_rotates_the_kill_switch_and_audited_accepts_feed_it(tmp_path) -> None:
    """C178, C198: a Stage-1 ACCEPT rotates the kill switch, which folds audited outcomes; unaudited ones add none."""
    v, state = _kill_state_after_gate(tmp_path / "audited", True)
    assert v.verdict == "ACCEPT" and state["rotations"] == 1 and state["pending"] == []
    assert state["n"] == 1 and state["e_value"] > 1.0
    v, state = _kill_state_after_gate(tmp_path / "plain", False)
    assert v.verdict == "ACCEPT" and state["rotations"] == 1 and state["n"] == 0 and state["e_value"] == 1.0


def test_flip_probe_runs_after_stage_zero_unchanged(tmp_path, monkeypatch) -> None:
    """C219, C235: a candidate that passed Stage-0 and the gate still faces the probe, called exactly as without it."""
    from ams_gate.auto import output
    from ams_gate.contracts import CounterfactualResult
    from ams_gate.counterfactual import probe

    v = gate(evaluate=ev, cases=CASES, outcome="binary", horizon=8, seeds=[3], state_dir=None,
             prescreen="lint", prescreen_input=pass_input(), prescreen_mode="enforce")
    assert v.verdict == "ACCEPT" and v.prescreen["action"] == "PASS"
    seen = []

    def flip(spec, agent, oracle=None):
        seen.append((spec.task_id, oracle))
        return CounterfactualResult(spec.task_id, True, True, False)

    monkeypatch.setattr(probe, "flip_test", flip)
    spec = tmp_path / "flip.json"
    spec.write_text(json.dumps({"agent_cmd": "true", "spec": {"task_id": "t", "rule": "a", "rival": "not a",
                                                              "base_case": {"a": True}, "flip_fact": "a"}}))
    out = output.run_flip(v, str(spec))
    assert seen == [("t", None)] and out.counterfactual["flip"] == "pass" and out.verdict == "ACCEPT"
    assert out.prescreen == v.prescreen


def test_prescreen_input_and_result_carry_exactly_the_listed_fields() -> None:
    """C163, C164: the screen reads only the listed inputs and returns the listed result fields."""
    import dataclasses

    from ams_gate.prescreen import PreScreenResult

    assert [f.name for f in dataclasses.fields(PreScreenInput)] == [
        "candidate_text", "parent_text", "diff", "task_brief", "kind", "case_targets", "selection", "traces"]
    result_fields = {f.name for f in dataclasses.fields(PreScreenResult)}
    assert {"action", "stage", "reason", "scores", "max_score", "model_id", "lock_sha", "latency_ms", "status",
            "trace_truncated", "audited"} <= result_fields
    assert result_fields - {"action", "stage", "reason", "scores", "max_score", "model_id", "lock_sha", "latency_ms",
                            "status", "trace_truncated", "audited"} == {"enforced", "cached", "egress"}


def test_hillclimb_adapter_builds_the_screen_input_from_parent_and_child_text(tmp_path) -> None:
    """C167: the host adapter hands the loop's parent and child text to Stage-0 through prescreen_input(parent, child)."""
    from ams_gate.integrations import hillclimb

    seen = []

    def build(parent, child):
        seen.append((parent, child))
        return PreScreenInput(candidate_text=child, parent_text=parent)

    v = hillclimb.confirm_win(lambda cand, case, seed: 1.0, CASES, parent="same text", child="Same  Text",
                              prescreen="lint", prescreen_input=build, prescreen_mode="enforce",
                              state_dir=str(tmp_path), outcome="binary")
    assert seen == [("same text", "Same  Text")]
    assert v.verdict == "SCREENED" and v.prescreen["reason"] == "noop"


def test_harness2_without_an_input_builder_screens_nothing_rather_than_path_strings(tmp_path) -> None:
    """C167, C202: with no prescreen_input builder the harness2 adapter hands the gate no screen input (PASS
    unavailable:no_input), never the harness directory paths as if they were candidate text."""
    from ams_gate.integrations.harness2 import screen_input_for
    from ams_gate.prescreen.types import PreScreenInput

    parent, child = tmp_path / "base", tmp_path / "harnesses" / "h1"
    assert screen_input_for(None, parent, child) is None
    given = PreScreenInput(candidate_text="c", parent_text="p")
    assert screen_input_for(given, parent, child) is given
    built = screen_input_for(lambda p, c: PreScreenInput(candidate_text=c.name, parent_text=p.name), parent, child)
    assert built.candidate_text == "h1" and built.parent_text == "base"
    import pytest

    with pytest.raises(TypeError):
        screen_input_for(lambda p, c: "not an input", parent, child)


def test_audited_outcome_folds_at_once_when_no_parent_stream_exists(tmp_path, monkeypatch) -> None:
    """C178, C198, C200, C245: with the cache off (CLI default) or a v0.1 mode there is no stream to rotate, so each gate is
    its own epoch and an audited Stage-1 outcome folds into the e-process at once instead of waiting forever."""
    from ams_gate.prescreen.killswitch import ensure_state, load_state
    from ams_gate.prescreen.types import PreScreenResult

    def screen(inp):
        return PreScreenResult(action="PASS", stage="jev", reason=None, scores={}, max_score=None, model_id=None,
                               lock_sha=None, latency_ms=0.0, status="ok", audited=True)

    d = tmp_path / "auto"
    ensure_state(d, 0.10)
    v = gate(evaluate=ev, cases=CASES, outcome="binary", horizon=8, seeds=[3], state_dir=str(d), cache=False,
             prescreen=screen, prescreen_input=pass_input(), prescreen_mode="enforce")
    state = load_state(d)
    assert v.verdict == "ACCEPT" and state["pending"] == [] and state["n"] == 1 and state["rotations"] == 1
    monkeypatch.chdir(tmp_path)
    ensure_state(".ams-gate", 0.10)
    v = gate(evaluate=ev, cases=CASES, mode="sequential", seeds=range(3, 40), prescreen=screen,
             prescreen_input=pass_input(), prescreen_mode="enforce")
    state = load_state(".ams-gate")
    assert v.verdict in ("ACCEPT", "REJECT", "NOISE") and state["pending"] == [] and state["n"] == 1


def test_v01_modes_pass_state_dir_to_the_prescreen(tmp_path, monkeypatch) -> None:
    """C200: the kill-switch and lock state of an explicit v0.1 mode live in the caller's state_dir, not the cwd."""
    import pytest

    from ams_gate.prescreen import plumbing

    seen = []
    monkeypatch.setattr(plumbing, "resolve_screen", lambda p, mode, state_dir, allow_egress=None: seen.append(state_dir))
    gate(ev, parent="p", child="c", cases=["a", "b", "c", "d"], seeds=list(range(6)), mode="sequential",
         bounds=(0.0, 1.0), prescreen="lint", prescreen_mode="enforce", state_dir=str(tmp_path))
    assert seen == [str(tmp_path)]
    with pytest.raises(ValueError, match="state_dir"):
        gate(ev, parent="p", child="c", cases=["a"], seeds=[1], mode="sequential", bounds=(0.0, 1.0),
             state_dir=str(tmp_path))


def test_screened_summary_line_names_the_screen_not_a_nan_gain(tmp_path) -> None:
    """C165: the one-line summary of a SCREENED verdict says Stage 0 dropped it; it prints no nan gain."""
    v = gate(evaluate=ev, cases=CASES, outcome="binary", horizon=8, seeds=[3], state_dir=str(tmp_path),
             prescreen="lint", prescreen_input=drop_input(), prescreen_mode="enforce")
    line = v.summary()
    assert line.startswith("SCREENED:") and "nan" not in line and "Stage 0" in line


def test_enforce_mode_reloads_the_frozen_enforce_lock(tmp_path) -> None:
    """C203: `--prescreen jev --prescreen-mode enforce` with no lock fields picks up the enforce lock already frozen
    in the state dir (n_good >= 29) instead of refusing for a default lock with no shadow evidence."""
    import shutil

    from jev_test_support import ship_passed

    from ams_gate.prescreen import make_screen
    from ams_gate.prescreen.lock import frozen_enforce_fields
    from bench.ac.loop import LOG_ROOT

    shutil.copy(LOG_ROOT / "prescreen.enforce.lock.json", tmp_path / "prescreen.enforce.lock.json")
    ship_passed(tmp_path, **frozen_enforce_fields(tmp_path))
    screen = make_screen("jev", mode="enforce", state_dir=tmp_path, allow_egress="typesafe")
    assert screen is not None
    with pytest.raises(ValueError):
        make_screen("jev", mode="enforce", state_dir=tmp_path / "empty", allow_egress="typesafe")


def test_jev_enforce_refuses_a_lock_without_a_passed_ship_rule(tmp_path) -> None:
    """C203 and the STATEMENT-V03 ship rule: jev enforce runs only when ship-decision.json in the state dir records
    ship rule passed for this lock's sha; the committed AC decision is failed, and a decision for another lock or a
    ship rule written into the lock itself counts for nothing."""
    import json
    import shutil

    from jev_test_support import ship_passed

    from ams_gate.prescreen import make_screen
    from ams_gate.prescreen.lock import SHIP_DECISION_FILE, lock_document, lock_sha256
    from bench.ac.loop import LOG_ROOT

    shutil.copy(LOG_ROOT / "prescreen.enforce.lock.json", tmp_path / "prescreen.enforce.lock.json")
    shutil.copy(LOG_ROOT / SHIP_DECISION_FILE, tmp_path / SHIP_DECISION_FILE)
    with pytest.raises(ValueError, match="ship rule passed"):
        make_screen("jev", mode="enforce", state_dir=tmp_path, allow_egress="typesafe")
    with pytest.raises(ValueError, match="ship rule passed"):
        make_screen("jev", mode="enforce", state_dir=tmp_path / "b", allow_egress="typesafe",
                    shadow_evidence={"n_good": 40, "ship_rule": "passed"})
    ship_passed(tmp_path / "c", shadow_evidence={"n_good": 41})  # passed, but for another lock
    with pytest.raises(ValueError, match="ship rule passed"):
        make_screen("jev", mode="enforce", state_dir=tmp_path / "c", allow_egress="typesafe",
                    shadow_evidence={"n_good": 40})
    sha = lock_sha256(lock_document("jev", "enforce", shadow_evidence={"n_good": 40}))
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / SHIP_DECISION_FILE).write_text(json.dumps({"lock_sha256": sha, "ship_rule": "failed"}))
    with pytest.raises(ValueError, match="ship rule passed"):
        make_screen("jev", mode="enforce", state_dir=tmp_path / "d", allow_egress="typesafe",
                    shadow_evidence={"n_good": 40})
    ship_passed(tmp_path / "e", shadow_evidence={"n_good": 40})
    assert make_screen("jev", mode="enforce", state_dir=tmp_path / "e", allow_egress="typesafe",
                       shadow_evidence={"n_good": 40}) is not None
