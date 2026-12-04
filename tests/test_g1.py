"""G1 smoke shape, fixed-seed negative controls, the prescreen= path and the v0.3 result hash."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from bench import common, g1


def by_key(rows):
    return {(r["cell"], r["screen"]): r for r in rows}


def test_g1_tiny_smoke_table_shape() -> None:
    r = g1.run(40, cells=("B1", "U1"), screens=("P0", "V1"), n_workers=1)
    rows = by_key(r["rows"])
    assert set(rows) == {("B1", "P0"), ("B1", "V1"), ("U1", "P0")}
    for row in rows.values():
        assert row["gated"] == 40
        assert row["candidates"] >= row["gated"]
        assert 0.0 <= row["drop_rate"] <= 1.0
        assert 0.0 <= row["false_accept"] <= 1.0
        assert row["ci_low"] is not None and row["ci_high"] is not None
    table = g1.format_table(r["rows"])
    lines = table.splitlines()
    assert lines[0].startswith("cell  screen  candidates") and len(lines) == len(r["rows"]) + 2
    assert "B1" in table and "V1" in table


def test_g1_v1_fixed_seed_well_above_p0_at_2000_gated() -> None:
    r = g1.run(2000, cells=("B1",), screens=("P0", "V1"), n_workers=1)
    rows = by_key(r["rows"])
    p0 = rows[("B1", "P0")]["false_accept"]
    v1 = rows[("B1", "V1")]["false_accept"]
    assert rows[("B1", "V1")]["drop_rate"] > 0.4
    assert v1 > g1.BAR
    assert v1 >= p0 + 0.02
    assert r["checks"]["negative_control.v1_b1_exceeds_bar"] is True


def test_cache_cell_screens_reach_gate_through_prescreen_counting_wrapper() -> None:
    calls = []

    def wrap(screen):
        def counted(inp):
            calls.append(inp)
            return screen(inp)

        return counted

    r = g1.run(4, cells=("L1", "L2", "M1"), screens=("P0",), n_workers=1, screen_wrapper=wrap)
    candidates = sum(row["candidates"] for row in r["rows"])
    assert len(calls) == candidates
    assert all(len(inp.selection) == 6 for inp in calls)
    assert all(inp.candidate_text != inp.parent_text for inp in calls)
    assert all(row["gated"] >= 4 for row in r["rows"])


def test_g1_result_writer_hashes_the_v03_statement(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(common, "RESULTS", tmp_path)
    path = common.write_result("S0G1", config={}, seeds=[g1.SEED], n=1,
                               metrics={"m": common.metric(0.0, n=1)}, pass_bar="bar", passed=True,
                               statement=common.STATEMENT_V03, allow_dirty=True)
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    want = hashlib.sha256(common.STATEMENT_V03.read_bytes()).hexdigest()
    assert doc["statement_sha256"] == want
    assert common.expected_statement_sha(doc) == want
    assert isinstance(doc["dirty"], bool) and "code_tree" in doc
