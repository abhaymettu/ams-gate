"""SCREENED verdicts, CLI exits, ledger exclusion, ordering, cache isolation and the frozen lock."""

from __future__ import annotations

import json
import subprocess
import sys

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
    cases = tmp_path / "cases.txt"
    cases.write_text("c1\nc2\n", encoding="utf-8")
    child = tmp_path / "child.txt"
    parent = tmp_path / "parent.txt"
    child.write_text("same", encoding="utf-8")
    parent.write_text("same", encoding="utf-8")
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


def test_gate_many_screens_all_children_before_rows() -> None:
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
    s1 = make_screen("lint", state_dir=tmp_path)
    assert s1 is not None
    base = tmp_path / "prescreen.lock.json"
    before = base.read_bytes()
    s2 = make_screen("jev", state_dir=tmp_path, model_id="placeholder")
    assert s2 is not None
    segments = sorted(tmp_path.glob("prescreen.lock.*.json"))
    assert segments and base.read_bytes() == before
