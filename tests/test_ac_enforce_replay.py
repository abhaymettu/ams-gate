"""R1: the frozen AC enforce lock records ship rule "failed"; user-facing enforce refuses it, and the bench-only replay
reproduces every recorded enforce prescreen decision on this tree."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ams_gate.prescreen import make_screen
from bench.ac.enforce import lock_kwargs, replay_recorded
from bench.ac.evidence import frozen_lock_sha

ROOT = Path(__file__).resolve().parents[1] / "results" / "logs" / "AC"
LOCK = ROOT / "prescreen.enforce.lock.json"
pytestmark = pytest.mark.skipif(not LOCK.is_file(), reason="recorded AC logs not present")


def lock() -> dict:
    return json.loads(LOCK.read_text(encoding="utf-8"))


def test_frozen_lock_records_failed_ship_rule_and_keeps_the_recorded_sha():
    doc = lock()
    assert doc["shadow_evidence"]["ship_rule"] == "failed"
    shas = {json.loads(p.read_text())["prescreen"]["lock_sha256"] for p in ROOT.glob("enforce/*/seed*/unit.json")}
    assert shas == {frozen_lock_sha(doc)}


def test_user_facing_enforce_refuses_the_failed_ship_lock(tmp_path):
    with pytest.raises(ValueError, match="ship rule passed"):
        make_screen("jev", mode="enforce", state_dir=tmp_path, allow_egress="typesafe", **lock_kwargs(lock()))


def test_replay_flag_refuses_a_lock_whose_ship_rule_is_not_failed(tmp_path):
    kw = lock_kwargs(lock())
    for rule in ("passed", "pending"):
        kw["shadow_evidence"] = {**kw["shadow_evidence"], "ship_rule": rule}
        with pytest.raises(ValueError, match="failed-ship replay"):
            make_screen("jev", mode="enforce", state_dir=tmp_path, _replay_failed_ship_lock=True, **kw)


def test_replay_reproduces_every_recorded_enforce_decision():
    got = replay_recorded(ROOT)
    assert got["replay_of_failed_ship_lock"] is True and got["ship_rule"] == "failed"
    assert got["screened_rows"] == 9
    assert got["reproduced"] == got["screened_rows"], [r for r in got["rows"] if r["differs"]]
