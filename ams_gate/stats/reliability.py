"""Multi-trial agent reliability metrics (Module B2): exact pass@k, pass^k, consistent/stochastic split, and Rabanser summary.

Pure Python standard library (zero extra runtime dependencies).
Operates on raw `(n, c)` task-trial sequences or `EvalRecord` trial matrices.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

from ams_gate.contracts import EvalRecord


@dataclass(frozen=True)
class ReliabilitySummary:
    """Multi-trial reliability profile beside mean pass rate."""

    k: int
    n_tasks: int
    mean_pass_rate: float
    pass_at_k: float
    pass_pow_k: float
    pass_pow_k_plugin: float
    consistent_pass_share: float
    stochastic_share: float
    consistent_fail_share: float
    outcome_consistency: float
    predictability: dict[str, float] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _check_nck(n: int, c: int, k: int) -> None:
    if any(isinstance(v, bool) or not isinstance(v, int) for v in (n, c, k)):
        raise ValueError("n, c, and k must be integers")
    if n < 1:
        raise ValueError(f"n must be >= 1, got {n}")
    if c < 0 or c > n:
        raise ValueError(f"c must lie in [0, n], got c={c}, n={n}")
    if k < 1 or k > n:
        raise ValueError(f"k must lie in [1, n], got k={k}, n={n}")


def pass_at_k(n: int, c: int, k: int) -> float:
    """Exact unbiased estimator of pass@k: 1 - C(n - c, k) / C(n, k)."""
    _check_nck(n, c, k)
    if n - c < k:
        return 1.0
    return 1.0 - math.comb(n - c, k) / math.comb(n, k)


def pass_pow_k(n: int, c: int, k: int) -> float:
    """Exact unbiased without-replacement estimator of pass^k: C(c, k) / C(n, k) (Yao et al. 2024)."""
    _check_nck(n, c, k)
    if c < k:
        return 0.0
    return math.comb(c, k) / math.comb(n, k)


def pass_pow_k_plugin(n: int, c: int, k: int) -> float:
    """Plug-in task-level consistency estimator (c / n)^k."""
    _check_nck(n, c, k)
    return (c / n) ** k


def _ece(rates: list[float], confs: list[float], n_bins: int) -> float:
    bins: list[list[tuple[float, float]]] = [[] for _ in range(n_bins)]
    for c, y in zip(confs, rates):
        bins[min(n_bins - 1, int(c * n_bins))].append((c, y))
    t = len(rates)
    return sum((len(b) / t) * abs(sum(y for _, y in b) / len(b) - sum(x for x, _ in b) / len(b)) for b in bins if b)


def _auroc(rates: list[float], confs: list[float]) -> float:
    pos = [c for c, y in zip(confs, rates) if y >= 0.5]
    neg = [c for c, y in zip(confs, rates) if y < 0.5]
    if not pos or not neg:
        return 0.5
    wins = sum(1.0 if cp > cn else (0.5 if cp == cn else 0.0) for cp in pos for cn in neg)
    return wins / (len(pos) * len(neg))


def _predictability_metrics(rates: list[float], confs: list[float], n_bins: int = 10) -> dict[str, float]:
    """Rabanser et al. (2026) predictability metrics: calibration (1 - ECE), discrimination (AUROC), and Brier (1 - MSE)."""
    if len(rates) != len(confs):
        raise ValueError("confidences must match number of tasks")
    for c in confs:
        if isinstance(c, bool) or not isinstance(c, (int, float)) or not math.isfinite(float(c)) or not 0.0 <= c <= 1.0:
            raise ValueError(f"confidence must be finite in [0, 1], got {c!r}")
    brier_mse = sum((c - y) ** 2 for c, y in zip(confs, rates)) / len(rates)
    return {"p_cal": 1.0 - _ece(rates, confs, n_bins), "p_auroc": _auroc(rates, confs), "p_brier": 1.0 - brier_mse}


def reliability_summary(
    tasks: Sequence[tuple[int, int]],
    *,
    k: int,
    confidences: Sequence[float] | None = None,
) -> ReliabilitySummary:
    """Compute pass@k, pass^k, 2-number consistent/stochastic split, and Rabanser consistency/predictability."""
    if not tasks:
        raise ValueError("tasks must be non-empty")
    t = len(tasks)
    rates: list[float] = []
    at_k_vals: list[float] = []
    pow_k_vals: list[float] = []
    pow_plugin_vals: list[float] = []
    consistent_pass = 0
    stochastic = 0
    consistent_fail = 0

    for n, c in tasks:
        _check_nck(n, c, k)
        p = c / n
        rates.append(p)
        at_k_vals.append(pass_at_k(n, c, k))
        pow_k_vals.append(pass_pow_k(n, c, k))
        pow_plugin_vals.append(pass_pow_k_plugin(n, c, k))
        if c == n:
            consistent_pass += 1
        elif c == 0:
            consistent_fail += 1
        else:
            stochastic += 1

    outcome_consistency = sum((2.0 * p - 1.0) ** 2 for p in rates) / t
    pred = _predictability_metrics(rates, [float(x) for x in confidences]) if confidences is not None else None
    return ReliabilitySummary(
        k=int(k),
        n_tasks=t,
        mean_pass_rate=sum(rates) / t,
        pass_at_k=sum(at_k_vals) / t,
        pass_pow_k=sum(pow_k_vals) / t,
        pass_pow_k_plugin=sum(pow_plugin_vals) / t,
        consistent_pass_share=consistent_pass / t,
        stochastic_share=stochastic / t,
        consistent_fail_share=consistent_fail / t,
        outcome_consistency=outcome_consistency,
        predictability=pred,
    )


def _group_candidate_records(
    records: Sequence[EvalRecord], candidate: str, split: str | None
) -> dict[str, dict[int, float]]:
    by_case: dict[str, dict[int, float]] = {}
    for rec in records:
        if rec.candidate != candidate or (split is not None and rec.split != split):
            continue
        score = float(rec.score)
        if not math.isfinite(score):
            raise ValueError(f"non-finite score for case {rec.case!r}, seed {rec.seed}")
        case_seeds = by_case.setdefault(rec.case, {})
        if rec.seed in case_seeds:
            raise ValueError(f"duplicate record for candidate {candidate!r}, case {rec.case!r}, seed {rec.seed}")
        case_seeds[rec.seed] = score
    return by_case


def reliability_from_records(
    records: Sequence[EvalRecord],
    *,
    candidate: str,
    k: int,
    split: str | None = None,
    threshold: float = 0.5,
    confidences: Mapping[str, float] | None = None,
) -> ReliabilitySummary:
    """Aggregate an `EvalRecord` trial matrix for one candidate into a `ReliabilitySummary`."""
    by_case = _group_candidate_records(records, candidate, split)
    if not by_case:
        raise ValueError(f"no records found for candidate {candidate!r}")

    ordered_cases = sorted(by_case)
    tasks = [
        (len(by_case[case]), sum(1 for s in by_case[case].values() if s > threshold))
        for case in ordered_cases
    ]
    conf_list: list[float] | None = None
    if confidences is not None:
        missing = [c for c in ordered_cases if c not in confidences]
        if missing:
            raise ValueError(f"missing confidences for cases: {missing[:3]}")
        conf_list = [float(confidences[c]) for c in ordered_cases]
    return reliability_summary(tasks, k=k, confidences=conf_list)
