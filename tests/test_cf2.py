"""CF2 (STATEMENT): the v0.2 verdict's counterfactual field (DESIGN-V02 11.4), CF2a parity with CF1's logs, the CF2b
shipping-fee domain, and replay from logs (DESIGN-V02 13, J2)."""

from __future__ import annotations

import itertools
import json
from pathlib import Path

import pytest

from ams_gate.contracts import CounterfactualResult
from ams_gate.counterfactual import shipping
from ams_gate.counterfactual.probe import discriminate, expr_fn
from ams_gate.counterfactual.verdict import counterfactual_field, with_counterfactual
from bench import cf2, common


def test_cf2a_cf1_logs_replay_120_of_120() -> None:
    a = cf2.cf2a()
    assert (a["n"], a["equal"], a["changed"], a["undetermined"]) == (120, 120, 0, 0), a["diffs"]


@pytest.mark.parametrize("disc,flip,placebo", list(itertools.product((True, False), (True, False), (None, True, False))))
@pytest.mark.parametrize("verdict", ["ACCEPT", "REJECT"])
def test_c48_counterfactual_field_matches_discriminate(disc, flip, placebo, verdict) -> None:
    cf = CounterfactualResult("t", discriminates=disc, flip_passed=flip, placebo_passed=placebo)
    v = cf2.edit_verdict(verdict == "ACCEPT", 0.5)
    out = with_counterfactual(v, cf)
    assert out.verdict == discriminate(v, cf).verdict  # the field never decides differently from discriminate
    field = out.counterfactual
    if verdict != "ACCEPT" or not disc:
        assert field == {"flip": "not_run", "placebo": "not_run"} or verdict == "ACCEPT"
    if verdict == "ACCEPT":
        assert field == counterfactual_field(cf)
        assert (out.verdict == "UNDISCRIMINATED") == ("fail" in field.values() or field["flip"] == "not_run")
    json.dumps(out.to_dict(), allow_nan=False)
    none = with_counterfactual(v, None)
    assert none.counterfactual == {"flip": "not_run", "placebo": "not_run"}
    assert none.verdict == ("UNDISCRIMINATED" if verdict == "ACCEPT" else verdict)  # P1-1: no probe fails closed


def test_cf2b_shipping_domain_statement() -> None:
    assert shipping.FACTS == ("express", "weight_over", "remote", "member", "fragile", "bulk")
    assert len(shipping.ALL_CASES) == 64 and len({tuple(c.values()) for c in shipping.ALL_CASES}) == 64
    assert shipping.TASK_SEEDS == tuple(range(100, 140))
    for s in shipping.TASK_SEEDS:
        t = shipping.make_task(s)
        a, op, b = t.hidden.split()
        assert op in ("and", "or") and a in shipping.FACTS and b in shipping.FACTS and a != b
        assert len(set(t.visible)) == 8
        h, r = shipping.truth(t.hidden), shipping.truth(t.planted_rival)
        assert t.planted_rival != t.hidden and h != r
        assert all(h[i] == r[i] for i in t.visible)  # at least one rival fits every visible order
        assert 2 <= sum(h[i] for i in t.visible) <= 6
        assert t == shipping.make_task(s)  # seeded
        assert "surcharge" in shipping.prompt(t) and t.hidden not in shipping.prompt(t)


def test_cf2b_hidden_test_covers_all_64_orders() -> None:
    t = shipping.make_task(100)
    reply = f"```python\ndef applies(order):\n    return True\n```\nRULE: {t.hidden}\nRIVAL: {t.planted_rival}\n"
    row = cf2.process(t, reply, None, shipping)
    truth = [expr_fn(t.hidden)(c) for c in shipping.ALL_CASES]
    assert row["score"] == sum(truth) / 64


def test_cf2_dry_run_writes_schema_and_replays_clean(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    assert cf2.main(["--tasks", "3", "--dry-run", "--out", str(tmp_path)]) == 0
    doc = json.loads((tmp_path / "CF2.json").read_text())
    assert {"code_tree", "dirty", "statement_sha256"} <= set(doc) and doc["arm"] == "CF2" and doc["n"] == 9
    assert doc["statement_sha256"] == common.statement_sha256()
    rec = doc["config"]["replay"]
    assert rec["changed"] == 0 and rec["undetermined"] == 0 and rec["cf2a"]["equal"] == 120
    rows = cf2.read_rows(tmp_path / "logs" / "CF2" / "calls.jsonl")
    by_seed = {r["seed"]: r for r in rows if r["task_seed"] == 100}
    assert by_seed[0]["accepted"] == {"naive": True, "flip": True, "placebo_flip": True} and not by_seed[0]["wrong"]
    assert by_seed[1]["wrong"] and by_seed[1]["accepted"]["naive"]  # the planted rival fits the visible orders
    assert by_seed[2]["failed"].startswith("parse") and not any(by_seed[2]["accepted"].values())
    assert by_seed[1]["verdict_v02"] in ("ACCEPT", "UNDISCRIMINATED") and by_seed[1]["counterfactual"]
    assert set(doc["config"]["checks"]) == {"cf2a_all_equal", "cf2b_flip_below_naive_mcnemar",
                                            "cf2b_placebo_reduction_smaller"}


def test_cf2_replay_flags_changed_and_undetermined(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    assert cf2.main(["--tasks", "2", "--dry-run", "--out", str(tmp_path)]) == 0
    log = tmp_path / "logs" / "CF2" / "calls.jsonl"
    rows = cf2.read_rows(log)
    rows[0]["accepted"] = {k: not v for k, v in rows[0]["accepted"].items()}
    del rows[1]["task_seed"]
    log.write_text("".join(json.dumps(r) + "\n" for r in rows))
    b = cf2.replay_cf2b(log)
    assert b["changed"] == 1 and b["undetermined"] == 1 and b["equal"] == len(rows) - 2


def test_cf2_live_runs_under_quota_floor(monkeypatch: pytest.MonkeyPatch) -> None:
    # bench/STATEMENT.md quota floors cut R2-v2 run counts only; CF2 never aborts on quota
    monkeypatch.setattr(common, "require_clean", lambda: None)
    monkeypatch.setattr(cf2, "quota_left", lambda: {"acct1": 60, "acct2": 9})
    ran: list[int] = []
    monkeypatch.setattr(cf2, "_run", lambda args, argv, out: ran.append(1) or 0)
    assert cf2.main([]) == 0 and ran == [1]
