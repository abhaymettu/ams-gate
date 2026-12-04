"""Invariants I1 to I6 (KERNEL/INVARIANTS.md). Owner: lead. Red until the packet that satisfies each one lands."""

from __future__ import annotations

import importlib
import importlib.util
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from ams_gate.contracts import STOP_REASONS, VERDICTS, EvalRecord, Verdict

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "ams_gate" / "golden"
NAMES = ["null_edit", "plus3se_fixed", "plus4se_seq", "selection_only"]


def load(name: str):
    doc = json.loads((GOLDEN / f"{name}.json").read_text())
    return doc, [EvalRecord.from_dict(r) for r in doc["records"]]


def run_golden(name: str, records=None) -> Verdict:
    from ams_gate import gate

    doc, recs = load(name)
    return gate(records=recs if records is None else records, parent=doc["parent"], child=doc["child"], **doc["config"])


@pytest.mark.parametrize("name", NAMES)
def test_golden_vectors(name):
    doc, _ = load(name)
    v = run_golden(name)
    assert v.verdict in doc["expect"], (name, v)
    for key, want in doc["expect_fields"].items():
        got = getattr(v, key)
        assert got == pytest.approx(want, abs=1e-9) if isinstance(want, float) else got == want, (key, got, want)


def test_i1_selection_never_decides():
    doc, recs = load("selection_only")
    with_sel = run_golden("selection_only")
    without = run_golden("selection_only", [r for r in recs if r.split != "selection"])
    assert with_sel.verdict == "REJECT"
    for f in ("verdict", "n", "paired_gain", "se", "ci_low", "ci_high", "stop_reason", "fresh_seeds"):
        assert getattr(with_sel, f) == getattr(without, f), f
    clash = [EvalRecord(r.candidate, r.case, r.seed, "selection", r.score) for r in recs if r.split == "confirm"][:2]
    from ams_gate import gate

    with pytest.raises(ValueError):
        gate(records=recs + clash, parent="parent", child="child", **doc["config"])


def test_i2_fresh_seeds_disjoint_and_recorded():
    from ams_gate import gate

    sel = [EvalRecord(c, f"q{i}", s, "selection", 0.5) for c in ("parent", "child") for i in range(5) for s in (0, 1, 2)]
    seen: list[int] = []

    def evaluate(candidate, case, seed):
        seen.append(seed)
        return 0.5 + (0.3 if candidate == "child" else 0.0)

    v = gate(evaluate, cases=[f"q{i}" for i in range(5)], selection=sel, max_pairs=40, min_pairs=20, mode="sequential")
    assert v.fresh_seeds and set(v.fresh_seeds).isdisjoint({0, 1, 2})
    assert set(seen) == set(v.fresh_seeds)
    assert sorted(v.selection_seeds) == [0, 1, 2]
    assert v.evals == len(seen) == 2 * v.n
    with pytest.raises(ValueError):
        gate(evaluate, cases=["q0"], seeds=[2, 3], selection=sel, mode="sequential")


@pytest.mark.parametrize("name", NAMES)
def test_i3_verdict_carries_every_field(name):
    v = run_golden(name)
    assert v.verdict in VERDICTS and v.stop_reason in STOP_REASONS
    for f in ("n", "paired_gain", "se", "reliability", "shrunk_gain"):
        assert math.isfinite(getattr(v, f)), f
    assert 0.0 <= v.reliability <= 1.0
    assert v.reliability_source == "self"
    assert v.shrunk_gain == pytest.approx(v.reliability * v.paired_gain, abs=1e-12)
    assert set(json.loads(v.to_json())) >= {"n", "paired_gain", "se", "reliability", "shrunk_gain", "stop_reason"}


@pytest.mark.parametrize("mode", ["sequential", "fixed"])
@pytest.mark.parametrize("kind", ["normal", "bernoulli"])
def test_i4_null_false_accept_within_alpha(mode, kind):
    from ams_gate import gate

    alpha, sims = 0.05, 2000
    rng = np.random.default_rng(20261202 + (mode == "fixed") * 7 + (kind == "bernoulli") * 13)
    accepts = 0
    for _ in range(sims):
        cache: dict[tuple[str, int], float] = {}

        def evaluate(candidate, case, seed, _c=cache):
            key = (case, seed)
            base = _c.setdefault(key, float(rng.normal()) if kind == "normal" else 0.5)
            if kind == "normal":
                return base + float(rng.normal())
            return float(rng.random() < base)

        v = gate(evaluate, cases=[f"q{i}" for i in range(200)], mode=mode, alpha=alpha, max_pairs=200)
        accepts += v.verdict == "ACCEPT"
    rate = accepts / sims
    assert rate <= alpha + 3 * math.sqrt(alpha * (1 - alpha) / sims), rate


@pytest.mark.parametrize("host", ["gepa", "harness2"])
def test_i5_integrations_change_only_accept_step(host):
    mod = importlib.import_module(f"ams_gate.integrations.{host}")
    for name in mod.UPSTREAM_MODULES:
        if importlib.util.find_spec(name.split(".")[0]) is None:
            if os.environ.get("AMS_GATE_REQUIRE_HOSTS"):
                pytest.fail(f"{name} not installed and AMS_GATE_REQUIRE_HOSTS is set")
            pytest.skip(f"{name} not installed")

    def snapshot():
        snap = {}
        for name in mod.UPSTREAM_MODULES:
            m = importlib.import_module(name)
            for attr, obj in vars(m).items():
                snap[f"{name}.{attr}"] = id(obj)
                if isinstance(obj, type) and obj.__module__ == name:
                    for a, o in vars(obj).items():
                        snap[f"{name}.{attr}.{a}"] = id(o)
        return snap

    before = snapshot()
    mod.patch()
    try:
        after = snapshot()
        changed = {k for k in before.keys() | after.keys() if before.get(k) != after.get(k)}
        assert changed == {mod.ACCEPT_STEP}, changed
    finally:
        mod.unpatch()
    assert snapshot() == before


def test_i6_readme_numbers_from_results():
    cmd = [sys.executable, "-m", "report.render", "--check"]
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stdout + r.stderr


def test_i6_figures_from_results():
    cmd = [sys.executable, "-m", "report.figures", "--check"]
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.parametrize("kind", ["bernoulli", "uniform"])
def test_i4_betting_null_false_accept_within_alpha(kind):
    if importlib.util.find_spec("ams_gate.stats.betting") is None:
        pytest.skip("betting mode lands with P6")
    from ams_gate import gate

    alpha, sims = 0.05, 1000
    rng = np.random.default_rng(20261202 + 29 + (kind == "uniform") * 31)
    accepts = 0
    for _ in range(sims):
        cache: dict[tuple[str, int], float] = {}

        def evaluate(candidate, case, seed, _c=cache):
            p = _c.setdefault((case, seed), float(rng.random()))
            return float(rng.random() < p) if kind == "bernoulli" else float(rng.uniform(0, 2 * p) / 2)

        v = gate(evaluate, cases=[f"q{i}" for i in range(200)], mode="betting", bounds=(0.0, 1.0),
                 alpha=alpha, max_pairs=200)
        accepts += v.verdict == "ACCEPT"
    rate = accepts / sims
    assert rate <= alpha + 3 * math.sqrt(alpha * (1 - alpha) / sims), rate


@pytest.mark.parametrize("design", ["iid_pool_zero_average", "fixed_order_strong_null"])
def test_c90_betting_heterogeneous_null_false_accept_within_alpha(design):
    """C90: betting mode keeps false ACCEPT at most alpha for i.i.d. draws from a pool with zero case-average gain,
    and for any visit order under the strong null (no case has a positive true gain)."""
    from ams_gate import gate

    alpha, sims, pool = 0.05, 1000, 40
    rng = np.random.default_rng(20261202 + 90 + (design == "fixed_order_strong_null") * 7)
    base = rng.uniform(0.2, 0.8, pool)
    if design == "iid_pool_zero_average":
        gain = np.where(np.arange(pool) % 2 == 0, 0.15, -0.15)  # case-average gain exactly 0
    else:
        gain = np.where(np.arange(pool) < pool // 2, 0.0, -0.15)  # zero-gain cases first, then worse cases
    accepts = 0
    for _ in range(sims):
        if design == "iid_pool_zero_average":
            draws = rng.integers(0, pool, 200)
            cases = [f"d{k}:c{j}" for k, j in enumerate(draws)]
        else:
            cases = [f"d{k}:c{k % pool}" for k in range(200)]

        def evaluate(candidate, case, seed):
            j = int(case.split(":c")[1])
            p = base[j] + (gain[j] if candidate == "child" else 0.0)
            return float(rng.random() < p)

        v = gate(evaluate, cases=cases, mode="betting", bounds=(0.0, 1.0), alpha=alpha, max_pairs=200)
        accepts += v.verdict == "ACCEPT"
    rate = accepts / sims
    assert rate <= alpha + 3 * math.sqrt(alpha * (1 - alpha) / sims), rate
