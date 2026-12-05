"""S0G8 arm: seeded smoke properties plus the committed full-run results bars."""

from __future__ import annotations

import json
from pathlib import Path

from bench import common, g8

ROOT = Path(__file__).resolve().parent.parent


def test_g8_one_run_is_seeded_and_rotation_only() -> None:
    """C230: the G8 simulation is seeded and the kill switch changes only at a stream rotation."""
    a = g8.one_run(g8.BAD_D, 3, g8.CELLS["bad"])
    b = g8.one_run(g8.BAD_D, 3, g8.CELLS["bad"])
    c = g8.one_run(g8.BAD_D, 4, g8.CELLS["bad"])
    assert a == b != c and a["s3"] is True


def test_g8_smoke_writes_v03_result(tmp_path: Path) -> None:
    assert g8.main(["--smoke", "5", "--out", str(tmp_path)]) in (0, 1)
    doc = json.loads((tmp_path / "S0G8.json").read_text(encoding="utf-8"))
    assert doc["arm"] == "S0G8" and doc["statement_sha256"] == common.statement_sha256(common.STATEMENT_V03)
    assert {"code_tree", "dirty", "git_commit"} <= set(doc)


def test_g8_committed_results_meet_preregistered_bars() -> None:
    """C230: the committed S0G8 result meets the bad-screen, honest-screen and no-mid-epoch bars."""
    doc = json.loads((ROOT / "results" / "S0G8.json").read_text(encoding="utf-8"))
    assert doc["statement_sha256"] == common.statement_sha256(common.STATEMENT_V03)
    assert doc["passed"] is True
    assert doc["metrics"]["bad.trip_within_100"]["value"] >= 0.80
    assert doc["metrics"]["honest.trip_by_500"]["value"] <= 0.05
    assert doc["metrics"]["s3.no_state_change_between_rotations"]["value"] == 1.0


def test_g8_s3_fails_when_record_outcome_folds_between_rotations(monkeypatch) -> None:
    """C230: S3 is not vacuous: a kill switch that folds each outcome as it is recorded fails it."""
    from ams_gate.prescreen import killswitch

    def eager(state_dir, accepted):
        killswitch_record(state_dir, accepted)
        killswitch.on_rotation(state_dir)

    killswitch_record = killswitch.record_outcome
    monkeypatch.setattr(g8, "record_outcome", eager)
    assert g8.one_run(g8.BAD_D, 3, g8.CELLS["bad"])["s3"] is False
