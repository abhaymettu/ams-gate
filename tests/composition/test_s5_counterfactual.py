"""Composition tests for S5: flip_test, discriminate, and placebo_gate composed with gate."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from ams_gate import gate
from ams_gate.contracts import CounterfactualResult, CounterfactualSpec, Verdict
from ams_gate.counterfactual import discriminate, flip_test, placebo_gate


def _rule_fn(case: dict) -> str:
    return "fix" if case["has_bug"] else "keep"


def _rival_fn(case: dict) -> str:
    return "fix" if case["is_cached"] else "keep"


def _make_verdict(name: str, stop_reason: str) -> Verdict:
    return Verdict(
        verdict=name,  # type: ignore[arg-type]
        n=40,
        paired_gain=0.15 if name == "ACCEPT" else 0.0,
        se=0.03,
        ci_low=0.08 if name == "ACCEPT" else -0.06,
        ci_high=0.22 if name == "ACCEPT" else 0.06,
        reliability=0.8,
        reliability_source="self",
        shrunk_gain=0.12 if name == "ACCEPT" else 0.0,
        stop_reason=stop_reason,  # type: ignore[arg-type]
        mode="fixed",
        alpha=0.05,
        min_gain=0.0,
        evals=80,
        fresh_seeds=[10],
        selection_seeds=[0],
        selection_gain=0.25,
    )


def test_flip_test_discriminating_and_non_discriminating() -> None:
    base = {"has_bug": True, "is_cached": True, "irrelevant": True}
    spec = CounterfactualSpec(
        task_id="probe-1",
        rule="fix when has_bug",
        rival="fix when is_cached",
        base_case=base,
        flip_fact="has_bug",
    )
    res_true = flip_test(spec, agent=_rule_fn, oracle=_rule_fn, rule_fn=_rule_fn, rival_fn=_rival_fn)
    assert isinstance(res_true, CounterfactualResult)
    assert res_true.task_id == "probe-1"
    assert res_true.discriminates is True
    assert res_true.flip_passed is True
    assert res_true.placebo_passed is None

    res_rival = flip_test(spec, agent=_rival_fn, oracle=_rule_fn, rule_fn=_rule_fn, rival_fn=_rival_fn)
    assert res_rival.discriminates is True
    assert res_rival.flip_passed is False

    spec_non_disc = CounterfactualSpec(
        task_id="probe-nd",
        rule="fix when has_bug",
        rival="fix when is_cached",
        base_case=base,
        flip_fact="irrelevant",
    )
    res_nd = flip_test(spec_non_disc, agent=_rule_fn, oracle=_rule_fn, rule_fn=_rule_fn, rival_fn=_rival_fn)
    assert res_nd.discriminates is False

    spec_with_placebo = CounterfactualSpec(
        task_id="probe-p",
        rule="fix when has_bug",
        rival="fix when is_cached",
        base_case=base,
        flip_fact="has_bug",
        placebo_fact="irrelevant",
    )
    res_p = flip_test(spec_with_placebo, agent=_rule_fn, oracle=_rule_fn, rule_fn=_rule_fn, rival_fn=_rival_fn)
    assert res_p.discriminates is True and res_p.flip_passed is True
    assert isinstance(res_p.placebo_passed, bool)


def test_flip_test_oracle_cmd_fallback(tmp_path: Path) -> None:
    oracle_script = tmp_path / "oracle.py"
    oracle_script.write_text(
        "import json, sys; c = json.load(sys.stdin); print('fix' if c['has_bug'] else 'keep')\n",
        encoding="utf-8",
    )
    spec = CounterfactualSpec(
        task_id="probe-cmd",
        rule="fix when has_bug",
        rival="fix when is_cached",
        base_case={"has_bug": True, "is_cached": True},
        flip_fact="has_bug",
        oracle_cmd=f"{sys.executable} {oracle_script}",
    )
    res_pass = flip_test(spec, agent=_rule_fn, oracle=None, rule_fn=_rule_fn, rival_fn=_rival_fn)
    res_fail = flip_test(spec, agent=_rival_fn, oracle=None, rule_fn=_rule_fn, rival_fn=_rival_fn)
    assert res_pass.discriminates is True and res_pass.flip_passed is True
    assert res_fail.discriminates is True and res_fail.flip_passed is False


@pytest.mark.parametrize(
    "name,reason",
    [("REJECT", "ucb_below_min_gain"), ("NOISE", "budget_exhausted"), ("UNDISCRIMINATED", "flip_failed")],
)
def test_discriminate_never_upgrades_non_accept(name: str, reason: str) -> None:
    base_v = _make_verdict(name, reason)
    for cf in (
        CounterfactualResult("t1", True, True, None),
        CounterfactualResult("t2", True, False, None),
        CounterfactualResult("t3", True, True, True),
        CounterfactualResult("t4", True, True, False),
        [CounterfactualResult("t1", True, True, None)],
    ):
        out = discriminate(base_v, cf)
        assert out == base_v


def test_discriminate_accept_transitions_and_precedence() -> None:
    acc = _make_verdict("ACCEPT", "lcb_above_min_gain")

    assert discriminate(acc, CounterfactualResult("t1", True, True, None)) == acc
    assert discriminate(acc, [CounterfactualResult("nd", False, False, None), CounterfactualResult("ok", True, True, None)]) == acc

    failed = discriminate(acc, CounterfactualResult("t1", True, False, None))
    assert failed.verdict == "UNDISCRIMINATED"
    assert failed.stop_reason == "flip_failed"
    assert failed.paired_gain == acc.paired_gain and failed.se == acc.se and failed.n == acc.n

    for p_val in (True, False):
        precedence = discriminate(acc, CounterfactualResult("t1", True, False, p_val))
        assert precedence.verdict == "UNDISCRIMINATED" and precedence.stop_reason == "flip_failed"

    v_pt = discriminate(acc, CounterfactualResult("tp", True, True, True))
    v_pf = discriminate(acc, CounterfactualResult("tp", True, True, False))
    assert {v_pt.verdict, v_pf.verdict} == {"ACCEPT", "UNDISCRIMINATED"}
    undisc = v_pt if v_pt.verdict == "UNDISCRIMINATED" else v_pf
    assert undisc.stop_reason == "placebo_matched"
    assert undisc.paired_gain == acc.paired_gain and undisc.shrunk_gain == acc.shrunk_gain


def test_placebo_gate_and_full_composition_with_gate() -> None:
    cases = [f"c{i:02d}" for i in range(40)]

    def eval_placebo(case: str, seed: int) -> float:
        idx = int(case[1:])
        return 0.4 + (0.04 if (idx + seed) % 2 == 0 else -0.04)

    def eval_real_edit(case: str, seed: int) -> float:
        idx = int(case[1:])
        return eval_placebo(case, seed) + 0.3 + (0.01 if idx % 2 == 0 else -0.01)

    def eval_null_edit(case: str, seed: int) -> float:
        return eval_placebo(case, seed)

    v_beat = placebo_gate(eval_real_edit, eval_placebo, cases=cases, seeds=[7], mode="fixed", max_pairs=40, min_pairs=20)
    assert v_beat.verdict == "ACCEPT" and v_beat.paired_gain == pytest.approx(0.3, abs=1e-6)

    v_direct = gate(
        evaluate=lambda cand, c, s: eval_real_edit(c, s) if cand == "child" else eval_placebo(c, s),
        cases=cases,
        seeds=[7],
        mode="fixed",
        max_pairs=40,
        min_pairs=20,
    )
    assert v_beat.verdict == v_direct.verdict
    assert v_beat.paired_gain == pytest.approx(v_direct.paired_gain, abs=1e-9)
    assert v_beat.se == pytest.approx(v_direct.se, abs=1e-9)
    assert v_beat.n == v_direct.n

    v_tie = placebo_gate(eval_null_edit, eval_placebo, cases=cases, seeds=[7], mode="fixed", max_pairs=40, min_pairs=20)
    assert v_tie.verdict != "ACCEPT"

    spec = CounterfactualSpec("comp", "has_bug", "is_cached", {"has_bug": True, "is_cached": True}, "has_bug")
    v_keep = discriminate(v_beat, flip_test(spec, _rule_fn, _rule_fn, _rule_fn, _rival_fn))
    v_drop = discriminate(v_beat, flip_test(spec, _rival_fn, _rule_fn, _rule_fn, _rival_fn))
    assert v_keep.verdict == "ACCEPT"
    assert v_drop.verdict == "UNDISCRIMINATED" and v_drop.stop_reason == "flip_failed"
    assert discriminate(v_tie, flip_test(spec, _rule_fn, _rule_fn, _rule_fn, _rival_fn)) == v_tie
