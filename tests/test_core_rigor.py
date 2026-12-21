"""Red-first tests for @copyconstruct eval rigor gates in ams_gate/stats/core.py: wilcoxon_tost, holm, benjamini_hochberg."""

from __future__ import annotations

import math

import pytest

from ams_gate.stats.core import benjamini_hochberg, holm, wilcoxon_tost


# Claims: C266
def test_holm_exact_values_ordering_and_boundaries() -> None:
    """Exact Holm-Bonferroni step-down adjusted p-values, original order preserved, boundary fail-closed."""
    assert holm([]) == []
    assert holm([0.0]) == [0.0]
    assert holm([1.0]) == [1.0]

    # Classic textbook example: raw = [0.01, 0.04, 0.03, 0.005]
    # Sorted: 0.005 (*4=0.02), 0.01 (*3=0.03), 0.03 (*2=0.06), 0.04 (*1=0.04 -> enforced monotone max=0.06)
    raw = [0.01, 0.04, 0.03, 0.005]
    adj = holm(raw)
    expected = [0.03, 0.06, 0.06, 0.02]
    assert len(adj) == len(expected)
    for a, e in zip(adj, expected):
        assert math.isclose(a, e, abs_tol=1e-12)

    # Monotone ordering in sorted order and capped at 1.0
    big = [0.4, 0.6, 0.02]
    adj_big = holm(big)
    assert adj_big == [0.8, 0.8, 0.06]
    assert all(0.0 <= p <= 1.0 for p in adj_big)

    # Fail closed on NaN, inf, or out-of-range p-values
    for bad in ([float("nan")], [float("inf")], [-0.01], [1.01]):
        with pytest.raises(ValueError):
            holm(bad)


# Claims: C266
def test_benjamini_hochberg_exact_values_ordering_and_boundaries() -> None:
    """Exact Benjamini-Hochberg step-up FDR q-values, original order preserved, boundary fail-closed."""
    assert benjamini_hochberg([]) == []
    assert benjamini_hochberg([0.0]) == [0.0]
    assert benjamini_hochberg([1.0]) == [1.0]

    # Raw = [0.01, 0.04, 0.03, 0.005], m = 4
    # Sorted: (1) 0.005*4/1=0.02, (2) 0.01*4/2=0.02, (3) 0.03*4/3=0.04, (4) 0.04*4/4=0.04
    raw = [0.01, 0.04, 0.03, 0.005]
    adj = benjamini_hochberg(raw)
    expected = [0.02, 0.04, 0.04, 0.02]
    for a, e in zip(adj, expected):
        assert math.isclose(a, e, abs_tol=1e-12)

    # Step-up monotonicity enforcement: p=(0.01, 0.02, 0.021) -> m=3: (0.03, 0.03, 0.021 -> all min from right = 0.021)
    raw2 = [0.021, 0.01, 0.02]
    adj2 = benjamini_hochberg(raw2)
    assert all(math.isclose(a, 0.021, abs_tol=1e-12) for a in adj2)

    # Fail closed on NaN, inf, or out-of-range
    for bad in ([float("nan")], [float("-inf")], [-1e-9], [1.5]):
        with pytest.raises(ValueError):
            benjamini_hochberg(bad)


# Claims: C265
def test_wilcoxon_tost_three_way_separation_and_hl_ci() -> None:
    """Exact Wilcoxon TOST cleanly separates BETTER, WORSE, PARITY, and INCONCLUSIVE with 90% Hodges-Lehmann CI."""
    base = [0.50 + 0.01 * i for i in range(12)]

    # BETTER: clear positive shift > margin
    better = [b + 0.15 for b in base]
    res_b = wilcoxon_tost(base, better, margin=0.05, alpha=0.05)
    assert res_b["verdict"] == "BETTER"
    assert res_b["ci90_low"] > 0.05
    assert res_b["hl_estimate"] > 0.14

    # WORSE: clear negative shift < -margin
    worse = [b - 0.15 for b in base]
    res_w = wilcoxon_tost(base, worse, margin=0.05, alpha=0.05)
    assert res_w["verdict"] == "WORSE"
    assert res_w["ci90_high"] < -0.05
    assert res_w["hl_estimate"] < -0.14

    # PARITY: tiny differences strictly inside [-margin, +margin] with enough pairs
    parity = [b + (0.002 if i % 2 == 0 else -0.002) for i, b in enumerate(base)]
    res_p = wilcoxon_tost(base, parity, margin=0.05, alpha=0.05)
    assert res_p["verdict"] == "PARITY"
    assert res_p["ci90_low"] > -0.05 and res_p["ci90_high"] < 0.05
    assert res_p["p_tost"] < 0.05

    # INCONCLUSIVE: noisy differences spanning outside margin, not significantly > 0 or < 0
    noisy = [b + (0.12 if i % 2 == 0 else -0.10) for i, b in enumerate(base)]
    res_i = wilcoxon_tost(base, noisy, margin=0.05, alpha=0.05)
    assert res_i["verdict"] == "INCONCLUSIVE"
    assert res_i["p_tost"] >= 0.05

    # All-zero differences with sufficient n: PARITY (trivially within margin)
    res_zero = wilcoxon_tost(base, list(base), margin=0.05, alpha=0.05)
    assert res_zero["verdict"] == "PARITY"
    assert res_zero["hl_estimate"] == 0.0

    # Invalid inputs fail closed
    with pytest.raises(ValueError):
        wilcoxon_tost([1.0, 2.0], [1.0], margin=0.05)
    with pytest.raises(ValueError):
        wilcoxon_tost([1.0, 2.0], [1.0, 2.0], margin=0.0)
    with pytest.raises(ValueError):
        wilcoxon_tost([1.0, float("nan")], [1.0, 2.0], margin=0.05)
