"""results/AC.json summary over labelled shadow units (bench/STATEMENT-V03.md names results/AC.json)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from bench.ac.__main__ import summarize
from bench.ac.loop import statement_v03_sha256


def unit(root: Path, task: str, seed: int, gain: float, props: list[tuple[bool, bool, int]], ps: list[float],
         sha: str | None = None) -> None:
    d = root / task / f"run{seed}"
    d.mkdir(parents=True)
    rows = [{"gated": g, "accepted": a, "parse_fail": False, "calls": c} for g, a, c in props]
    (d / "proposals.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (d / "labels.jsonl").write_text("".join(json.dumps({"p": p}) + "\n" for p in ps))
    (d / "heldout.json").write_text(json.dumps({"heldout_gain": gain}))
    (d / "unit.json").write_text(json.dumps({"task": task, "run_seed": seed,
                                             "statement_sha256": sha or statement_v03_sha256()}))


def test_summary_counts_traffic_good_labels_and_heldout_gain(tmp_path: Path) -> None:
    unit(tmp_path, "title_case", 1, 0.2, [(True, True, 30), (True, False, 12), (False, False, 0)], [0.01, 0.3, 0.9])
    unit(tmp_path, "wrap_text", 1, 0.4, [(True, False, 20)], [0.04])
    got = summarize(tmp_path)
    m = got["metrics"]
    assert got["n"] == 4 and len(got["units"]) == 2
    assert m["AC.gated"]["value"] == 3 and m["AC.accepts"]["value"] == 1 and m["AC.gate_calls"]["value"] == 62
    assert m["AC.good"]["value"] == 2 and m["AC.good_rate"]["value"] == pytest.approx(0.5)
    assert m["AC.heldout_gain_mean"]["value"] == pytest.approx(0.3)
    assert m["AC.heldout_gain_mean"]["ci_low"] < 0.3 < m["AC.heldout_gain_mean"]["ci_high"]


def test_summary_refuses_units_from_another_statement(tmp_path: Path) -> None:
    unit(tmp_path, "title_case", 1, 0.2, [(True, True, 30)], [0.01], sha="0" * 64)
    with pytest.raises(ValueError, match="another statement"):
        summarize(tmp_path)
    with pytest.raises(ValueError, match="no completed AC units"):
        summarize(tmp_path / "empty")
