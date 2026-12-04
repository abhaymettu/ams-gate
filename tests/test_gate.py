"""Unit tests for ams_gate.gate (CONTRACTS S4, DESIGN 2). Locked claim IDs are named in each test name."""

from __future__ import annotations

import importlib
import inspect
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from ams_gate.cli import RUN_EXIT
from ams_gate.contracts import STOP_REASONS, VERDICTS, EvalRecord
from ams_gate.gate import gate, prior_from
from ams_gate.stats.bounds import BOUNDS, FIXED_HORIZON, asymptotic_cs, student_t
from ams_gate.stats.core import cs_radius_factor, t_isf, t_ppf

gate_mod = importlib.import_module("ams_gate.gate")  # the package attribute `gate` is the function


def pairs(ds, seed=100, split="confirm", cases=None, parent_base=0.5):
    out = []
    for i, d in enumerate(ds):
        case = cases[i] if cases is not None else f"c{i}"
        out.append(EvalRecord("parent", case, seed, split, parent_base))
        out.append(EvalRecord("child", case, seed, split, parent_base + d))
    return out


def alternating(n, mean, spread):
    return [mean + (spread if i % 2 == 0 else -spread) for i in range(n)]


def test_c38_defaults_match_contract():
    # Claims: C38
    sig = inspect.signature(gate)
    want = {
        "parent": "parent",
        "child": "child",
        "cases": None,
        "seeds": None,
        "records": None,
        "selection": (),
        "mode": "auto",
        "alpha": 0.05,
        "alpha_f": 0.20,
        "min_gain": 0.0,
        "max_pairs": 200,
        "batch": 10,
        "min_pairs": 20,
        "prior": None,
        "plan": None,
        "bounds": None,
        "outcome": None,
        "min_effect": None,
        "cache": False,
    }
    for k, v in want.items():
        assert sig.parameters[k].default == v, k
    assert sig.parameters["evaluate"].default is None


def test_package_export_is_callable():
    from ams_gate import gate as exported

    v = exported(records=pairs(alternating(40, 0.1, 0.01)), mode="fixed", max_pairs=40)  # ty: ignore[not-callable]
    assert v.verdict == "ACCEPT"


def test_c39_c41_c2_validation_errors():
    # Claims: C39, C41, C2
    conf = pairs([0.0] * 25)
    fn = lambda c, k, s: 0.5
    with pytest.raises(ValueError):
        gate(records=conf, mode="bogus", max_pairs=25)
    with pytest.raises(ValueError):
        gate(mode="sequential")
    with pytest.raises(ValueError):
        gate(fn, cases=None, mode="sequential")
    with pytest.raises(ValueError):
        gate(fn, cases=["a", "a"], mode="sequential")
    with pytest.raises(ValueError):
        gate(fn, cases=["a"], seeds=[1, 1], mode="sequential")
    with pytest.raises(ValueError):  # finite schedule shorter than min_pairs
        gate(fn, cases=["a", "b"], seeds=[1, 2, 3], mode="sequential")
    with pytest.raises(ValueError):  # C41
        gate(fn, cases=[f"c{i}" for i in range(30)], seeds=[7, 8], selection=pairs([0.1], seed=8, split="selection"), mode="sequential")
    clash = pairs([0.3], seed=100, split="selection", cases=["c0"])
    with pytest.raises(ValueError):  # C2
        gate(records=clash + conf, max_pairs=25, mode="sequential")
    with pytest.raises(ValueError):  # unpaired confirm record
        gate(records=conf + [EvalRecord("parent", "zz", 100, "confirm", 0.1)], max_pairs=25, mode="sequential")
    with pytest.raises(ValueError):  # duplicate confirm record
        gate(records=conf + conf[:1], max_pairs=25, mode="sequential")
    bad_priors: list[Any] = [(0.0,), (0.0, -1.0), (math.nan, 0.1)]
    for bad in bad_priors:
        with pytest.raises(ValueError):
            gate(records=conf, max_pairs=25, prior=bad, mode="sequential")


def test_c43_offline_reads_confirm_in_order_ignores_other_splits():
    # Claims: C43
    conf = pairs(alternating(30, 0.2, 0.05))
    other = [EvalRecord("parent", f"h{i}", 5, "heldout", 0.0) for i in range(5)]
    third = [EvalRecord("rival", f"c{i}", 100, "confirm", 9.0) for i in range(30)]
    v = gate(records=other + conf + third, mode="fixed", max_pairs=20, min_pairs=20)
    assert v.evals == 0 and v.n == 20
    assert v.paired_gain == pytest.approx(0.2)  # the first 20 confirm pairs, in file order
    v2 = gate(records=conf[:40], mode="fixed", max_pairs=20, min_pairs=20)
    assert v.to_dict() == v2.to_dict()


def test_c45_c46_paired_gain_and_clustered_se():
    # Claims: C45, C46, C7, C8, C9
    rng = np.random.default_rng(3)
    d = rng.normal(0.1, 0.2, size=60)
    v = gate(records=pairs(list(d)), mode="fixed", max_pairs=60)
    assert v.paired_gain == pytest.approx(float(d.mean()), abs=1e-12)  # C45: child minus parent
    assert v.se == pytest.approx(float(d.std(ddof=1)) / math.sqrt(60), abs=1e-12)  # C46: no repeats, CR1 = ddof 1
    flipped = gate(records=pairs(list(-d)), mode="fixed", max_pairs=60)
    assert flipped.paired_gain == pytest.approx(-v.paired_gain)
    # C46 with repeated cases: 12 cases x 5 seeds, clustered by case.
    recs, ds, cs = [], [], []
    for seed in range(5):
        for k in range(12):
            dk = 0.05 * k + 0.01 * seed
            recs += [
                EvalRecord("parent", f"k{k}", 100 + seed, "confirm", 0.0),
                EvalRecord("child", f"k{k}", 100 + seed, "confirm", dk),
            ]
            ds.append(dk)
            cs.append(k)
    ds_a, cs_a = np.array(ds), np.array(cs)
    resid = ds_a - ds_a.mean()
    want = math.sqrt(sum(resid[cs_a == k].sum() ** 2 for k in range(12)) * 12 / 11) / len(ds)  # CR1, C = 12
    v = gate(records=recs, mode="fixed", max_pairs=60)
    assert v.se == pytest.approx(want, abs=1e-12)
    assert v.se > float(ds_a.std()) / math.sqrt(60)  # case effects make the naive SE too small


def test_c49_sequential_radius_formula():
    # Claims: C49
    t, alpha, t_star = 40, 0.05, 200
    r2 = (-2 * math.log(2 * alpha) + math.log(-2 * math.log(2 * alpha) + 1)) / t_star
    hand = math.sqrt(2 * (t * r2 + 1) / (t * t * r2) * math.log(math.sqrt(t * r2 + 1) / (2 * alpha)))
    assert cs_radius_factor(t, alpha, t_star) == pytest.approx(hand, rel=1e-12)
    d = alternating(40, 0.01, 0.1)
    v = gate(records=pairs(d), max_pairs=200, min_pairs=40, mode="sequential")
    sd = float(np.std(d, ddof=1))  # CR1 with no repeats
    # DESIGN 2.5: the z boundary sqrt(t) * hand is mapped to Student-t with C - 1 = 39 df at the same tail probability
    k = math.sqrt(t) * hand
    t_crit = t_isf(0.5 * math.erfc(k / math.sqrt(2.0)), 39)
    assert t_crit > k  # few-df t widens the boundary
    assert v.n == 40 and v.ci_high - v.paired_gain == pytest.approx(t_crit * sd / math.sqrt(t), rel=1e-9)


def test_c51_fixed_mode_student_t_alpha_per_side():
    # Claims: C51
    d = alternating(50, 0.02, 0.1)
    v = gate(records=pairs(d), mode="fixed", alpha=0.1, max_pairs=50, min_pairs=20)
    assert v.n == 50  # spends max_pairs, no early stop
    assert v.ci_high - v.paired_gain == pytest.approx(t_ppf(0.9, 49) * v.se, rel=1e-12)
    assert v.paired_gain - v.ci_low == pytest.approx(t_ppf(0.9, 49) * v.se, rel=1e-12)


def test_c13_alpha_sets_the_threshold():
    # Claims: C13
    d = alternating(100, 0.022, 0.1)  # gain 2.2 SE: ACCEPT at alpha 0.05 (t 1.66), not at 0.01 (t 2.36)
    assert gate(records=pairs(d), mode="fixed", alpha=0.05, max_pairs=100).verdict == "ACCEPT"
    assert gate(records=pairs(d), mode="fixed", alpha=0.01, max_pairs=100).verdict == "NOISE"


@pytest.mark.parametrize("mode", ["sequential", "fixed"])
def test_c29_c47_c12_c14_stop_reasons_both_modes(mode):
    # Claims: C29, C47, C12, C14
    kw: dict[str, Any] = {"mode": mode, "max_pairs": 100}
    acc = gate(records=pairs(alternating(100, 0.05, 0.1)), **kw)
    rej = gate(records=pairs(alternating(100, -0.05, 0.1)), **kw)
    noise = gate(records=pairs(alternating(100, 0.0, 0.1)), **kw)
    assert (acc.verdict, acc.stop_reason) == ("ACCEPT", "lcb_above_min_gain") and acc.ci_low > 0
    assert (rej.verdict, rej.stop_reason) == ("REJECT", "ucb_below_min_gain") and rej.ci_high < 0
    assert (noise.verdict, noise.stop_reason) == ("NOISE", "budget_exhausted") and noise.n == 100
    # C47 against min_gain, not zero: gain 0.05 with min_gain 0.2 is a REJECT
    hi_bar = gate(records=pairs(alternating(100, 0.05, 0.1)), min_gain=0.2, **kw)
    assert hi_bar.verdict == "REJECT" and hi_bar.ci_high < 0.2
    for v in (acc, rej, noise, hi_bar):
        assert v.mode == mode and v.verdict in VERDICTS and v.stop_reason in STOP_REASONS


def test_c47_strict_inequalities():
    # Claims: C47
    # A bound exactly equal to min_gain is neither ACCEPT nor REJECT: set min_gain to each bound in turn.
    recs = pairs(alternating(30, 0.0, 0.2))
    v0 = gate(records=recs, mode="fixed", max_pairs=30)
    assert v0.se > 0
    for edge in (v0.ci_low, v0.ci_high):
        v = gate(records=recs, mode="fixed", min_gain=edge, max_pairs=30)
        assert (v.ci_low, v.ci_high) == (v0.ci_low, v0.ci_high) and v.verdict == "NOISE"


def test_c50_sequential_looks_every_batch_from_min_pairs(monkeypatch):
    # Claims: C50
    looks = []
    real = BOUNDS["sequential"]

    def spy(d, case_idx, **kw):
        looks.append(d.size)
        return real(d, case_idx, **kw)

    monkeypatch.setitem(BOUNDS, "sequential", spy)
    gate(records=pairs(alternating(97, 0.0, 0.1)), max_pairs=97, min_pairs=25, batch=10, mode="sequential")
    assert looks == [25, 35, 45, 55, 65, 75, 85, 95, 97]
    looks.clear()
    calls = []

    def evaluate(cand, case, seed):
        calls.append(cand)
        return (0.7 + 0.01 * (int(case[1:]) % 3)) if cand == "child" else 0.5  # spread keeps se > 0 (C93)

    v = gate(evaluate, cases=[f"q{i}" for i in range(50)], max_pairs=200, min_pairs=20, batch=10, mode="sequential")
    assert looks == [20] and v.n == 20 and v.evals == 40 == len(calls)  # stops at the first decision


def test_c40_c42_live_schedule_case_major_unseen_first():
    # Claims: C40, C42
    sel = pairs([0.4, 0.4], seed=6, split="selection", cases=["b", "d"])
    calls = []

    def evaluate(cand, case, seed):
        calls.append((cand, case, seed))
        return 0.5

    v = gate(evaluate, cases=["a", "b", "c", "d", "e"], selection=sel, mode="fixed", max_pairs=12, min_pairs=2)
    order = [(c, s) for cand, c, s in calls[::2]]
    assert [cand for cand, _, _ in calls] == ["parent", "child"] * 12
    assert order[:5] == [("a", 7), ("c", 7), ("e", 7), ("b", 7), ("d", 7)]  # seeds above max selection seed
    assert order[5:10] == [("a", 8), ("c", 8), ("e", 8), ("b", 8), ("d", 8)]
    assert order[10:] == [("a", 9), ("c", 9)]
    assert v.fresh_seeds == [7, 8, 9] and v.selection_seeds == [6] and v.evals == 24
    calls.clear()
    gate(evaluate, cases=["x", "y"], mode="fixed", max_pairs=3, min_pairs=2)
    assert [s for _, _, s in calls[::2]] == [0, 0, 1]  # no selection: seeds from 0


def test_c3_selection_seeds_of_any_candidate_block_caller_seeds():
    # Claims: C3
    sel = [EvalRecord("rival", "a", 3, "selection", 0.1)]
    with pytest.raises(ValueError):
        gate(lambda c, k, s: 0.0, cases=["a", "b"], seeds=[3, 4], selection=sel, max_pairs=4, min_pairs=2, mode="sequential")


def test_c44_c1_selection_gain_reported_never_decides():
    # Claims: C44, C1
    conf = pairs(alternating(60, 0.0, 0.1), seed=100)
    sel = pairs([0.5] * 20, seed=0, split="selection")
    base = gate(records=conf, max_pairs=60, mode="sequential")
    with_sel = gate(records=sel + conf, max_pairs=60, mode="sequential")
    assert base.selection_gain is None and with_sel.selection_gain == pytest.approx(0.5)
    for k in ("verdict", "n", "paired_gain", "se", "ci_low", "ci_high", "reliability", "shrunk_gain", "stop_reason"):
        assert getattr(base, k) == getattr(with_sel, k), k


def test_bounds_one_function_per_mode_match_verdict():
    # Each mode's bound is a plain function of the prefix (d, case_idx); the verdict's CI is that function's output.
    rng = np.random.default_rng(8)
    d = rng.normal(0.02, 0.1, size=60)
    idx = np.arange(60)
    for mode, fn in (("sequential", asymptotic_cs), ("fixed", student_t)):
        assert BOUNDS[mode] is fn
        v = gate(records=pairs(list(d)), mode=mode, max_pairs=60, min_pairs=60)
        assert (v.ci_low, v.ci_high) == pytest.approx(fn(d, idx, alpha=0.05, t_star=60), abs=1e-12)
    assert FIXED_HORIZON == {"fixed"}


def test_c3_c4_offline_fresh_seeds_recorded():
    # Claims: C3, C4
    recs = pairs(alternating(20, 0.1, 0.05), seed=11) + pairs(alternating(20, 0.1, 0.05), seed=12)
    v = gate(records=recs, mode="fixed", max_pairs=40)
    assert v.fresh_seeds == [11, 12] and v.selection_seeds == []


def test_c53_c54_c11_c10_shrinkage_sources_and_precedence():
    # Claims: C53, C54, C11, C10
    from ams_gate.contracts import Plan, VarianceComponents

    vc = VarianceComponents(p=0.01, c=0.0, s_c=0.0, pc=0.02, ps_c_e=0.03)
    pl = Plan(vc, 2, 4, 2, 0.1, 0.05, 0.8, 10, 1, 0.1, 0.5, 10)
    recs = pairs(alternating(40, 0.05, 0.1))
    self_v = gate(records=recs, mode="fixed", max_pairs=40)
    plan_v = gate(records=recs, mode="fixed", max_pairs=40, plan=pl)
    prior_v = gate(records=recs, mode="fixed", max_pairs=40, plan=pl, prior=(0.02, 0.0004))
    se2 = self_v.se**2
    assert self_v.reliability_source == "self"
    assert self_v.reliability == pytest.approx((0.05**2 - se2) / 0.05**2)
    assert plan_v.reliability_source == "plan" and plan_v.reliability == pytest.approx(0.02 / (0.02 + se2))
    assert prior_v.reliability_source == "prior"  # prior wins over plan
    rel = 0.0004 / (0.0004 + se2)
    assert prior_v.reliability == pytest.approx(rel)
    assert prior_v.shrunk_gain == pytest.approx(0.02 + rel * (prior_v.paired_gain - 0.02))
    # C53: tau2 = 0 and se = 0 gives reliability 1; self with |gain| <= se gives 0 and shrinks to mu0 = 0
    const = gate(records=pairs([0.0] * 20), mode="fixed", max_pairs=20)
    assert const.reliability == 1.0 and const.shrunk_gain == 0.0
    weak = gate(records=pairs(alternating(40, 0.001, 0.1)), mode="fixed", max_pairs=40)
    assert weak.reliability == 0.0 and weak.shrunk_gain == 0.0


def test_c56_shrinkage_never_decides():
    # Claims: C56
    recs = pairs(alternating(100, 0.03, 0.1))
    base = gate(records=recs, mode="fixed", max_pairs=100)
    for prior in [(0.0, 0.0), (-1.0, 0.0), (5.0, 100.0)]:
        v = gate(records=recs, mode="fixed", max_pairs=100, prior=prior)
        assert (v.verdict, v.ci_low, v.ci_high, v.stop_reason) == (
            base.verdict,
            base.ci_low,
            base.ci_high,
            base.stop_reason,
        )


def test_c55_prior_from_ddof0_and_small_n():
    # Claims: C55
    g = [0.0, 0.4, 0.2, 0.6]
    mu0, tau2 = prior_from(g, [0.1] * 4)
    assert mu0 == pytest.approx(0.3)
    assert tau2 == pytest.approx(np.var(g, ddof=0) - 0.01)  # ddof 0
    assert prior_from([0.7], [0.01]) == (0.7, 0.0)  # fewer than 2 gains: tau2 = 0
    assert prior_from([0.1, 0.1001], [1.0, 1.0])[1] == 0.0  # clipped at 0
    for bad in ([], [0.1, 0.2]):
        with pytest.raises(ValueError):
            prior_from(bad, [0.1])


def test_c5_c6_c48_every_path_carries_fields_never_undiscriminated():
    # Claims: C5, C6, C48
    rng = np.random.default_rng(11)
    for _ in range(50):
        d = list(rng.normal(rng.normal(0, 0.05), 0.1, size=40))
        for mode in ("sequential", "fixed"):
            v = gate(records=pairs(d), mode=mode, max_pairs=40)
            doc = json.loads(v.to_json())
            assert v.verdict in ("ACCEPT", "REJECT", "NOISE")
            for k in ("n", "paired_gain", "se", "reliability", "shrunk_gain", "stop_reason", "verdict"):
                assert doc[k] is not None and (not isinstance(doc[k], float) or math.isfinite(doc[k])), k
            assert v.ci_low <= v.paired_gain <= v.ci_high


GOLDEN = Path(gate_mod.__file__).resolve().parent / "golden"


@pytest.mark.parametrize(
    ("name", "claim"),
    [("null_edit", "C73"), ("plus3se_fixed", "C74"), ("plus4se_seq", "C75"), ("selection_only", "C76")],
)
def test_c73_c74_c75_c76_golden_vectors(name, claim):
    # Claims: C73, C74, C75, C76 (one per vector; the claim column says which)
    doc = json.loads((GOLDEN / f"{name}.json").read_text(encoding="utf-8"))
    v = gate(records=[EvalRecord.from_dict(r) for r in doc["records"]], **doc["config"])
    assert v.verdict in doc["expect"], (claim, v)
    for k, want in doc["expect_fields"].items():
        assert getattr(v, k) == (pytest.approx(want, abs=1e-12) if isinstance(want, float) else want), (claim, k)


def test_c33_core_imports_no_scipy():
    # Claims: C33
    code = "import sys, ams_gate, ams_gate.stats; ams_gate.gate; sys.exit('scipy' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


# CLI (C36)


def run_cli(*args):
    """v0.1 CLI checks: `run` without --mode means the v0.1 sequential mode here (the CLI default is now auto)."""
    if args and args[0] == "run" and "--mode" not in args and len(args) > 1:
        args = ("run", "--mode", "sequential", *args[1:])
    return subprocess.run([sys.executable, "-m", "ams_gate.cli", *args], capture_output=True, text=True, check=False)


def write_jsonl(path: Path, recs):
    path.write_text("".join(json.dumps(r.__dict__) + "\n" for r in recs), encoding="utf-8")
    return str(path)


def test_c36_cli_run_exit_codes_and_selection(tmp_path):
    # Claims: C36, C81 (exit codes from RUN_EXIT)
    for mean, want in ((0.05, "ACCEPT"), (-0.05, "REJECT"), (0.0, "NOISE")):
        f = write_jsonl(tmp_path / f"r{mean}.jsonl", pairs(alternating(100, mean, 0.1)))
        p = run_cli("run", "--records", f, "--mode", "fixed", "--max-pairs", "100")
        assert p.returncode == RUN_EXIT[want] and json.loads(p.stdout)["verdict"] == want, p.stderr
    sel = write_jsonl(tmp_path / "sel.jsonl", pairs([0.5] * 5, seed=1, split="selection"))
    f = write_jsonl(tmp_path / "c.jsonl", pairs(alternating(40, 0.05, 0.1)))
    p = run_cli(
        "run",
        "--records",
        f,
        "--selection",
        sel,
        "--min-pairs",
        "20",
        "--max-pairs",
        "40",
        "--alpha",
        "0.1",
        "--min-gain",
        "0.01",
        "--batch",
        "5",
    )
    doc = json.loads(p.stdout)
    assert doc["selection_gain"] == pytest.approx(0.5) and doc["selection_seeds"] == [1]
    assert doc["alpha"] == 0.1 and doc["min_gain"] == 0.01
    line = p.stderr.strip()  # human summary on stderr, JSON alone on stdout
    assert line.startswith(doc["verdict"] + ": gain ") and f"n {doc['n']}" in line and doc["stop_reason"] in line
    for word in ("+- ", "CI [", "reliability ", "shrunk gain "):
        assert word in line


def test_c36_cli_run_usage_and_value_errors(tmp_path):
    # Claims: C36
    assert run_cli("run").returncode == 2
    assert run_cli("run", "--records", "x", "--eval-cmd", "y").returncode == 2
    f = write_jsonl(tmp_path / "short.jsonl", pairs([0.1] * 5))
    p = run_cli("run", "--records", f)
    assert p.returncode == 2 and "min_pairs" in p.stderr and p.stdout == ""
    assert run_cli("run", "--eval-cmd", "echo 1").returncode == 2  # --cases missing
    cases = tmp_path / "cases.txt"
    cases.write_text("a\nb\n", encoding="utf-8")
    p = run_cli("run", "--eval-cmd", "echo notanumber", "--cases", str(cases), "--min-pairs", "2", "--max-pairs", "4")
    assert p.returncode == 2 and "not a number" in p.stderr


def test_c36_cli_eval_cmd_substitutes_placeholders(tmp_path):
    # Claims: C36
    script = tmp_path / "score.py"
    script.write_text(
        # the per-case spread keeps se > 0: an all-tied gain has no bound (DESIGN 2.5, C93)
        "import sys\nc, k, s = sys.argv[1:4]\nprint('log line')\n"
        "print((0.9 if c == 'kid' else 0.1) + (0.02 if k.endswith('one') and c == 'kid' else 0.0))\n",
        encoding="utf-8",
    )
    cases = tmp_path / "cases.txt"
    cases.write_text("".join(f"case {w}\n" for w in ("one", "two", "three", "four", "five", "six")), encoding="utf-8")
    p = run_cli(
        "run",
        "--eval-cmd",
        f"{sys.executable} {script} {{candidate}} {{case}} {{seed}}",
        "--cases",
        str(cases),
        "--parent",
        "mom",
        "--child",
        "kid",
        "--min-pairs",
        "6",
        "--max-pairs",
        "12",
    )
    assert p.returncode == RUN_EXIT["ACCEPT"], p.stderr
    doc = json.loads(p.stdout)
    # the child gains 0.8 on five cases and 0.82 on "case one"
    assert doc["evals"] == 2 * doc["n"] and doc["paired_gain"] == pytest.approx(0.8 + 0.02 / 6)


@pytest.mark.parametrize("split", ["confirm", "selection"])
@pytest.mark.parametrize("bad", [math.nan, math.inf])
def test_c39_offline_non_finite_score_raises(split, bad):
    # Claims: C39 (a non-finite offline score is invalid input, as in live mode)
    conf = pairs(alternating(30, 0.05, 0.1))
    sel = pairs([0.2] * 3, seed=0, split="selection")
    target = conf if split == "confirm" else sel
    target[1] = EvalRecord(target[1].candidate, target[1].case, target[1].seed, target[1].split, bad)
    with pytest.raises(ValueError):
        gate(records=sel + conf, max_pairs=30, mode="sequential")


# Claims: C91. Neon plain #2 (P3-fix round): one case gave clustered_se 0, and the gate false-accepted about half the time.
def test_gate_refuses_fewer_than_two_distinct_cases_single_case_se():
    from ams_gate.stats.core import clustered_se

    assert clustered_se(np.array([0.1, 0.2, 0.3]), np.array([0, 0, 0])) == math.inf  # undefined, never 0 or NaN
    with pytest.raises(ValueError, match="2 distinct cases"):
        gate(lambda c, k, s: float(c == "child") * 0.1, cases=["only"], max_pairs=40, mode="sequential")
    one_case = pairs([0.1] * 30, seed=0, cases=["only"] * 30)
    one_case = [EvalRecord(r.candidate, r.case, i // 2, r.split, r.score) for i, r in enumerate(one_case)]
    with pytest.raises(ValueError, match="2 distinct cases"):
        gate(records=one_case, max_pairs=30, mode="sequential")
    # the first look must span 2 cases even when later records add more (file order decides offline looks)
    late = one_case + pairs([0.1] * 10, seed=0, cases=[f"o{i}" for i in range(10)])
    with pytest.raises(ValueError, match="2 distinct cases"):
        gate(records=late, max_pairs=40, mode="sequential")
    # negative control: two cases pass the check
    two = pairs([0.1, 0.2] * 15, seed=0, cases=["a", "b"] * 15)
    two = [EvalRecord(r.candidate, r.case, i // 4, r.split, r.score) for i, r in enumerate(two)]
    assert gate(records=two, max_pairs=30, mode="sequential").n >= 20


def test_c46_c51_few_cases_cr1_and_cluster_df():
    """Neon plain #4: with C cases repeated over seeds, se carries C / (C - 1) and the fixed bound uses C - 1 df."""
    recs = []
    for seed in range(10):
        for k in range(4):
            dk = 0.1 * k + 0.01 * seed
            recs += [EvalRecord("parent", f"k{k}", 100 + seed, "confirm", 0.0),
                     EvalRecord("child", f"k{k}", 100 + seed, "confirm", dk)]
    v = gate(records=recs, mode="fixed", alpha=0.05, max_pairs=40, min_pairs=20)
    ds = np.array([0.1 * k + 0.01 * s for s in range(10) for k in range(4)])
    cs = np.array([k for _ in range(10) for k in range(4)])
    resid = ds - ds.mean()
    cr0 = math.sqrt(sum(resid[cs == k].sum() ** 2 for k in range(4))) / ds.size
    assert v.se == pytest.approx(cr0 * math.sqrt(4 / 3), rel=1e-12)
    assert v.ci_high - v.paired_gain == pytest.approx(t_ppf(0.95, 3) * v.se, rel=1e-12)


def test_c46_few_case_null_false_accept_within_alpha():
    """Neon plain #4: 4 sampled cases x 10 seeds, real case-by-candidate variance; fixed mode false accepts <= alpha."""
    rng = np.random.default_rng(20261202 + 46)
    alpha, sims, accepts = 0.05, 2000, 0
    for _ in range(sims):
        case_eff = rng.normal(0.0, 0.2, 4)  # 4 cases drawn from a population whose average true gain is 0
        recs = []
        for seed in range(10):
            for k in range(4):
                recs += [EvalRecord("parent", f"k{k}", seed, "confirm", 0.0),
                         EvalRecord("child", f"k{k}", seed, "confirm", float(case_eff[k] + rng.normal(0, 0.05)))]
        accepts += gate(records=recs, mode="fixed", alpha=alpha, max_pairs=40, min_pairs=20).verdict == "ACCEPT"
    rate = accepts / sims
    assert rate <= alpha + 3 * math.sqrt(alpha * (1 - alpha) / sims), rate


# --- Zero variance and few clusters (I4: C15 to C18) ---


def _mc_false_accept(evaluate_factory, *, sims: int, alpha: float, **kw: Any) -> float:
    accepts = 0
    for k in range(sims):
        v = gate(evaluate_factory(k), alpha=alpha, **kw)
        accepts += v.verdict == "ACCEPT"
    return accepts / sims


def _tol(alpha: float, sims: int) -> float:
    return alpha + 3 * math.sqrt(alpha * (1 - alpha) / sims)


def test_c15_c18_zero_variance_look_never_decides():
    # Claims: C15, C16, C17, C18, C93. All-tied pairs give se == 0: the bound is (-inf, inf), so no decision.
    d0, idx = np.zeros(20), np.arange(20)
    for bound in (asymptotic_cs, student_t):
        assert bound(d0, idx, alpha=0.05, t_star=200) == (-math.inf, math.inf)
    for mode in ("sequential", "fixed"):
        v = gate(records=pairs([0.0] * 20), mode=mode, min_gain=-0.05, max_pairs=20)
        assert (v.verdict, v.stop_reason) == ("NOISE", "budget_exhausted")
        assert (v.ci_low, v.ci_high) == (-math.inf, math.inf)


@pytest.mark.parametrize("mode", ["sequential", "fixed"])
def test_c17_c18_sparse_bernoulli_noninferiority_false_accept_within_alpha(mode):
    # Claims: C17, C18. parent ~ Bernoulli(0.06), child = 0: true gain -0.06 < min_gain -0.05.
    alpha, sims = 0.05, 1000
    rng = np.random.default_rng(20261203 + (mode == "fixed"))

    def factory(_k: int):
        return lambda cand, case, seed: float(rng.random() < 0.06) if cand == "parent" else 0.0

    rate = _mc_false_accept(factory, sims=sims, alpha=alpha, cases=[f"c{i}" for i in range(200)], mode=mode,
                            min_gain=-0.05, max_pairs=200)
    assert rate <= _tol(alpha, sims), rate


@pytest.mark.parametrize("alpha", [0.05, 0.01])
@pytest.mark.parametrize("n_cases", [2, 3, 4])
def test_c16_sequential_few_sampled_cases_many_seeds_false_accept_within_alpha(n_cases, alpha):
    # Claims: C16, C18. C sampled cases x 20 seeds, case effects N(0, 1), zero population mean gain.
    sims = 1000
    rng = np.random.default_rng(20261203 + 10 * n_cases + int(alpha * 100))

    def factory(_k: int):
        u = rng.normal(size=n_cases)
        return lambda cand, case, seed: (u[int(case[1:])] + rng.normal()) if cand == "child" else 0.0

    rate = _mc_false_accept(factory, sims=sims, alpha=alpha, cases=[f"c{i}" for i in range(n_cases)],
                            mode="sequential", max_pairs=20 * n_cases)
    assert rate <= _tol(alpha, sims), rate


@pytest.mark.parametrize("mode", ["sequential", "fixed"])
@pytest.mark.parametrize(("parent", "child"), [(0.5, 0.6), (0.3, 0.4), (0.1, 0.7)])
def test_c93_float_ties_count_as_zero_variance(mode, parent, child):
    # Claims: C93. Non-dyadic ties leave 1-ULP residue in d - mean(d); that residue must not become a zero-width bound.
    recs = [EvalRecord(cand, f"c{i}", 0, "confirm", score) for i in range(30) for cand, score in (("p", parent), ("k", child))]
    v = gate(records=recs, parent="p", child="k", mode=mode, max_pairs=30)
    assert v.se == 0.0
    assert v.verdict == "NOISE" and v.ci_low == -math.inf and v.ci_high == math.inf


def test_c93_cluster_sum_ties_count_as_zero_variance():
    # Claims: C93. Pairs differ inside each case but every case sums to the same value: clustered variance is 0.
    recs = [
        EvalRecord(cand, f"c{i}", s, "confirm", 0.5 + (gain if cand == "k" else 0.0))
        for i in range(30)
        for s, gain in ((0, 0.1), (1, 0.2))
        for cand in ("p", "k")
    ]
    v = gate(records=recs, parent="p", child="k", mode="fixed", max_pairs=60)
    assert v.se == 0.0 and v.verdict == "NOISE"


@pytest.mark.parametrize("k", [37.0, 38.0, 42.9, 60.36, 200.0])
def test_c16_cluster_critical_finite_past_normal_underflow(k):
    # Claims: C16, C49. 0.5 * erfc(k / sqrt 2) underflows past k ~ 37.5; the t mapping must stay finite and ordered.
    from ams_gate.stats.core import cluster_critical

    big = cluster_critical(k, 10**6 + 1)  # df 1e6: Cornish-Fisher t ~ z (1 + (z^2 + 1) / (4 df))
    assert big == pytest.approx(k * (1 + (k * k + 1) / (4e6)), rel=2e-3)
    mid = cluster_critical(k, 200)
    assert math.isfinite(mid) and mid > big > k
    assert cluster_critical(k + 0.5, 200) > mid  # monotone in k


def test_c16_gate_with_large_max_pairs_finite_bound_and_decides_with_many_cases():
    # Claims: C16. max_pairs 100000 puts k near 60 at early looks, where 0.5 * erfc underflowed and the gate raised.
    v = gate(records=pairs(alternating(40, 1.0, 0.01)), max_pairs=100000, min_pairs=20, mode="sequential")
    assert math.isfinite(v.ci_low) and math.isfinite(v.ci_high)  # 19 df at z ~ 60: finite, very wide, no decision
    v = gate(records=pairs(alternating(2000, 1.0, 0.01)), max_pairs=100000, min_pairs=400, batch=400, mode="sequential")
    assert v.verdict == "ACCEPT" and v.n == 400  # many cases: the t mapping tends to z and a large gain decides


def test_c93_unbounded_verdict_json_is_standard():
    # Claims: C93, C95. A no-decision look has CI (-inf, inf); its JSON must stay RFC 8259 (null, never Infinity).
    v = gate(records=pairs([0.0] * 30), mode="fixed", max_pairs=30)
    assert v.ci_low == -math.inf and v.ci_high == math.inf

    def refuse(name):
        raise ValueError(f"non-standard JSON constant {name}")

    doc = json.loads(v.to_json(), parse_constant=refuse)
    assert doc["ci_low"] is None and doc["ci_high"] is None and doc["verdict"] == "NOISE"


def test_c93_committed_results_are_standard_json():
    # Claims: C93, C95. Every results file and log line parses as RFC 8259 JSON (no Infinity or NaN constants).
    def refuse(name):
        raise ValueError(f"non-standard JSON constant {name}")

    root = Path(__file__).resolve().parent.parent / "results"
    for p in sorted(root.rglob("*.json")):
        json.loads(p.read_text(encoding="utf-8"), parse_constant=refuse)
    for p in sorted(root.rglob("*.jsonl")):
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                json.loads(line, parse_constant=refuse)


def test_c51_fixed_mode_horizon_is_the_fresh_pairs_available():
    # Claims: C51, C149. Fewer fresh pairs than max_pairs: the fixed horizon is the count available, set before any score.
    from ams_gate.contracts import EvalRecord

    recs = [EvalRecord(cand, f"c{i}", 0, "confirm", float(i % 5) / 5 + (0.1 if cand == "child" else 0.0))
            for i in range(40) for cand in ("parent", "child")]
    v = gate(records=recs, mode="fixed", max_pairs=200)
    assert v.n == 40
