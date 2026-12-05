"""R1, R3: the frozen AC enforce lock is kept byte for byte and its failed ship decision sits beside it; user-facing
enforce refuses that lock, and the bench-only replay reproduces every recorded enforce prescreen decision on this
tree, stating that it runs the current lint rather than the lint the lock records."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from ams_gate.prescreen import make_screen
from ams_gate.prescreen.lint import LINT_VERSION
from ams_gate.prescreen.lock import SHIP_DECISION_FILE, lock_sha256
from bench.ac.enforce import lock_kwargs, replay_recorded, screen_factory

ROOT = Path(__file__).resolve().parents[1] / "results" / "logs" / "AC"
LOCK = ROOT / "prescreen.enforce.lock.json"
pytestmark = pytest.mark.skipif(not LOCK.is_file(), reason="recorded AC logs not present")
# the bytes frozen at f2e4d71, before any enforce run
FROZEN_LOCK_FILE_SHA = "b8fb7c6773a9a4483896bf274140d7abdca782d04ce9e946fc4c4d78e1f91da6"


def lock() -> dict:
    return json.loads(LOCK.read_text(encoding="utf-8"))


def test_frozen_lock_is_byte_identical_and_every_enforce_run_names_its_sha():
    assert hashlib.sha256(LOCK.read_bytes()).hexdigest() == FROZEN_LOCK_FILE_SHA
    assert "ship_rule" not in lock()["shadow_evidence"]
    shas = {json.loads(p.read_text())["prescreen"]["lock_sha256"] for p in ROOT.glob("enforce/*/seed*/unit.json")}
    assert shas == {lock_sha256(lock())}


def test_ship_decision_beside_the_lock_records_failed_for_its_sha():
    doc = json.loads((ROOT / SHIP_DECISION_FILE).read_text(encoding="utf-8"))
    assert doc["lock_sha256"] == lock_sha256(lock()) and doc["ship_rule"] == "failed"


def test_user_facing_enforce_refuses_the_failed_ship_lock(tmp_path):
    (tmp_path / SHIP_DECISION_FILE).write_bytes((ROOT / SHIP_DECISION_FILE).read_bytes())
    with pytest.raises(ValueError, match="ship rule passed"):
        make_screen("jev", mode="enforce", state_dir=tmp_path, allow_egress="typesafe", **lock_kwargs(lock()))


def test_reconstruction_refuses_a_lock_recorded_under_another_lint():
    if lock()["lint_version"] == LINT_VERSION:
        pytest.skip("the lock's lint is this tree's lint")
    with pytest.raises(ValueError, match="cannot reconstruct"):
        screen_factory(lock())


def test_replay_refuses_without_a_failed_ship_decision_for_the_lock(tmp_path):
    (tmp_path / "prescreen.enforce.lock.json").write_bytes(LOCK.read_bytes())
    with pytest.raises(ValueError, match="ship decision failed"):
        replay_recorded(tmp_path)
    (tmp_path / SHIP_DECISION_FILE).write_text(json.dumps({"lock_sha256": lock_sha256(lock()), "ship_rule": "passed"}))
    with pytest.raises(ValueError, match="ship decision failed"):
        replay_recorded(tmp_path)


def test_replay_reproduces_every_recorded_enforce_decision_with_the_current_lint():
    got = replay_recorded(ROOT)
    assert got["replay_of_failed_ship_lock"] is True and got["ship_rule"] == "failed"
    assert got["lint_version_recorded"] == lock()["lint_version"] and got["lint_version_replayed"] == LINT_VERSION
    assert got["lint_reconstructed"] is (lock()["lint_version"] == LINT_VERSION)
    assert got["screened_rows"] == 9
    assert got["reproduced"] == got["screened_rows"], [r for r in got["rows"] if r["differs"]]
