"""Red-first tests for Module B2: exact pass@k, pass^k, consistent/stochastic split, and Rabanser reliability."""

from __future__ import annotations

import math

import pytest

from ams_gate.contracts import EvalRecord
from ams_gate.stats.reliability import (
    pass_at_k,
    pass_pow_k,
    pass_pow_k_plugin,
    reliability_from_records,
    reliability_summary,
)


# Claims: C263, C264
def test_agent_a_vs_agent_b_separation_at_k5() -> None:
    """Two agents with identical 70% mean pass rate cleanly separate at k=5: 0.70 vs 0.168."""
    # Agent A: 70% tasks pass all 10/10 trials, 30% pass 0/10 trials
    tasks_a = [(10, 10)] * 70 + [(10, 0)] * 30
    # Agent B: 100% tasks pass 7/10 trials (exact per-task p=0.70 -> plugin pass^5 = 0.7^5 = 0.16807)
    tasks_b = [(10, 7)] * 100

    res_a = reliability_summary(tasks_a, k=5)
    res_b = reliability_summary(tasks_b, k=5)

    assert math.isclose(res_a.mean_pass_rate, 0.70, abs_tol=1e-12)
    assert math.isclose(res_b.mean_pass_rate, 0.70, abs_tol=1e-12)

    # Exact unbiased pass^5 and plugin pass^5
    assert math.isclose(res_a.pass_pow_k, 0.70, abs_tol=1e-12)
    assert math.isclose(res_a.pass_pow_k_plugin, 0.70, abs_tol=1e-12)
    assert math.isclose(res_b.pass_pow_k_plugin, 0.70**5, abs_tol=1e-9)  # 0.16807
    assert math.isclose(res_b.pass_pow_k, math.comb(7, 5) / math.comb(10, 5), abs_tol=1e-12)  # 21/252 = 0.08333...

    # 2-number reliability split: consistent-task share vs stochastic-task share
    assert math.isclose(res_a.consistent_pass_share, 0.70, abs_tol=1e-12)
    assert math.isclose(res_a.stochastic_share, 0.0, abs_tol=1e-12)
    assert math.isclose(res_b.consistent_pass_share, 0.0, abs_tol=1e-12)
    assert math.isclose(res_b.stochastic_share, 1.0, abs_tol=1e-12)

    # Rabanser outcome consistency C_out = mean((2*p_t - 1)^2)
    assert math.isclose(res_a.outcome_consistency, 1.0, abs_tol=1e-12)
    assert math.isclose(res_b.outcome_consistency, (2 * 0.70 - 1.0) ** 2, abs_tol=1e-12)  # 0.16


# Claims: C262, C264
def test_eval_record_trial_matrix_and_predictability() -> None:
    """Operate directly on EvalRecord(candidate, case, seed, split, score) matrices."""
    records = []
    # Candidate "steady": 7 cases pass all 5 seeds, 3 cases fail all 5 seeds
    for i in range(10):
        score = 1.0 if i < 7 else 0.0
        for s in range(5):
            records.append(EvalRecord("steady", f"case_{i}", s, "confirm", score))
    # Candidate "flaky": all 10 cases pass 3 of 5 seeds (60% mean, 0% consistent)
    for i in range(10):
        for s in range(5):
            records.append(EvalRecord("flaky", f"case_{i}", s, "confirm", 1.0 if s < 3 else 0.0))

    steady = reliability_from_records(records, candidate="steady", k=5)
    flaky = reliability_from_records(records, candidate="flaky", k=5)

    assert math.isclose(steady.mean_pass_rate, 0.70, abs_tol=1e-12)
    assert math.isclose(steady.pass_pow_k, 0.70, abs_tol=1e-12)
    assert math.isclose(steady.pass_at_k, 0.70, abs_tol=1e-12)
    assert math.isclose(steady.consistent_pass_share, 0.70, abs_tol=1e-12)
    assert math.isclose(steady.stochastic_share, 0.0, abs_tol=1e-12)

    assert math.isclose(flaky.mean_pass_rate, 0.60, abs_tol=1e-12)
    assert math.isclose(flaky.pass_pow_k, 0.0, abs_tol=1e-12)
    assert math.isclose(flaky.pass_at_k, 1.0, abs_tol=1e-12)
    assert math.isclose(flaky.consistent_pass_share, 0.0, abs_tol=1e-12)
    assert math.isclose(flaky.stochastic_share, 1.0, abs_tol=1e-12)

    # Optional predictability (confidence calibration + AUROC + Brier)
    conf = {f"case_{i}": (0.9 if i < 7 else 0.1) for i in range(10)}
    with_pred = reliability_from_records(records, candidate="steady", k=5, confidences=conf)
    assert with_pred.predictability is not None
    assert math.isclose(with_pred.predictability["p_auroc"], 1.0, abs_tol=1e-12)
    assert with_pred.predictability["p_cal"] >= 0.89
    assert with_pred.predictability["p_brier"] >= 0.98


# Claims: C262, C263
def test_exact_hypergeometric_edge_cases_and_fail_closed() -> None:
    """Exact edge cases c=0, c=n, n-c<k, c<k, and fail-closed on k>n, k<1, c<0, c>n, empty."""
    assert pass_at_k(n=5, c=0, k=3) == 0.0
    assert pass_at_k(n=5, c=5, k=3) == 1.0
    assert pass_at_k(n=5, c=3, k=3) == 1.0  # n - c = 2 < k = 3 -> guaranteed at least one pass
    assert math.isclose(pass_at_k(n=5, c=1, k=3), 1.0 - math.comb(4, 3) / math.comb(5, 3), abs_tol=1e-12)

    assert pass_pow_k(n=5, c=0, k=3) == 0.0
    assert pass_pow_k(n=5, c=2, k=3) == 0.0  # c < k -> impossible to pass k without replacement
    assert pass_pow_k(n=5, c=5, k=3) == 1.0
    assert math.isclose(pass_pow_k(n=5, c=4, k=3), math.comb(4, 3) / math.comb(5, 3), abs_tol=1e-12)
    assert math.isclose(pass_pow_k_plugin(n=5, c=4, k=3), 0.8**3, abs_tol=1e-12)

    # Fail closed on invalid inputs
    with pytest.raises(ValueError):
        pass_at_k(n=3, c=2, k=4)
    with pytest.raises(ValueError):
        pass_pow_k(n=3, c=2, k=4)
    with pytest.raises(ValueError):
        pass_at_k(n=3, c=2, k=0)
    with pytest.raises(ValueError):
        pass_pow_k(n=3, c=-1, k=1)
    with pytest.raises(ValueError):
        pass_pow_k(n=3, c=4, k=1)
    with pytest.raises(ValueError):
        reliability_summary([], k=1)
    with pytest.raises(ValueError):
        reliability_summary([(4, 4)], k=5)
