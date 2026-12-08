"""Bias-corrected LLM-judge calibration, PPI++, inter-rater agreement, and multi-judge panel diagnostics.

Pure Python standard library (zero third-party runtime dependencies).
Implements:
- Rogan-Gladen (1978) bias-corrected prevalence estimation with Lang-Reiczigel (2014) / Lee et al. (2025)
  finite-sample confidence intervals.
- Lee et al. (2025) Proposition 5.2 adaptive calibration allocation and Proposition 6.1 variance-superiority check.
- Angelopoulos, Duchi, and Zrnic (2023) PPI++ power-tuned mean estimator for target-drawn labeled sets.
- Binary Cohen's kappa, nominal/ordinal Krippendorff's alpha, repeated-run pairwise flip rate (Yagubyan 2026),
  and Kish effective vote count N_eff (Kohli 2026).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from statistics import NormalDist
from typing import Any

_STD_NORMAL = NormalDist()
DEFAULT_MIN_TPR = 0.80
DEFAULT_MIN_TNR = 0.80
DEFAULT_MIN_YOUDEN_SUM = 1.60


class CalibrationError(ValueError):
    """Raised when a judge fails calibration validity or floor checks (fail-closed)."""


@dataclass(frozen=True)
class RoganGladenResult:
    """Rogan-Gladen point estimate, Lang-Reiczigel finite-sample CI, and Proposition 6.1 switching diagnostics."""

    theta: float
    theta_raw: float
    ci_low: float
    ci_high: float
    ci_width: float
    raw_rate: float
    tpr: float
    tnr: float
    n: int
    m1: int
    m0: int
    alpha: float
    meets_floor: bool
    human_only_ci_width: float
    variance_superior: bool
    switch_to_human: bool
    switch_reasons: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        doc = asdict(self)
        doc["switch_reasons"] = list(self.switch_reasons)
        return doc


@dataclass(frozen=True)
class PPIResult:
    """PPI++ power-tuned mean estimate and confidence interval for target-drawn labeled slices."""

    theta: float
    ci_low: float
    ci_high: float
    se: float
    lam: float
    m: int
    n_unlabeled: int
    alpha: float
    classical_mean: float
    classical_se: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _z_crit(alpha: float) -> float:
    if not (isinstance(alpha, (int, float)) and not isinstance(alpha, bool) and 0.0 < alpha < 1.0):
        raise ValueError("alpha must lie in (0, 1)")
    return _STD_NORMAL.inv_cdf(1.0 - alpha / 2.0)


def _validate_binary(values: Sequence[Any], name: str) -> list[int]:
    if not values:
        raise ValueError(f"{name} must be non-empty")
    out: list[int] = []
    for x in values:
        if isinstance(x, bool):
            out.append(1 if x else 0)
        elif isinstance(x, (int, float)) and math.isfinite(float(x)) and x in (0, 1):
            out.append(int(x))
        else:
            raise ValueError(f"{name} must contain only binary 0/1 values, got {x!r}")
    return out


def _validate_finite(values: Sequence[Any], name: str) -> list[float]:
    if not values:
        raise ValueError(f"{name} must be non-empty")
    out: list[float] = []
    for x in values:
        if isinstance(x, bool):
            out.append(1.0 if x else 0.0)
        elif isinstance(x, (int, float)) and math.isfinite(float(x)):
            out.append(float(x))
        else:
            raise ValueError(f"{name} must contain finite numbers, got {x!r}")
    return out


def _wilson_width(p: float, n: int, z: float) -> float:
    """Width of the Wilson binomial confidence interval at rate p and sample size n."""
    if n < 1:
        return 1.0
    p_c = min(1.0, max(0.0, p))
    z2 = z * z
    denom = 1.0 + z2 / n
    rad = (z / denom) * math.sqrt(p_c * (1.0 - p_c) / n + z2 / (4.0 * n * n))
    lo = max(0.0, (p_c + z2 / (2.0 * n)) / denom - rad)
    hi = min(1.0, (p_c + z2 / (2.0 * n)) / denom + rad)
    return hi - lo


def _validate_rg_inputs(p_hat: float, n: int, q1: float, m1: int, q0: float, m0: int) -> None:
    if n < 1 or m1 < 1 or m0 < 1:
        raise ValueError("n, m1, and m0 must be positive integers")
    for val, name in ((p_hat, "p_hat"), (q1, "q1"), (q0, "q0")):
        if not (isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))):
            raise ValueError(f"{name} must be finite")
        if not 0.0 <= float(val) <= 1.0:
            raise ValueError(f"{name} must lie in [0, 1]")


def rogan_gladen_ci(
    p_hat: float,
    n: int,
    q1: float,
    m1: int,
    q0: float,
    m0: int,
    *,
    alpha: float = 0.05,
    min_tpr: float = DEFAULT_MIN_TPR,
    min_tnr: float = DEFAULT_MIN_TNR,
    min_youden_sum: float = DEFAULT_MIN_YOUDEN_SUM,
) -> RoganGladenResult:
    """Rogan-Gladen point estimate with Lang-Reiczigel finite-sample CI and Proposition 6.1 switching check."""
    _validate_rg_inputs(p_hat, n, q1, m1, q0, m0)
    z = _z_crit(alpha)
    youden_denom = q0 + q1 - 1.0
    if youden_denom <= 0.0:
        raise CalibrationError(f"uninformative judge: q0 + q1 = {q0 + q1:.4f} <= 1.0")
    if q1 < min_tpr:
        raise CalibrationError(f"judge sensitivity (TPR) {q1:.4f} is below configured floor {min_tpr:.4f}")
    if q0 < min_tnr:
        raise CalibrationError(f"judge specificity (TNR) {q0:.4f} is below configured floor {min_tnr:.4f}")

    theta_raw = (p_hat + q0 - 1.0) / youden_denom
    theta = min(1.0, max(0.0, theta_raw))

    z2 = z * z
    n_tilde = n + z2
    m0_tilde = m0 + 2.0
    m1_tilde = m1 + 2.0
    p_tilde = (n * p_hat + 0.5 * z2) / n_tilde
    q0_tilde = (m0 * q0 + 1.0) / m0_tilde
    q1_tilde = (m1 * q1 + 1.0) / m1_tilde
    denom_tilde = q0_tilde + q1_tilde - 1.0
    if denom_tilde <= 0.0:
        raise CalibrationError(f"adjusted judge uninformative: q0_tilde + q1_tilde = {q0_tilde + q1_tilde:.4f} <= 1.0")

    theta_tilde = (p_tilde + q0_tilde - 1.0) / denom_tilde
    v_p = p_tilde * (1.0 - p_tilde) / n_tilde
    v_0 = q0_tilde * (1.0 - q0_tilde) / m0_tilde
    v_1 = q1_tilde * (1.0 - q1_tilde) / m1_tilde
    d_shift = 2.0 * z2 * (-(1.0 - theta_tilde) * v_0 + theta_tilde * v_1)
    se_tilde = math.sqrt(v_p + ((1.0 - theta_tilde) ** 2) * v_0 + (theta_tilde**2) * v_1) / abs(denom_tilde)
    ci_low = max(0.0, min(1.0, theta_tilde + d_shift - z * se_tilde))
    ci_high = max(0.0, min(1.0, theta_tilde + d_shift + z * se_tilde))
    if ci_low > ci_high:
        ci_low, ci_high = ci_high, ci_low
    ci_width = ci_high - ci_low

    m_total = m0 + m1
    human_width = _wilson_width(theta, m_total, z)
    rg_var = (v_p + ((1.0 - theta) ** 2) * v_0 + (theta**2) * v_1) / (denom_tilde**2)
    human_var = max(theta * (1.0 - theta), 1e-12) / m_total
    variance_superior = rg_var <= human_var

    floor_tpr = max(DEFAULT_MIN_TPR, min_tpr)
    floor_tnr = max(DEFAULT_MIN_TNR, min_tnr)
    switch_reasons: list[str] = []
    if q1 < floor_tpr:
        switch_reasons.append(f"tpr_below_{floor_tpr:.2f}")
    if q0 < floor_tnr:
        switch_reasons.append(f"tnr_below_{floor_tnr:.2f}")
    if q0 + q1 < min_youden_sum:
        switch_reasons.append(f"youden_sum_below_{min_youden_sum:.2f}")
    if ci_width > human_width:
        switch_reasons.append("ci_wider_than_human")
    meets_floor = q1 >= floor_tpr and q0 >= floor_tnr and (q0 + q1) >= min_youden_sum
    return RoganGladenResult(
        theta=theta,
        theta_raw=theta_raw,
        ci_low=ci_low,
        ci_high=ci_high,
        ci_width=ci_width,
        raw_rate=float(p_hat),
        tpr=float(q1),
        tnr=float(q0),
        n=int(n),
        m1=int(m1),
        m0=int(m0),
        alpha=float(alpha),
        meets_floor=meets_floor,
        human_only_ci_width=human_width,
        variance_superior=variance_superior,
        switch_to_human=bool(switch_reasons),
        switch_reasons=tuple(switch_reasons),
    )


def judge_calibrate(
    y_cal: Sequence[Any],
    j_cal: Sequence[Any],
    j_test: Sequence[Any],
    *,
    alpha: float = 0.05,
    min_tpr: float = DEFAULT_MIN_TPR,
    min_tnr: float = DEFAULT_MIN_TNR,
    min_youden_sum: float = DEFAULT_MIN_YOUDEN_SUM,
) -> RoganGladenResult:
    """Compute judge TPR/TNR on a human-labeled calibration slice and calibrate test predictions."""
    y = _validate_binary(y_cal, "y_cal")
    j = _validate_binary(j_cal, "j_cal")
    jt = _validate_binary(j_test, "j_test")
    if len(y) != len(j):
        raise ValueError("y_cal and j_cal must have the same length")
    m1 = sum(1 for yi in y if yi == 1)
    m0 = len(y) - m1
    if m1 == 0 or m0 == 0:
        raise CalibrationError(f"calibration set must include both positive and negative labels (m1={m1}, m0={m0})")
    tp = sum(1 for yi, ji in zip(y, j) if yi == 1 and ji == 1)
    tn = sum(1 for yi, ji in zip(y, j) if yi == 0 and ji == 0)
    return rogan_gladen_ci(
        p_hat=sum(jt) / len(jt),
        n=len(jt),
        q1=tp / m1,
        m1=m1,
        q0=tn / m0,
        m0=m0,
        alpha=alpha,
        min_tpr=min_tpr,
        min_tnr=min_tnr,
        min_youden_sum=min_youden_sum,
    )


def optimal_calibration_split(
    total_budget: int,
    p_hat: float,
    q1: float,
    q0: float,
    *,
    n: int = 1000,
    m1_pilot: int = 10,
    m0_pilot: int = 10,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Lee et al. (2025) Proposition 5.2 adaptive calibration allocation: m0 / m1 ~= (1/p_tilde - 1) * sqrt(r_hat)."""
    if total_budget < 2:
        raise ValueError("total_budget must be at least 2")
    _validate_rg_inputs(p_hat, n, q1, m1_pilot, q0, m0_pilot)
    z = _z_crit(alpha)
    z2 = z * z
    p_tilde = (n * p_hat + 0.5 * z2) / (n + z2)
    q0_tilde = (m0_pilot * q0 + 1.0) / (m0_pilot + 2.0)
    q1_tilde = (m1_pilot * q1 + 1.0) / (m1_pilot + 2.0)
    error_ratio = (1.0 - q0_tilde) / (1.0 - q1_tilde)
    ratio_m0_to_m1 = (1.0 / p_tilde - 1.0) * math.sqrt(error_ratio)
    frac_m0 = ratio_m0_to_m1 / (1.0 + ratio_m0_to_m1)
    m0 = max(1, min(total_budget - 1, round(total_budget * frac_m0)))
    m1 = total_budget - m0
    return {
        "m0": m0,
        "m1": m1,
        "total_budget": int(total_budget),
        "p_tilde": p_tilde,
        "q0_tilde": q0_tilde,
        "q1_tilde": q1_tilde,
        "error_ratio": error_ratio,
        "ratio_m0_to_m1": ratio_m0_to_m1,
    }


def _sample_var(xs: list[float], mean: float) -> float:
    if len(xs) < 2:
        return 0.0
    return sum((x - mean) ** 2 for x in xs) / (len(xs) - 1)


def _sample_cov(xs: list[float], ys: list[float], mx: float, my: float) -> float:
    if len(xs) < 2:
        return 0.0
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (len(xs) - 1)


def ppi_pp_mean(
    y_lab: Sequence[Any],
    f_lab: Sequence[Any],
    f_unlab: Sequence[Any],
    *,
    alpha: float = 0.05,
    clip_unit: bool = False,
) -> PPIResult:
    """Angelopoulos, Duchi, and Zrnic (2023) PPI++ power-tuned mean estimator for target-drawn labeled slices."""
    y = _validate_finite(y_lab, "y_lab")
    fl = _validate_finite(f_lab, "f_lab")
    fu = _validate_finite(f_unlab, "f_unlab")
    if len(y) != len(fl):
        raise ValueError("y_lab and f_lab must have equal length")
    m = len(y)
    n_u = len(fu)
    if m < 2 or n_u < 2:
        raise ValueError("ppi_pp_mean requires at least 2 labeled and 2 unlabeled observations")
    z = _z_crit(alpha)

    my = sum(y) / m
    mfl = sum(fl) / m
    mfu = sum(fu) / n_u
    pooled_f = fl + fu
    mfp = sum(pooled_f) / len(pooled_f)
    var_f_pooled = _sample_var(pooled_f, mfp)
    cov_yf = _sample_cov(y, fl, my, mfl)

    if var_f_pooled <= 1e-15:
        lam = 0.0
    else:
        lam = cov_yf / ((1.0 + m / n_u) * var_f_pooled)

    residuals = [yi - lam * fi for yi, fi in zip(y, fl)]
    mean_res = sum(residuals) / m
    theta_raw = lam * mfu + mean_res
    var_unlab = (lam * lam) * _sample_var(fu, mfu) / n_u
    var_rect = _sample_var(residuals, mean_res) / m
    se = math.sqrt(max(0.0, var_unlab + var_rect))

    classical_se = math.sqrt(max(0.0, _sample_var(y, my) / m))
    lo = theta_raw - z * se
    hi = theta_raw + z * se
    theta = theta_raw
    if clip_unit:
        theta = max(0.0, min(1.0, theta))
        lo = max(0.0, min(1.0, lo))
        hi = max(0.0, min(1.0, hi))
    return PPIResult(
        theta=theta,
        ci_low=lo,
        ci_high=hi,
        se=se,
        lam=lam,
        m=m,
        n_unlabeled=n_u,
        alpha=float(alpha),
        classical_mean=my,
        classical_se=classical_se,
    )


def select_calibration_regime(
    *,
    q1_cal: float,
    q0_cal: float,
    q1_audit: float | None = None,
    q0_audit: float | None = None,
    m_audit: int = 0,
    min_audit_n: int = 30,
    shift_threshold: float = 0.08,
    min_tpr: float = DEFAULT_MIN_TPR,
    min_tnr: float = DEFAULT_MIN_TNR,
    min_youden_sum: float = DEFAULT_MIN_YOUDEN_SUM,
    ci_width: float | None = None,
    human_ci_width: float | None = None,
) -> dict[str, Any]:
    """Select between rogan-gladen, ppi, and human-only using Switching Values #1 and #2."""
    reasons: list[str] = []
    if q1_cal < min_tpr or q0_cal < min_tnr or (q0_cal + q1_cal) < min_youden_sum:
        reasons.append("judge_below_floor")
    if ci_width is not None and human_ci_width is not None and ci_width > human_ci_width:
        reasons.append("ci_wider_than_human")
    if reasons:
        return {"recommended": "human-only", "reasons": reasons}

    if q1_audit is not None and q0_audit is not None and m_audit >= min_audit_n:
        dq1 = abs(q1_audit - q1_cal)
        dq0 = abs(q0_audit - q0_cal)
        if dq1 > shift_threshold or dq0 > shift_threshold:
            return {
                "recommended": "ppi",
                "reasons": [f"conditional_error_shift(dq1={dq1:.3f},dq0={dq0:.3f})"],
            }
    return {"recommended": "rogan-gladen", "reasons": ["conditional_invariance_ok"]}


def cohen_kappa(y1: Sequence[Any], y2: Sequence[Any]) -> float:
    """Binary Cohen's chance-corrected agreement kappa."""
    a = _validate_binary(y1, "y1")
    b = _validate_binary(y2, "y2")
    if len(a) != len(b):
        raise ValueError("y1 and y2 must have equal length")
    n = len(a)
    p_o = sum(1 for x, y in zip(a, b) if x == y) / n
    p1 = sum(a) / n
    p2 = sum(b) / n
    p_e = p1 * p2 + (1.0 - p1) * (1.0 - p2)
    if abs(1.0 - p_e) < 1e-15:
        return 1.0 if abs(1.0 - p_o) < 1e-15 else 0.0
    return (p_o - p_e) / (1.0 - p_e)


def _metric_matrix(categories: list[Any], counts: dict[Any, float], level: str) -> dict[tuple[Any, Any], float]:
    """Pairwise squared distance delta^2(c, k) for Krippendorff's alpha (nominal or ordinal)."""
    dist: dict[tuple[Any, Any], float] = {}
    if level == "nominal":
        for c in categories:
            for k in categories:
                dist[(c, k)] = 0.0 if c == k else 1.0
        return dist
    if level != "ordinal":
        raise ValueError(f"level must be 'nominal' or 'ordinal', got {level!r}")
    ordered = sorted(categories)
    prefix = [0.0]
    for cat in ordered:
        prefix.append(prefix[-1] + counts[cat])
    idx = {cat: i for i, cat in enumerate(ordered)}
    for c in ordered:
        ic = idx[c]
        for k in ordered:
            ik = idx[k]
            lo, hi = (ic, ik) if ic <= ik else (ik, ic)
            if lo == hi:
                dist[(c, k)] = 0.0
            else:
                between = prefix[hi + 1] - prefix[lo] - 0.5 * (counts[ordered[lo]] + counts[ordered[hi]])
                dist[(c, k)] = between * between
    return dist


def _observed_disagreement(units: list[list[Any]], dist: dict[tuple[Any, Any], float], n_total: int) -> float:
    d_obs = 0.0
    for vals in units:
        unit_sum = sum(dist[(a, b)] for a in vals for b in vals if a != b)
        d_obs += unit_sum / (len(vals) - 1)
    return d_obs / n_total


def _collect_units(ratings: Sequence[Sequence[Any]]) -> list[list[Any]]:
    if len(ratings) < 2:
        raise ValueError("krippendorff_alpha requires at least 2 raters")
    n_items = len(ratings[0])
    if n_items == 0 or any(len(r) != n_items for r in ratings):
        raise ValueError("all raters must have equal non-empty item length")
    units = [[r[j] for r in ratings if r[j] is not None] for j in range(n_items)]
    units = [u for u in units if len(u) >= 2]
    if not units:
        raise ValueError("no item has at least 2 non-missing ratings")
    return units


def _expected_disagreement(categories: list[Any], counts: Counter[Any], dist: dict[tuple[Any, Any], float], n_total: int) -> float:
    total = 0.0
    for c in categories:
        for k in categories:
            if c != k:
                total += counts[c] * counts[k] * dist[(c, k)]
    return total / (n_total * (n_total - 1))


def krippendorff_alpha(ratings: Sequence[Sequence[Any]], *, level: str = "nominal") -> float:
    """Krippendorff's alpha across R >= 2 raters and N items (supports None for missing ratings)."""
    units = _collect_units(ratings)
    counts: Counter[Any] = Counter()
    for vals in units:
        counts.update(vals)
    categories = list(counts.keys())
    if len(categories) == 1:
        return 1.0
    n_total = sum(counts.values())
    dist = _metric_matrix(categories, {k: float(v) for k, v in counts.items()}, level)
    d_obs = _observed_disagreement(units, dist, n_total)
    d_exp = _expected_disagreement(categories, counts, dist, n_total)
    return 1.0 if d_exp <= 1e-15 else 1.0 - d_obs / d_exp


def pairwise_flip_rate(trials: Sequence[Sequence[Any]]) -> dict[str, Any]:
    """Repeated-run pairwise flip rate per item and summary (Yagubyan 2026)."""
    if not trials:
        raise ValueError("trials must be non-empty")
    per_item: list[float] = []
    for idx, seq in enumerate(trials):
        k = len(seq)
        if k < 2:
            raise ValueError(f"item {idx} needs at least 2 repeated trials, got {k}")
        counts = Counter(seq)
        same_pairs = sum(c * (c - 1) for c in counts.values())
        flip = 1.0 - same_pairs / (k * (k - 1))
        per_item.append(flip)
    mean_flip = sum(per_item) / len(per_item)
    above_20 = sum(1 for f in per_item if f > 0.20) / len(per_item)
    return {
        "n_items": len(per_item),
        "mean_flip_rate": mean_flip,
        "max_flip_rate": max(per_item),
        "share_above_20pct": above_20,
        "per_item": per_item,
    }


def _pearson(xs: list[float], ys: list[float]) -> float:
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    dx = [x - mx for x in xs]
    dy = [y - my for y in ys]
    vx = sum(a * a for a in dx)
    vy = sum(b * b for b in dy)
    if vx <= 1e-15 or vy <= 1e-15:
        return 1.0 if vx <= 1e-15 and vy <= 1e-15 and abs(mx - my) < 1e-15 else 0.0
    return max(-1.0, min(1.0, sum(a * b for a, b in zip(dx, dy)) / math.sqrt(vx * vy)))


def _max_eigenvalue(mat: list[list[float]], iters: int = 100) -> float:
    """Power iteration for largest eigenvalue of a symmetric PSD correlation matrix."""
    k = len(mat)
    vec = [1.0 / math.sqrt(k)] * k
    eig = 1.0
    for _ in range(iters):
        nxt = [sum(mat[i][j] * vec[j] for j in range(k)) for i in range(k)]
        norm = math.sqrt(sum(v * v for v in nxt))
        if norm <= 1e-15:
            return 1.0
        vec = [v / norm for v in nxt]
        eig = sum(vec[i] * sum(mat[i][j] * vec[j] for j in range(k)) for i in range(k))
    return max(1.0, eig)


def _pairwise_correlations(vectors: list[list[float]]) -> tuple[list[list[float]], list[float]]:
    k = len(vectors)
    corr = [[1.0 if i == j else 0.0 for j in range(k)] for i in range(k)]
    pair_corrs: list[float] = []
    for i in range(k):
        for j in range(i + 1, k):
            r = _pearson(vectors[i], vectors[j])
            corr[i][j] = r
            corr[j][i] = r
            pair_corrs.append(r)
    return corr, pair_corrs


def kish_effective_votes(
    judge_votes: Sequence[Sequence[Any]],
    *,
    gold: Sequence[Any] | None = None,
    min_effective_votes: float = 3.0,
) -> dict[str, Any]:
    """Kish effective vote count N_eff = k / (1 + (k - 1) * phi_bar) and eigenvalue check (Kohli 2026)."""
    k = len(judge_votes)
    if k < 2:
        raise ValueError("kish_effective_votes requires at least 2 judges")
    n = len(judge_votes[0])
    if n < 2 or any(len(v) != n for v in judge_votes):
        raise ValueError("every judge must have equal length >= 2")

    if gold is not None:
        if len(gold) != n:
            raise ValueError("gold labels must match judge vote length")
        vectors = [[1.0 if vote != g else 0.0 for vote, g in zip(j_votes, gold)] for j_votes in judge_votes]
    else:
        vectors = [_validate_finite(j_votes, f"judge_{i}") for i, j_votes in enumerate(judge_votes)]

    corr, pair_corrs = _pairwise_correlations(vectors)
    phi_bar = sum(pair_corrs) / len(pair_corrs)
    denom = 1.0 + (k - 1) * phi_bar
    n_eff = float(k) if denom <= 1e-12 else min(float(k), float(k) / denom)
    n_eff_eigen = float(k) / _max_eigenvalue(corr)
    return {
        "k": k,
        "n_items": n,
        "mean_pairwise_phi": phi_bar,
        "n_eff": n_eff,
        "n_eff_eigen": n_eff_eigen,
        "collapsed": n_eff < min_effective_votes,
        "drop_panel_recommended": k >= 5 and n_eff < 2.5,
        "min_effective_votes": float(min_effective_votes),
    }


def _run_cli_mode(args: argparse.Namespace, data: dict[str, Any]) -> tuple[dict[str, Any], int]:
    if args.mode == "ppi":
        res = ppi_pp_mean(data["y_lab"], data["f_lab"], data["f_unlab"], alpha=args.alpha)
        return res.to_dict(), 0
    if args.mode == "panel":
        out = kish_effective_votes(data["judge_votes"], gold=data.get("gold"))
        return out, 10 if out["collapsed"] else 0
    if "y_cal" in data and "j_cal" in data and "j_test" in data:
        res_rg = judge_calibrate(
            data["y_cal"], data["j_cal"], data["j_test"],
            alpha=args.alpha, min_tpr=args.min_tpr, min_tnr=args.min_tnr,
        )
    else:
        res_rg = rogan_gladen_ci(
            p_hat=float(data["p_hat"]), n=int(data["n"]), q1=float(data["q1"]), m1=int(data["m1"]),
            q0=float(data["q0"]), m0=int(data["m0"]),
            alpha=args.alpha, min_tpr=args.min_tpr, min_tnr=args.min_tnr,
        )
    out = res_rg.to_dict()
    if args.budget:
        out["allocation"] = optimal_calibration_split(
            args.budget, res_rg.raw_rate, res_rg.tpr, res_rg.tnr,
            n=res_rg.n, m1_pilot=res_rg.m1, m0_pilot=res_rg.m0, alpha=args.alpha,
        )
    return out, 10 if res_rg.switch_to_human else 0


def cli_judge_cal(argv: list[str]) -> int:
    """CLI entry point for `ams-gate judge-cal`."""
    ap = argparse.ArgumentParser(prog="ams-gate judge-cal", description="Bias-corrected judge calibration and diagnostics.")
    ap.add_argument("--input", required=True, help="JSON file with calibration/test arrays or summary counts")
    ap.add_argument("--mode", choices=("rogan-gladen", "ppi", "panel"), default="rogan-gladen")
    ap.add_argument("--alpha", type=float, default=0.05)
    ap.add_argument("--min-tpr", type=float, default=DEFAULT_MIN_TPR)
    ap.add_argument("--min-tnr", type=float, default=DEFAULT_MIN_TNR)
    ap.add_argument("--budget", type=int, help="Optional total label budget for Proposition 5.2 split")
    ap.add_argument("--json", action="store_true", help="Print JSON only")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 2
    try:
        with open(args.input, encoding="utf-8") as f:
            data = json.load(f)
        out, rc = _run_cli_mode(args, data)
    except CalibrationError as e:
        err = {"error": str(e), "status": "calibration_failed"}
        print(json.dumps(err, sort_keys=True, allow_nan=False))
        if not args.json:
            print(f"ams-gate judge-cal: {e}", file=sys.stderr)
        return 15
    except (OSError, KeyError, TypeError, ValueError) as e:
        print(f"ams-gate judge-cal: {e}", file=sys.stderr)
        return 2
    print(json.dumps(out, sort_keys=True, allow_nan=False))
    if not args.json and "theta" in out:
        print(
            f"theta {out['theta']:.4f}  CI [{out['ci_low']:.4f}, {out['ci_high']:.4f}]  mode {args.mode}",
            file=sys.stderr,
        )
    return rc
