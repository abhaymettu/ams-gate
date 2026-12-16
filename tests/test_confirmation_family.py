"""Development checks of the three actual adoption paths. No study or score history involved."""
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace as NS

import pytest

from ams_gate.contracts import EvalRecord
from ams_gate.integrations import gepa, hillclimb
from ams_gate.integrations.family import Family, Unavailable

CASES = [f"task-{i}" for i in range(40)]


def score(name, case, seed):
    return (1 + int(case.split("-")[-1]) / 100 if name != "old" else 0.0)


def attempt(cases, selected, **kw):
    return hillclimb.confirmed_score(kw.pop("evaluate", score), cases, 0, 1, parent="old", child="new",
                                     selected_on=(selected, 0), outcome="unbounded", **kw)


def test_promotion_refuses_exposed_cases_but_fixed_seed_retest_is_valid():
    seen = []

    def observe(*a):
        seen.append(a)
        return score(*a)

    for selection in (CASES, CASES[:20], [CASES[1] + " "]):
        assert attempt(CASES, selection, evaluate=observe, family=Family(1)) is None
    assert attempt(CASES, CASES, evaluate=observe) is None
    assert seen == []
    assert attempt(CASES, CASES, evaluate=observe, family=Family(1, target="seeds")) > 0
    assert {s for _, _, s in seen}.isdisjoint({0})


def test_promotion_normalizes_selection_and_only_uses_eligible_cases():
    seen = set()

    def observe(name, case, seed):
        seen.add(case)
        return score(name, case, seed)

    assert attempt(CASES, CASES[:10], evaluate=observe) > 0
    assert seen and seen.isdisjoint(CASES[:10])
    family = Family(1, group=lambda c: c.split("-")[-1])
    assert attempt(CASES, ["alias-1"], family=family) is None
    assert attempt(CASES, ["novel-91"], family=family) > 0


def test_fixed_family_compares_one_panel_with_shared_parent_and_keeps_every_verdict():
    seen = []
    sel = [EvalRecord("old", "train", 0, "selection", 0)]

    def evaluate(*a):
        seen.append(a)
        return score(*a)

    family = Family(1)
    with pytest.raises(Unavailable):
        family.compare(evaluate, parent="old", children=["new"], cases=["train", *CASES], selection=sel)
    assert not seen
    _, results = family.compare(evaluate, parent="old", children=["a", "b", "c"], cases=CASES,
                                selection=sel, state_dir=None, outcome="unbounded", horizon=40)
    assert set(results) == {"a", "b", "c"}
    assert sum(v.alpha for v in results.values()) == pytest.approx(0.05)
    assert len(seen) == 4 * len(CASES)
    assert all(s != 0 for _, _, s in seen)
    with pytest.raises(Unavailable):
        family.compare(evaluate, parent="old", children=["renamed"], cases=CASES, selection=sel)


def test_candidate_attempts_are_spent_before_scoring(tmp_path):
    journal = tmp_path / "current.sqlite"

    def interrupted(*a):
        raise OSError("interrupted")

    with pytest.raises(OSError):
        attempt(CASES, ["initial"], family=Family(2, journal=journal), evaluate=interrupted)
    with pytest.raises(Unavailable, match="changed"):
        Family(3, journal=journal).reserve(["new"], [])
    assert attempt(CASES, ["initial"], family=Family(2, journal=journal)) is None
    got = []
    assert attempt(["more-" + str(i) for i in range(40)], ["initial"],
                   family=Family(2, journal=journal), on_verdict=got.append) > 0
    assert got[0].alpha == pytest.approx(0.025)
    with pytest.raises(Unavailable, match="exhausted"):
        Family(2, journal=journal).reserve(["last"], [])


def test_simultaneous_restart_does_not_double_spend(tmp_path):
    journal = tmp_path / "family.sqlite"

    def claim(index):
        try:
            return Family(4, journal=journal).reserve([f"case-{index % 5}"], [])
        except Unavailable:
            return 0

    with ThreadPoolExecutor(4) as pool:
        assert sum(pool.map(claim, range(16))) == pytest.approx(0.05)


def test_default_evaluator_spends_across_repeated_acceptance_calls():
    def evaluate(*a):
        return score(*a)

    got = []
    for i in range(10):
        attempt(CASES, ["train"], evaluate=evaluate, on_verdict=got.append)
    assert len(got) == 10
    assert sum(v.alpha for v in got) == pytest.approx(.05 * 10 / 11)


def test_strict_gepa_checks_payload_before_making_confirm_labels():
    calls = []

    def evaluate(candidate, example, seed):
        calls.append(example)
        return score(candidate, example["body"], seed)

    def criterion(selected):
        return gepa.AmsGateAcceptance(evaluate, [{"body": c, "id": i + 100} for i, c in enumerate(CASES)],
                                       family=Family(2), selection_examples=selected, outcome="unbounded",
                                       inner=NS(should_accept=lambda *a: True))

    proposal = NS(parent_program_ids=[0], candidate="new", subsample_scores_before=[0.],
                  subsample_scores_after=[1.], subsample_indices=[0])
    state = NS(program_candidates=["old"], i=0)
    for selected in (None, [{"id": 111, "body": "other"}], [{"id": 999, "body": CASES[0]}]):
        crit = criterion(selected)
        assert not crit.should_accept(proposal, state)
        assert "ams-gate" in crit.reject_reason(proposal, state)
    assert calls == []
    crit = criterion([{"body": "fresh-82", "id": 1}])
    assert crit.should_accept(proposal, state)
    assert not crit.should_accept(proposal, state)
    assert "already exposed" in crit.reject_reason(proposal, state)


def test_alias_concurrency_and_reuse_contract():
    f = Family()
    with pytest.raises(Unavailable):
        f.reserve(["café", "cafe\u0301"], [])
    with pytest.raises(Unavailable):
        f.reserve([{"id": 1, "text": "case"}, {"id": 2, "text": "case"}], [])
    assert f.reserve(["a"], []) == .025
    with pytest.raises(Unavailable):
        f.reserve(["a"], [])
    assert f.reserve(["b"], []) == pytest.approx(.05 / 6)
    with pytest.raises(ValueError):
        Family(True)
    with pytest.raises(ValueError):
        Family(None, alpha=float("nan"))


def test_selection_history_survives_a_restart(tmp_path):
    for journal in [None, tmp_path / "live.sqlite"]:
        family = Family(journal=journal)
        family.reserve(["confirm-1"], ["train"])
        if journal:
            family = Family(journal=journal)
        with pytest.raises(Unavailable):
            family.reserve(["train"], ["another"])
        family.reserve(["confirm-2"], ["train"])


def test_harness2_adoption_excludes_related_tasks_and_retains_base_on_exhaustion(tmp_path, monkeypatch):
    from harness2.core import selection

    from ams_gate.integrations import harness2

    seen = []
    kept = []
    declined = []
    adapter = NS(base_harness=lambda: tmp_path / "base")
    candidates = {"proposed": NS(run_dir=tmp_path)}

    def evaluate(path, task, index):
        seen.append(task)
        return score("old" if path.name == "base" else "new", task, index)

    def original(*a, **kw):
        kept.append(True)
        return {"actual": True}

    monkeypatch.setattr(selection, "_persist", lambda s, *a: declined.append(s.ams_gate))
    monkeypatch.setattr(selection, "reflect_adoption", original)
    try:
        family = Family(2, group=lambda c: c.split("-")[-1])
        harness2.patch(evaluate=evaluate, cases=CASES, family=family, selection_examples=["related-1"],
                       outcome="unbounded", on_verdict=lambda *a: None)
        for _ in range(2):
            sel = NS(ok=True, chosen_is_base=False, chosen_label="proposed", mode="agg", k=1)
            selection.reflect_adoption("train-0", sel, candidates, adapter=adapter, prop=None, work_dir=tmp_path)
        assert len(kept) == 1 and len(declined) == 1
        assert declined[0]["n"] == 0 and "exposed" in declined[0]["stop_reason"]
        assert seen and set(seen).isdisjoint({"task-0", "task-1"})
    finally:
        harness2.unpatch()
