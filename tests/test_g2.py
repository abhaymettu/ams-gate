"""G2 arm runner (STATEMENT G2): seeded, smoke-sized end to end; the full arm runs on the exit tree."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from ams_gate.stats import gtheory as gt
from ams_gate.stats.core import clustered_se
from bench import common, g2


def test_g2_pilots_are_seeded_and_cover_every_component() -> None:
    assert g2.d1_pilot(3) == g2.d1_pilot(3) != g2.d1_pilot(4)
    assert set(g2.d2_pilot(0)) == set(gt.PXJXSC.facet_sets()) == set(g2.D2)
    r = g2.d3_pilot(0)
    assert set(r["raw"]) == set(g2.D3) and r["cost"] <= r["prop_cost"] and r["planned_se"] <= g2.TARGET_SE


def test_g2_p4_se_is_the_v01_fixed_mode_clustered_se() -> None:
    k = g2.P4_SHIFTS["true"]
    rng = np.random.default_rng([g2.SEED, g2.CELL["true"], 5])
    d = (rng.normal(0.0, np.sqrt(2 * k * g2.D1["pc"]), (g2.P4_CASES, 1))
         + rng.normal(0.0, np.sqrt(2 * k * g2.D1["ps:c,e"]), (g2.P4_CASES, g2.P4_SEEDS)))
    want = clustered_se(d.ravel(), np.repeat(np.arange(g2.P4_CASES), g2.P4_SEEDS))
    assert g2.gate_se("true", 5) == pytest.approx(want, rel=1e-12)


def test_g2_smoke_writes_v02_result(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    assert g2.main(["--smoke", "8", "--out", str(tmp_path)]) == 0
    doc = json.loads((tmp_path / "G2.json").read_text())
    assert doc["arm"] == "G2" and doc["seeds"] == [304] and {"code_tree", "dirty"} <= set(doc)
    assert doc["statement_sha256"] == common.statement_sha256() and doc["config"]["smoke"] is True
    checks = doc["config"]["checks"]
    assert {"P2.median_in_0.90_1.10", "P3.share_ge_0.95", "P3.median_strictly_lower", "P4.true_le_0.05",
            "P4.x2.0_ge_0.90"} <= set(checks)
    assert sum(k.startswith("P1.") for k in checks) == len(g2.D1) + len(g2.D2) + 4 * len(g2.D1)
    assert doc["passed"] == all(checks.values())
