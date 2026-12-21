"""Real committed simulation receipts must name the code tree at HEAD."""

from __future__ import annotations

import json
from pathlib import Path

from ams_gate import parity
from bench import common
from bench.parity import check_passall

ROOT = Path(__file__).resolve().parents[1]


def test_c141_committed_simulation_results_match_head_code_tree() -> None:
    current = parity.code_tree(ROOT)
    mismatches: dict[str, dict[str, object]] = {}
    for arm in (*common.SIM_ARMS_V02, *common.SIM_ARMS_V03):
        doc = json.loads((ROOT / "results" / f"{arm}.json").read_text(encoding="utf-8"))
        if doc.get("dirty") is not False or doc.get("code_tree") != current:
            mismatches[arm] = {"dirty": doc.get("dirty"), "code_tree": doc.get("code_tree")}
    assert mismatches == {}, {"current_tree": current, "mismatches": mismatches}


def test_c221_committed_g0_passall_receipt_matches_head_code_tree() -> None:
    current = parity.code_tree(ROOT)
    record_path = ROOT / "results" / "logs" / "G0" / "passall.json"
    record = json.loads(record_path.read_text(encoding="utf-8")) if record_path.is_file() else None
    assert check_passall(record, current_tree=current) == []
