"""Composition tests for S4: gate, prior_from, plan, and `ams-gate run`/`plan` CLI."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

import ams_gate
from ams_gate import gate, plan, prior_from
from ams_gate.cli import RUN_EXIT
from ams_gate.contracts import STOP_REASONS, VERDICTS, EvalRecord, Plan, VarianceComponents, Verdict

GOLDEN_DIR = Path(ams_gate.__file__).resolve().parent / "golden"
GOLDEN_FILES = sorted(GOLDEN_DIR.glob("*.json"))


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-m", "ams_gate.cli", *args], capture_output=True, text=True, check=False)


def _write_jsonl(path: Path, records: list[dict]) -> Path:
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")
    return path


def _assert_dicts_agree(a: dict, b: dict) -> None:
    assert set(a.keys()) == set(b.keys())
    for k, va in a.items():
        vb = b[k]
        if isinstance(va, dict) and isinstance(vb, dict):
            _assert_dicts_agree(va, vb)
        elif isinstance(va, float):
            assert vb == pytest.approx(va, rel=1e-6, abs=1e-9), f"mismatch on {k}"
        else:
            assert vb == va, f"mismatch on {k}"


def _make_pilot_records() -> list[EvalRecord]:
    rng = np.random.default_rng(12345)
    candidates = ["cand_a", "cand_b", "cand_c"]
    cand_eff = {"cand_a": 0.0, "cand_b": 0.25, "cand_c": -0.15}
    case_eff = rng.normal(0.0, 0.2, size=8)
    recs: list[EvalRecord] = []
    for ci in range(8):
        for si in range(3):
            sc_eff = float(rng.normal(0.0, 0.05))
            for cand in candidates:
                score = cand_eff[cand] + float(case_eff[ci]) + sc_eff + float(rng.normal(0.0, 0.08))
                recs.append(EvalRecord(cand, f"c{ci:02d}", si, "pilot", score))
    return recs


@pytest.mark.parametrize("golden_path", GOLDEN_FILES, ids=[p.stem for p in GOLDEN_FILES])
def test_golden_vectors_api_and_cli_agree(golden_path: Path, tmp_path: Path) -> None:
    vec = json.loads(golden_path.read_text(encoding="utf-8"))
    if vec.get("kind") == "prescreen_lint":
        pytest.skip("lint vectors are covered by the prescreen selftest")
    records = [EvalRecord.from_dict(r) for r in vec["records"]]
    parent = vec.get("parent", "parent")
    child = vec.get("child", "child")
    cfg = dict(vec["config"])

    v = gate(records=records, parent=parent, child=child, **cfg)
    assert isinstance(v, Verdict)
    assert v.verdict in VERDICTS and v.verdict in vec["expect"]
    assert v.stop_reason in STOP_REASONS
    assert v.evals == 0
    assert 0.0 <= v.reliability <= 1.0
    assert v.reliability_source == "self"
    assert v.ci_low <= v.paired_gain <= v.ci_high
    assert set(v.fresh_seeds).isdisjoint(set(v.selection_seeds))
    assert v.shrunk_gain == pytest.approx(v.reliability * v.paired_gain, abs=1e-9)

    vd = v.to_dict()
    for field_name, expected in vec.get("expect_fields", {}).items():
        if isinstance(expected, float):
            assert vd[field_name] == pytest.approx(expected, rel=1e-3, abs=1e-6)
        else:
            assert vd[field_name] == expected

    jsonl = _write_jsonl(tmp_path / f"{golden_path.stem}.jsonl", vec["records"])
    cli_args = ["run", "--mode", "sequential", "--records", str(jsonl), "--parent", parent, "--child", child]
    for k, val in cfg.items():
        cli_args.extend([f"--{k.replace('_', '-')}", str(val)])
    proc = _run_cli(*cli_args)
    assert proc.returncode == RUN_EXIT[v.verdict], proc.stderr
    _assert_dicts_agree(vd, json.loads(proc.stdout))


def test_selection_records_never_change_decision_fields() -> None:
    rng = np.random.default_rng(7)
    confirm = []
    for i in range(60):
        base = float(rng.normal(0.5, 0.1))
        confirm.append(EvalRecord("parent", f"c{i}", 100, "confirm", base))
        confirm.append(EvalRecord("child", f"c{i}", 100, "confirm", base + 0.02 + float(rng.normal(0.0, 0.08))))
    selection = [
        EvalRecord(c, f"c{i}", 0, "selection", 0.1 if c == "parent" else 0.9)
        for i in range(20)
        for c in ("parent", "child")
    ]
    v_no_sel = gate(records=confirm, mode="fixed", max_pairs=60, min_pairs=20)
    v_with_sel = gate(records=selection + confirm, mode="fixed", max_pairs=60, min_pairs=20)
    v_kw_sel = gate(records=confirm, selection=selection, mode="fixed", max_pairs=60, min_pairs=20)

    decision_keys = (
        "verdict", "n", "paired_gain", "se", "ci_low", "ci_high",
        "reliability", "reliability_source", "shrunk_gain", "stop_reason", "fresh_seeds",
    )
    for other in (v_with_sel, v_kw_sel):
        for k in decision_keys:
            assert other.to_dict()[k] == v_no_sel.to_dict()[k]
        assert other.selection_gain == pytest.approx(0.8, abs=1e-9)
        assert other.selection_seeds == [0]
    assert v_no_sel.selection_gain is None


def test_live_mode_planted_effects_and_eval_cmd(tmp_path: Path) -> None:
    cases = [f"case_{i:02d}" for i in range(60)]
    selection = [EvalRecord("parent", "case_00", 5, "selection", 0.2), EvalRecord("child", "case_00", 5, "selection", 0.9)]
    calls: list[tuple[str, str, int]] = []

    def eval_effect(delta: float):
        def _fn(cand: str, case: str, seed: int) -> float:
            calls.append((cand, case, seed))
            idx = int(case.split("_")[1])
            noise = 0.05 if (idx + seed) % 2 == 0 else -0.05
            spread = 0.02 if idx % 2 == 0 else -0.02
            return 0.5 + noise + ((delta + spread) if cand == "child" else 0.0)
        return _fn

    v_pos = gate(evaluate=eval_effect(0.4), cases=cases, selection=selection, max_pairs=60, min_pairs=20, batch=10, mode="sequential")
    assert v_pos.verdict == "ACCEPT" and v_pos.stop_reason == "lcb_above_min_gain"
    assert v_pos.evals == 2 * v_pos.n and all(s > 5 for s in v_pos.fresh_seeds)
    for i in range(v_pos.n):
        assert calls[2 * i][0] == "parent" and calls[2 * i + 1][0] == "child"
        assert calls[2 * i][1:] == calls[2 * i + 1][1:]

    v_neg = gate(evaluate=eval_effect(-0.4), cases=cases, max_pairs=60, min_pairs=20, batch=10, mode="sequential")
    assert v_neg.verdict == "REJECT" and v_neg.stop_reason == "ucb_below_min_gain"

    v_null = gate(evaluate=eval_effect(0.0), cases=cases, max_pairs=60, min_pairs=20, batch=10, mode="sequential")
    assert v_null.verdict != "ACCEPT"

    script = tmp_path / "eval_score.py"
    script.write_text(
        "import sys; c, k, s = sys.argv[1], int(sys.argv[2].split('_')[1]), int(sys.argv[3]); "
        "print(0.5 + (0.05 if (k + s) % 2 == 0 else -0.05) + ((0.42 if k % 2 == 0 else 0.38) if c == 'child' else 0.0))\n",
        encoding="utf-8",
    )
    cases_file = tmp_path / "cases.txt"
    cases_file.write_text("\n".join(cases[:30]) + "\n", encoding="utf-8")
    proc = _run_cli(
        "run", "--mode", "sequential", "--eval-cmd", f"{sys.executable} {script} {{candidate}} {{case}} {{seed}}",
        "--cases", str(cases_file), "--mode", "fixed", "--max-pairs", "30", "--min-pairs", "20",
    )
    assert proc.returncode == RUN_EXIT["ACCEPT"], proc.stderr
    assert json.loads(proc.stdout)["verdict"] == "ACCEPT"


def test_gate_validation_errors() -> None:
    fn = lambda cand, case, seed: 0.5
    sel = [EvalRecord("parent", "c0", 1, "selection", 0.2), EvalRecord("child", "c0", 1, "selection", 0.6)]
    conf = [EvalRecord(c, f"c{i}", 10, "confirm", 0.5) for i in range(25) for c in ("parent", "child")]
    with pytest.raises(ValueError):
        gate(cases=["c0"], mode="sequential")
    with pytest.raises(ValueError):
        gate(evaluate=fn, cases=["c0"], records=conf, mode="sequential")
    with pytest.raises(ValueError):
        gate(evaluate=fn, cases=[f"c{i}" for i in range(25)], seeds=[1, 2], selection=sel, mode="sequential")
    overlap = sel + [EvalRecord("parent", "c0", 1, "confirm", 0.2), EvalRecord("child", "c0", 1, "confirm", 0.6)]
    with pytest.raises(ValueError):
        gate(records=overlap + conf, min_pairs=20, mode="sequential")
    for bad_alpha in (0.0, -0.1, 0.5, 0.8):
        with pytest.raises(ValueError):
            gate(records=conf, alpha=bad_alpha, min_pairs=20, max_pairs=25, mode="sequential")
    with pytest.raises(ValueError):
        gate(records=conf, min_pairs=30, max_pairs=20, mode="sequential")
    with pytest.raises(ValueError):
        gate(records=conf[:10], min_pairs=20, max_pairs=25, mode="sequential")


def test_prior_plan_shrinkage_identity_and_plan_cli(tmp_path: Path) -> None:
    mu0_const, tau2_const = prior_from([0.2, 0.2, 0.2, 0.2], [0.05, 0.05, 0.05, 0.05])
    assert mu0_const == pytest.approx(0.2) and tau2_const == 0.0
    mu0, tau2 = prior_from([0.0, 0.4, 0.2, 0.6], [0.02, 0.02, 0.02, 0.02])
    assert mu0 == pytest.approx(0.3) and tau2 > 0.0

    pilot = _make_pilot_records()
    pl = plan(pilot, min_effect=0.1, alpha=0.05, power=0.8)
    assert isinstance(pl, Plan) and isinstance(pl.components, VarianceComponents)
    assert pl.n_candidates == 3 and pl.n_cases_pilot == 8 and pl.n_seeds_pilot == 3
    assert min(pl.components.p, pl.components.c, pl.components.s_c, pl.components.pc, pl.components.ps_c_e) >= 0.0
    assert pl.n_seeds in (1, 2, 3, 5) and pl.max_pairs == pl.n_cases * pl.n_seeds
    assert 0.0 <= pl.g_coefficient <= 1.0 and not hasattr(pl, "predicted_sequential_pairs")
    expected_se = math.sqrt(2.0 * (pl.components.pc / pl.n_cases + pl.components.ps_c_e / (pl.n_cases * pl.n_seeds)))
    assert pl.expected_se == pytest.approx(expected_se, rel=1e-6, abs=1e-9)

    with pytest.raises(ValueError):
        plan(pilot[:-1], min_effect=0.1)
    with pytest.raises(ValueError):
        plan([r for r in pilot if r.candidate == "cand_a"], min_effect=0.1)

    pilot_path = _write_jsonl(tmp_path / "pilot.jsonl", [r.__dict__ for r in pilot])
    proc = _run_cli("plan", "--pilot", str(pilot_path), "--min-effect", "0.1", "--alpha", "0.05", "--power", "0.8")
    assert proc.returncode == 0, proc.stderr
    _assert_dicts_agree(pl.to_dict(), json.loads(proc.stdout))

    rng = np.random.default_rng(99)
    recs = []
    for i in range(40):
        b = float(rng.normal(0.5, 0.1))
        recs.append(EvalRecord("parent", f"c{i}", 10, "confirm", b))
        recs.append(EvalRecord("child", f"c{i}", 10, "confirm", b + 0.1 + float(rng.normal(0.0, 0.05))))

    v_self = gate(records=recs, mode="fixed", max_pairs=40, min_pairs=20)
    v_prior = gate(records=recs, mode="fixed", max_pairs=40, min_pairs=20, prior=(mu0, tau2))
    v_plan = gate(records=recs, mode="fixed", max_pairs=40, min_pairs=20, plan=pl)

    for v, src, m0, t2 in (
        (v_self, "self", 0.0, max(0.0, v_self.paired_gain**2 - v_self.se**2)),
        (v_prior, "prior", mu0, tau2),
        (v_plan, "plan", 0.0, 2.0 * pl.components.p),
    ):
        assert v.reliability_source == src and 0.0 <= v.reliability <= 1.0
        rel = 1.0 if (t2 == 0.0 and v.se == 0.0) else t2 / (t2 + v.se**2)
        assert v.reliability == pytest.approx(rel, abs=1e-9)
        assert v.shrunk_gain == pytest.approx(m0 + v.reliability * (v.paired_gain - m0), abs=1e-9)
        assert (v.verdict, v.ci_low, v.ci_high) == (v_self.verdict, v_self.ci_low, v_self.ci_high)
