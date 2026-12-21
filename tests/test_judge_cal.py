"""Red-first tests for Module B1: bias-corrected judge calibration, PPI++, agreement, flip rate, Kish N_eff, and CLI."""

from __future__ import annotations

import json
import math
import random
from pathlib import Path

import pytest

from ams_gate.cli import main as cli_main
from ams_gate.stats.judge_cal import (
    CalibrationError,
    cohen_kappa,
    judge_calibrate,
    kish_effective_votes,
    krippendorff_alpha,
    optimal_calibration_split,
    pairwise_flip_rate,
    ppi_pp_mean,
    rogan_gladen_ci,
    select_calibration_regime,
)


def _binom(rng: random.Random, n: int, p: float) -> int:
    fn = getattr(rng, "binomialvariate", None)
    if fn is not None:
        return int(fn(n, p))
    return sum(1 for _ in range(n) if rng.random() < p)


# Claims: C255
def test_judgy_worked_example_exact_parity() -> None:
    """Hamel & Shreya study guide / judgy example: TPR=22/23 (95.7%), TNR=10/10 (100%), raw=84.4% -> 88.2%."""
    y_cal = [1] * 23 + [0] * 10
    j_cal = [1] * 22 + [0] * 1 + [0] * 10
    j_test = [1] * 844 + [0] * 156

    res = judge_calibrate(y_cal, j_cal, j_test)
    assert math.isclose(res.tpr, 22 / 23, rel_tol=1e-9)
    assert math.isclose(res.tnr, 1.0, rel_tol=1e-9)
    assert math.isclose(res.raw_rate, 0.844, rel_tol=1e-9)
    assert math.isclose(res.theta, 0.844 / (22 / 23), rel_tol=1e-9)
    assert abs(res.theta - 0.882) < 0.001
    assert 0.0 <= res.ci_low <= res.theta <= res.ci_high <= 1.0
    assert res.meets_floor is True


# Claims: C254
def test_fail_closed_low_tnr_trap_and_uninformative_judge() -> None:
    """Block 22.2% TNR trap by default and always block q0 + q1 <= 1."""
    # First-attempt judge: TPR 90.1%, TNR 22.2% (2/9)
    y_cal = [1] * 91 + [0] * 9
    j_cal = [1] * 82 + [0] * 9 + [0] * 2 + [1] * 7
    j_test = [1] * 84 + [0] * 16

    with pytest.raises(CalibrationError, match="floor|tnr|specificity"):
        judge_calibrate(y_cal, j_cal, j_test)

    # Explicitly lowering floor still flags switch_to_human via switching values
    res = judge_calibrate(y_cal, j_cal, j_test, min_tpr=0.0, min_tnr=0.0)
    assert res.meets_floor is False
    assert res.switch_to_human is True
    assert any("tnr" in r or "youden" in r for r in res.switch_reasons)

    # Uninformative judge q0 + q1 <= 1 ALWAYS fails closed even if floors are 0
    with pytest.raises(CalibrationError, match="uninformative|q0 \\+ q1"):
        rogan_gladen_ci(p_hat=0.5, n=200, q1=0.5, m1=50, q0=0.5, m0=50, min_tpr=0.0, min_tnr=0.0)


# Claims: C256
def test_lee_prop52_adaptive_allocation() -> None:
    """Lee et al. Prop 5.2: m0 / m1 ~= (1/p_tilde - 1) * sqrt((1 - q0_tilde)/(1 - q1_tilde))."""
    # High p_hat and high q0 relative to q1 -> allocate more samples to m1 than m0
    alloc = optimal_calibration_split(total_budget=200, p_hat=0.85, q1=0.85, q0=0.95, n=1000, m1_pilot=20, m0_pilot=20)
    assert alloc["m0"] + alloc["m1"] == 200
    assert alloc["m1"] > alloc["m0"]
    assert alloc["error_ratio"] < 1.0

    # Low p_hat and low q0 -> allocate more samples to m0 than m1
    alloc_low = optimal_calibration_split(total_budget=200, p_hat=0.20, q1=0.95, q0=0.80, n=1000, m1_pilot=20, m0_pilot=20)
    assert alloc_low["m0"] + alloc_low["m1"] == 200
    assert alloc_low["m0"] > alloc_low["m1"]
    assert alloc_low["error_ratio"] > 1.0


# Claims: C257, C259
def test_lee_prop61_switching_value_vs_human_only() -> None:
    """Prop 6.1 & Switching Value #1: good judge beats human-only CI width; noisy judge flags switch_to_human."""
    good = rogan_gladen_ci(p_hat=0.50, n=2000, q1=0.95, m1=100, q0=0.95, m0=100)
    assert good.switch_to_human is False
    assert good.ci_width < good.human_only_ci_width
    assert good.variance_superior is True
    assert select_calibration_regime(q1_cal=0.95, q0_cal=0.95)["recommended"] == "rogan-gladen"

    # Weak judge (q1=q0=0.70): wider CI than human-only AND below 0.80 floor
    weak = rogan_gladen_ci(p_hat=0.50, n=2000, q1=0.70, m1=100, q0=0.70, m0=100, min_tpr=0.0, min_tnr=0.0)
    assert weak.switch_to_human is True
    assert weak.ci_width > weak.human_only_ci_width
    assert "ci_wider_than_human" in weak.switch_reasons
    assert select_calibration_regime(q1_cal=0.70, q0_cal=0.70)["recommended"] == "human-only"


# Claims: C255
def test_monte_carlo_coverage_prevalence_shift() -> None:
    """2,000-draw MC coverage across theta in {0.05, 0.25, 0.50, 0.85} and (q1, q0) in {(0.95, 0.50), (0.90, 0.90)}."""
    rng = random.Random(20261208)
    draws, n, m1, m0, z = 2000, 500, 150, 150, 1.959963984540054
    for theta in (0.05, 0.25, 0.50, 0.85):
        for q1, q0 in ((0.95, 0.50), (0.90, 0.90)):
            p_true = theta * q1 + (1.0 - theta) * (1.0 - q0)
            rg_hits = 0
            naive_hits = 0
            for _ in range(draws):
                ph = _binom(rng, n, p_true) / n
                res = rogan_gladen_ci(
                    p_hat=ph, n=n, q1=_binom(rng, m1, q1) / m1, m1=m1,
                    q0=_binom(rng, m0, q0) / m0, m0=m0, min_tpr=0.0, min_tnr=0.0,
                )
                rg_hits += int(res.ci_low <= theta <= res.ci_high)
                se_naive = math.sqrt(max(ph * (1.0 - ph), 1e-12) / n)
                naive_hits += int(ph - z * se_naive <= theta <= ph + z * se_naive)
            assert rg_hits / draws >= 0.93, f"RG coverage {rg_hits / draws:.3f} < 0.93"
            if (q1, q0) == (0.95, 0.50) and theta in (0.05, 0.25):
                assert naive_hits / draws < 0.10


# Claims: C258, C259
def test_monte_carlo_coverage_conditional_error_shift() -> None:
    """2,000-draw MC under conditional-error shift: PPI++ holds >= 93% coverage where Rogan-Gladen degrades."""
    rng = random.Random(20261209)
    draws, theta_t, m_tgt, n_unlab = 2000, 0.50, 120, 600
    q1_src, q0_src, q1_tgt, q0_tgt = 0.92, 0.92, 0.70, 0.60
    p_tgt = theta_t * q1_tgt + (1.0 - theta_t) * (1.0 - q0_tgt)
    rg_hits = 0
    ppi_hits = 0
    for _ in range(draws):
        k_u = _binom(rng, n_unlab, p_tgt)
        rg_res = rogan_gladen_ci(
            p_hat=k_u / n_unlab, n=n_unlab, q1=_binom(rng, 150, q1_src) / 150, m1=150,
            q0=_binom(rng, 150, q0_src) / 150, m0=150, min_tpr=0.0, min_tnr=0.0,
        )
        rg_hits += int(rg_res.ci_low <= theta_t <= rg_res.ci_high)
        y_lab = [1 if rng.random() < theta_t else 0 for _ in range(m_tgt)]
        f_lab = [1 if rng.random() < (q1_tgt if y else 1.0 - q0_tgt) else 0 for y in y_lab]
        ppi_res = ppi_pp_mean(y_lab, f_lab, [1] * k_u + [0] * (n_unlab - k_u))
        ppi_hits += int(ppi_res.ci_low <= theta_t <= ppi_res.ci_high)

    assert ppi_hits / draws >= 0.93, f"PPI++ coverage {ppi_hits / draws:.3f} < 0.93"
    assert rg_hits / draws < ppi_hits / draws
    regime = select_calibration_regime(q1_cal=q1_src, q0_cal=q0_src, q1_audit=q1_tgt, q0_audit=q0_tgt, m_audit=40)
    assert regime["recommended"] == "ppi"


# Claims: C258
def test_ppi_pp_reduces_to_classical_when_judge_is_noise() -> None:
    """When predictions are pure noise uncorrelated with Y, power tuning lambda_hat ~= 0."""
    rng = random.Random(7)
    y = [1 if rng.random() < 0.6 else 0 for _ in range(200)]
    f_lab = [1 if rng.random() < 0.5 else 0 for _ in range(200)]
    f_unlab = [1 if rng.random() < 0.5 else 0 for _ in range(1000)]
    res = ppi_pp_mean(y, f_lab, f_unlab)
    assert abs(res.lam) < 0.25
    assert abs(res.theta - (sum(y) / len(y))) < 0.05


# Claims: C260, C261
def test_agreement_flip_rate_and_kish_nine_judge_collapse() -> None:
    """Cohen's kappa, Krippendorff's alpha (nominal + ordinal), pairwise flip rate, and Kish N_eff collapse."""
    # Cohen's kappa
    assert math.isclose(cohen_kappa([1, 1, 0, 0, 1, 0], [1, 1, 0, 0, 1, 0]), 1.0, abs_tol=1e-12)
    assert math.isclose(cohen_kappa([1, 1, 0, 0], [1, 0, 1, 0]), 0.0, abs_tol=1e-12)

    # Krippendorff's alpha (nominal & ordinal, including missing None)
    perfect = [[1, 2, 3, 1, 2, 3], [1, 2, 3, 1, 2, 3], [1, None, 3, 1, 2, 3]]
    assert math.isclose(krippendorff_alpha(perfect, level="nominal"), 1.0, abs_tol=1e-12)
    assert math.isclose(krippendorff_alpha(perfect, level="ordinal"), 1.0, abs_tol=1e-12)

    # Ordinal penalizes adjacent disagreements (1 vs 2) less than extreme ones (1 vs 4)
    adj = [[1, 2, 3, 4, 1, 2, 3, 4], [2, 2, 3, 4, 1, 2, 3, 4]]
    far = [[1, 2, 3, 4, 1, 2, 3, 4], [4, 2, 3, 4, 1, 2, 3, 4]]
    assert krippendorff_alpha(adj, level="ordinal") > krippendorff_alpha(far, level="ordinal")

    # Pairwise flip rate (Yagubyan 2026)
    trials = [
        ["A", "A", "A", "A"],  # 0.0 flip
        ["A", "B", "A", "B"],  # 4/6 = 2/3 flip
    ]
    fr = pairwise_flip_rate(trials)
    assert math.isclose(fr["per_item"][0], 0.0, abs_tol=1e-12)
    assert math.isclose(fr["per_item"][1], 2 / 3, abs_tol=1e-12)
    assert math.isclose(fr["mean_flip_rate"], 1 / 3, abs_tol=1e-12)
    assert math.isclose(fr["share_above_20pct"], 0.5, abs_tol=1e-12)

    # Kish N_eff: 9 strongly correlated judges collapse to < 3 effective votes (Kohli 2026)
    rng = random.Random(123)
    n_items = 400
    gold = [1 if rng.random() < 0.5 else 0 for _ in range(n_items)]
    shared_err = [1 if rng.random() < 0.25 else 0 for _ in range(n_items)]
    panel_corr = []
    for _ in range(9):
        votes = []
        for y, se in zip(gold, shared_err):
            err = se if rng.random() < 0.80 else (1 if rng.random() < 0.25 else 0)
            votes.append(1 - y if err else y)
        panel_corr.append(votes)
    k_corr = kish_effective_votes(panel_corr, gold=gold)
    assert k_corr["k"] == 9
    assert k_corr["n_eff"] < 3.0
    assert k_corr["collapsed"] is True
    assert k_corr["n_eff_eigen"] < 3.5

    # 9 independent judges keep N_eff near 9
    panel_ind = [
        [1 - y if rng.random() < 0.25 else y for y in gold]
        for _ in range(9)
    ]
    k_ind = kish_effective_votes(panel_ind, gold=gold)
    assert k_ind["n_eff"] > 6.5
    assert k_ind["collapsed"] is False


# Claims: C253
def test_cli_judge_cal_rogan_gladen_and_ppi(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """ams-gate judge-cal CLI runs Rogan-Gladen, PPI++, and fails closed on low-TNR trap."""
    data = {
        "y_cal": [1] * 23 + [0] * 10,
        "j_cal": [1] * 22 + [0] * 1 + [0] * 10,
        "j_test": [1] * 844 + [0] * 156,
    }
    p = tmp_path / "cal.json"
    p.write_text(json.dumps(data), encoding="utf-8")

    rc = cli_main(["judge-cal", "--input", str(p), "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert abs(out["theta"] - 0.882) < 0.001

    # Low TNR fails closed with non-zero exit code
    bad = {"y_cal": [1] * 20 + [0] * 10, "j_cal": [1] * 19 + [0] * 1 + [0] * 2 + [1] * 8, "j_test": [1] * 50 + [0] * 50}
    p_bad = tmp_path / "bad.json"
    p_bad.write_text(json.dumps(bad), encoding="utf-8")
    rc_bad = cli_main(["judge-cal", "--input", str(p_bad), "--json"])
    assert rc_bad != 0
    capsys.readouterr()

    # PPI++ mode
    ppi_data = {"y_lab": [1, 1, 0, 1, 0, 1, 1, 0, 1, 0], "f_lab": [1, 1, 0, 1, 0, 0, 1, 0, 1, 1], "f_unlab": [1] * 70 + [0] * 30}
    p_ppi = tmp_path / "ppi.json"
    p_ppi.write_text(json.dumps(ppi_data), encoding="utf-8")
    rc_ppi = cli_main(["judge-cal", "--mode", "ppi", "--input", str(p_ppi), "--json"])
    assert rc_ppi == 0
    out_ppi = json.loads(capsys.readouterr().out)
    assert "theta" in out_ppi and "lam" in out_ppi
