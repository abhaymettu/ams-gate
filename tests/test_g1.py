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
    """C223: the V1 peek control exceeds the 0.05436 bar on B1."""
    r = g1.run(2000, cells=("B1",), screens=("P0", "V1"), n_workers=1)
    rows = by_key(r["rows"])
    p0 = rows[("B1", "P0")]["false_accept"]
    v1 = rows[("B1", "V1")]["false_accept"]
    assert rows[("B1", "V1")]["drop_rate"] > 0.4
    assert v1 > g1.BAR
    assert v1 >= p0 + 0.02
    assert r["checks"]["negative_control.v1_b1_exceeds_bar"] is True


def test_cache_cell_screens_reach_gate_through_prescreen_counting_wrapper() -> None:
    """C222, C223: screens reach the gate through prescreen= on the cache cells."""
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


def test_m1_runs_with_the_kill_switch_live() -> None:
    """C222: the gate_many cell M1 runs with the kill switch live and the arm checks that it folds."""
    r = g1.run(150, cells=("M1",), screens=("P2",), n_workers=1)
    ks = r["rows"][0]["killswitch"]
    assert ks["audited"] > 0 and ks["folded"] > 0 and ks["rotations"] > 0
    assert ks["tripped"] is False  # a null world gives Stage-1 ACCEPT far below eps_drop
    assert r["checks"]["m1.killswitch_exercised"] is True
    fw = r["rows"][0]["familywise"]
    assert 0 < fw["gated"] <= r["rows"][0]["gated"] and fw["any_accept"] <= fw["gated"]
    assert "M1.P2.familywise_false_accept_le_bar" in r["checks"]


def test_m1_audit_wrapper_turns_some_drops_into_audited_passes_and_a_trip_passes_all(tmp_path) -> None:
    from ams_gate.prescreen.killswitch import ensure_state, initial_state, save_state

    drop = g1.make_screen("P2", candidate_id="x", parent="p", child="c")
    inp = g1.screen_input("p", "c", ())
    assert drop(inp).action == "DROP"
    ensure_state(tmp_path, g1.M1_EPS_DROP)
    outs = [g1.m1_audited(drop, str(tmp_path), f"M1-0-{j}")(inp) for j in range(64)]
    audited = [o for o in outs if o.audited]
    assert all(o.action == "PASS" for o in audited) and all(o.action == "DROP" for o in outs if not o.audited)
    assert 16 <= len(audited) <= 48
    state = initial_state(g1.M1_EPS_DROP)
    state["tripped"] = True
    save_state(tmp_path, state)
    out = g1.m1_audited(drop, str(tmp_path), "M1-0-1")(inp)
    assert out.action == "PASS" and out.status == "disabled:shadow_revert"


def test_v3_reports_both_panel_sizes_and_checks_only_the_twenty_parent_panel() -> None:
    """C223: the multi-parent cache-leak screen is checked on L1 or L2."""
    assert g1.V3_PANELS == {"V3": 20, "V3x4": 4}
    assert "V3x4" in g1.screens_for_cell("L1") and "V3x4" not in g1.screens_for_cell("L2")
    rows = [{"cell": "L1", "screen": "V3", "false_accept": 0.01}, {"cell": "L1", "screen": "V3x4", "false_accept": 0.9}]
    checks: dict = {}
    g1.negative_control_checks(rows, checks)
    assert checks["negative_control.v3_l1_or_l2_exceeds_bar"] is False


def test_g1_covers_the_listed_cells_and_screens_at_ten_thousand_gated_cases() -> None:
    """C222, C223: B1 B2 B3 F1 C1 U1 L1 to L3 and the M1 gate_many cell; screens P1 to P3; 10,000 gated cases."""
    assert g1.CELLS == ("B1", "B2", "B3", "F1", "C1", "U1", "L1", "L2", "L3", "M1")
    assert g1.GATED == 10_000 and g1.BAR == 0.05436
    for cell in g1.CELLS:
        assert {"P1", "P2", "P3"} <= set(g1.screens_for_cell(cell))
    assert "V1" in g1.screens_for_cell("B1") and "V2" in g1.screens_for_cell("L1")
    assert "V3" in g1.screens_for_cell("L1") and "V3" in g1.screens_for_cell("L2")
