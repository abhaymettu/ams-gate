"""Statistics behind the gate (DESIGN 2.3 to 2.6): quantiles, clustered SE, confidence sequence, Kelley shrinkage.

Stdlib and numpy only. The Student-t quantile inverts the t CDF, written through the regularized incomplete beta
function (continued fraction, modified Lentz).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from functools import lru_cache
from statistics import NormalDist
from typing import Any

import numpy as np

_STD_NORMAL = NormalDist()


def norm_ppf(p: float) -> float:
    """Standard normal quantile."""
    return _STD_NORMAL.inv_cdf(p)


def norm_cdf(x: float) -> float:
    return _STD_NORMAL.cdf(x)


def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction for the incomplete beta function (modified Lentz)."""
    tiny, eps = 1e-300, 1e-15
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 1000):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            return h
    raise ArithmeticError("incomplete beta continued fraction did not converge")


def betainc(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta I_x(a, b)."""
    if not 0.0 <= x <= 1.0:
        raise ValueError("x must be in [0, 1]")
    if x in (0.0, 1.0):
        return x
    log_front = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x)
    if x < (a + 1.0) / (a + b + 2.0):
        return math.exp(log_front) * _betacf(a, b, x) / a
    return 1.0 - math.exp(log_front) * _betacf(b, a, 1.0 - x) / b


def t_cdf(x: float, df: float) -> float:
    """Student-t CDF with `df` degrees of freedom."""
    if df <= 0:
        raise ValueError("df must be positive")
    tail = 0.5 * betainc(df / 2.0, 0.5, df / (df + x * x))
    return 1.0 - tail if x > 0 else tail


def t_ppf(p: float, df: float) -> float:
    """Student-t quantile: bisection to bracket, then Newton steps on the CDF, to about 1e-12."""
    if not 0.0 < p < 1.0:
        raise ValueError("p must be in (0, 1)")
    if df <= 0:
        raise ValueError("df must be positive")
    if p == 0.5:
        return 0.0
    if p < 0.5:
        return -t_ppf(1.0 - p, df)
    lo, hi = 0.0, max(1.0, norm_ppf(p))
    while t_cdf(hi, df) < p:
        lo, hi = hi, 2.0 * hi
    x = 0.5 * (lo + hi)
    log_c = math.lgamma((df + 1) / 2) - math.lgamma(df / 2) - 0.5 * math.log(df * math.pi)
    for _ in range(200):
        f = t_cdf(x, df) - p
        if f > 0:
            hi = x
        else:
            lo = x
        dens = math.exp(log_c - (df + 1) / 2 * math.log1p(x * x / df))
        step = x - f / dens
        x_new = step if lo < step < hi else 0.5 * (lo + hi)
        if abs(x_new - x) < 1e-13 * max(1.0, abs(x)):
            return x_new
        x = x_new
    return x


def t_isf(p: float, df: float) -> float:
    """Student-t upper quantile from a tail probability p in (0, 0.5]: the x >= 0 with P(T > x) = p. Works on the
    tail itself (bracket by doubling, then safeguarded Newton steps), so it stays accurate for tiny p where
    t_ppf(1 - p) would round to 1."""
    if not 0.0 < p <= 0.5:
        raise ValueError("p must be in (0, 0.5]")
    if df <= 0:
        raise ValueError("df must be positive")
    if p == 0.5:
        return 0.0

    def tail(x: float) -> float:
        return 0.5 * betainc(df / 2.0, 0.5, df / (df + x * x))

    log_c = math.lgamma((df + 1) / 2) - math.lgamma(df / 2) - 0.5 * math.log(df * math.pi)
    lo, hi = 0.0, 1.0
    while tail(hi) > p:
        lo, hi = hi, 2.0 * hi
    x = 0.5 * (lo + hi)
    for _ in range(200):
        f = tail(x) - p
        if f > 0:
            lo = x
        else:
            hi = x
        dens = math.exp(log_c - (df + 1) / 2 * math.log1p(x * x / df))
        step = x + f / dens
        x_new = step if lo < step < hi else 0.5 * (lo + hi)
        if abs(x_new - x) < 1e-13 * max(1.0, abs(x)):
            return x_new
        x = x_new
    return x


def fixed_power(delta: float, se: float, alpha: float, min_gain: float = 0.0) -> float:
    """Analytic fixed-mode power (DESIGN 2.5): P(ACCEPT) = 1 - Phi(z_{1-alpha} - (delta - min_gain) / SE)."""
    return 1.0 - norm_cdf(norm_ppf(1.0 - alpha) - (delta - min_gain) / se)


def n_clusters(case_idx: np.ndarray) -> int:
    """Number of distinct cases among the pairs."""
    return int(np.unique(case_idx).size)


_SE_ULPS = 64.0  # multiples of machine epsilon times max|d| treated as rounding, not variance


def clustered_se(d: np.ndarray, case_idx: np.ndarray) -> float:
    """Case-clustered SE of mean(d) with the CR1 small-sample factor (DESIGN 2.3):
    se^2 = C / (C - 1) * sum_c (sum_{i in c} (d_i - mean))^2 / n^2, C distinct cases; inf when C < 2."""
    n = d.size
    if n == 0:
        raise ValueError("no pairs")
    c = n_clusters(case_idx)
    if c < 2:
        return math.inf
    resid = d - d.mean()
    sums = np.bincount(case_idx, weights=resid)
    se = float(math.sqrt(float(np.dot(sums, sums)) * c / (c - 1)) / n)
    # Rounding floor: tied non-dyadic floats leave ~1 ULP residue in d - mean(d); below it the pairs are ties (se 0).
    return 0.0 if se <= _SE_ULPS * np.finfo(float).eps * float(np.abs(d).max()) else se


def cs_radius_factor(t: np.ndarray | float, alpha: float, t_star: int) -> np.ndarray | float:
    """Waudby-Smith et al. (2024) asymptotic CS, two-sided at 1 - 2 alpha: radius = sd_t * factor(t), with
    factor(t) = sqrt( 2 (t r^2 + 1) / (t^2 r^2) * log( sqrt(t r^2 + 1) / (2 alpha) ) ) and r^2 tuned to t_star."""
    la = math.log(2.0 * alpha)
    r2 = (-2.0 * la + math.log(-2.0 * la + 1.0)) / t_star
    t = np.asarray(t, dtype=float)
    tr = t * r2 + 1.0
    out = np.sqrt(2.0 * tr / (t * t * r2) * (0.5 * np.log(tr) - la))
    return float(out) if out.ndim == 0 else out


def cs_radius(se: float, t: int, alpha: float, t_star: int) -> float:
    """Radius of the sequential bound at t pairs, from the clustered SE: sd_t = se_t * sqrt(t)."""
    return se * math.sqrt(t) * float(cs_radius_factor(t, alpha, t_star))


@lru_cache(maxsize=4096)
def _log_norm_sf(k: float) -> float:
    """log P(Z > k), accurate past the point where erfc underflows (asymptotic series for k > 30)."""
    if k <= 30.0:
        return math.log(0.5 * math.erfc(k / math.sqrt(2.0)))
    inv = 1.0 / (k * k)
    return -0.5 * k * k - math.log(k) - 0.5 * math.log(2.0 * math.pi) + math.log1p(-inv + 3 * inv**2 - 15 * inv**3)


def _log_t_sf(x: float, df: float) -> float:
    """log P(T > x) for x >= 0, in log space so tiny tails do not underflow."""
    a, b, z = df / 2.0, 0.5, df / (df + x * x)
    if z >= (a + 1.0) / (a + b + 2.0):
        return math.log(0.5 * betainc(a, b, z))
    log_front = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(z) + b * math.log1p(-z)
    return math.log(0.5) + log_front + math.log(_betacf(a, b, z)) - math.log(a)


def cluster_critical(k: float, n_clusters: int) -> float:
    """Map a normal critical value k to the Student-t with C - 1 degrees of freedom at the same tail probability
    (DESIGN 2.5): the clustered SE from C cases has C - 1 degrees of freedom, so a z boundary undercovers when C is
    small. Tends to k as C grows. Solved in log space, so large k (early looks with a large max_pairs) stays finite."""
    if n_clusters < 2:
        return math.inf
    df = n_clusters - 1
    target = _log_norm_sf(k)
    if target > -600.0:
        return t_isf(math.exp(target), df)
    lo, hi = k, 2.0 * k  # the t quantile is at least the normal one
    while _log_t_sf(hi, df) > target:
        lo, hi = hi, 2.0 * hi
        if hi > 1e300:
            return math.inf
    for _ in range(200):  # bisection on log x: the log tail is smooth and monotone there
        mid = math.sqrt(lo * hi)
        if _log_t_sf(mid, df) > target:
            lo = mid
        else:
            hi = mid
        if hi - lo <= 1e-13 * hi:
            break
    return 0.5 * (lo + hi)


def reliability(tau2: float, se: float) -> float:
    """tau2 / (tau2 + se^2), and 1 when both are 0 (DESIGN 2.6)."""
    den = tau2 + se * se
    return 1.0 if den == 0.0 else tau2 / den


def kelley_shrink(gain: float, se: float, mu0: float, tau2: float) -> tuple[float, float]:
    """Kelley's formula: returns (reliability, mu0 + reliability * (gain - mu0))."""
    rel = reliability(tau2, se)
    return rel, mu0 + rel * (gain - mu0)


def prior_from(gains: Sequence[float], ses: Sequence[float]) -> tuple[float, float]:
    """Method-of-moments prior on true gains from a loop's history (DESIGN 2.6).

    mu0 = mean(gains); tau2 = max(0, var(gains) - mean(se^2)) with ddof 0; tau2 = 0 for fewer than 2 gains.
    """
    g = np.asarray(gains, dtype=float)
    s = np.asarray(ses, dtype=float)
    if g.ndim != 1 or s.shape != g.shape:
        raise ValueError("gains and ses must be 1-D sequences of equal length")
    if g.size == 0:
        raise ValueError("prior_from needs at least one gain")
    if not (np.all(np.isfinite(g)) and np.all(np.isfinite(s))) or np.any(s < 0):
        raise ValueError("gains must be finite and ses finite and non-negative")
    mu0 = float(g.mean())
    if g.size < 2:
        return mu0, 0.0
    return mu0, max(0.0, float(g.var(ddof=0)) - float(np.mean(s * s)))


def _validate_pvals(pvals: Sequence[float]) -> list[float]:
    out: list[float] = []
    for p in pvals:
        if isinstance(p, bool) or not isinstance(p, (int, float)) or not math.isfinite(float(p)):
            raise ValueError(f"p-value must be finite in [0, 1], got {p!r}")
        fp = float(p)
        if not 0.0 <= fp <= 1.0:
            raise ValueError(f"p-value must lie in [0, 1], got {fp!r}")
        out.append(fp)
    return out


def holm(pvals: Sequence[float]) -> list[float]:
    """Holm-Bonferroni step-down adjusted p-values (FWER control), preserving input order."""
    ps = _validate_pvals(pvals)
    m = len(ps)
    if m == 0:
        return []
    order = sorted(range(m), key=lambda i: ps[i])
    adj = [0.0] * m
    running = 0.0
    for rank, idx in enumerate(order):
        running = max(running, (m - rank) * ps[idx])
        adj[idx] = min(1.0, running)
    return adj


def benjamini_hochberg(pvals: Sequence[float]) -> list[float]:
    """Benjamini-Hochberg step-up adjusted q-values (FDR control), preserving input order."""
    ps = _validate_pvals(pvals)
    m = len(ps)
    if m == 0:
        return []
    order = sorted(range(m), key=lambda i: ps[i])
    adj = [0.0] * m
    running = 1.0
    for rank in range(m - 1, -1, -1):
        idx = order[rank]
        running = min(running, ps[idx] * m / (rank + 1))
        adj[idx] = min(1.0, running)
    return adj


def _midranks(abs_vals: list[float]) -> tuple[list[float], list[int]]:
    """1-based average ranks for positive absolute values and tie group sizes."""
    n = len(abs_vals)
    order = sorted(range(n), key=lambda i: abs_vals[i])
    ranks = [0.0] * n
    ties: list[int] = []
    i = 0
    while i < n:
        j = i + 1
        while j < n and abs_vals[order[j]] == abs_vals[order[i]]:
            j += 1
        avg_rank = 0.5 * (i + 1 + j)
        for k in range(i, j):
            ranks[order[k]] = avg_rank
        if j - i > 1:
            ties.append(j - i)
        i = j
    return ranks, ties


def _wilcoxon_sf_exact_dp(doubled_ranks: list[int], target_doubled: int) -> float:
    """Exact upper-tail P(2*W+ >= target_doubled) under symmetric signs via subset-sum DP."""
    total = sum(doubled_ranks)
    counts = [0] * (total + 1)
    counts[0] = 1
    running_max = 0
    for r in doubled_ranks:
        for s in range(running_max, -1, -1):
            if counts[s]:
                counts[s + r] += counts[s]
        running_max += r
    tail = sum(counts[s] for s in range(max(0, target_doubled), total + 1))
    return tail / float(1 << len(doubled_ranks))


def _wilcoxon_greater_p(diffs: list[float], shift: float) -> float:
    """One-sided Wilcoxon signed-rank p-value for H0: median(diffs) <= shift vs H1: > shift."""
    shifted = [d - shift for d in diffs if abs(d - shift) > 1e-15]
    n = len(shifted)
    if n == 0:
        return 1.0
    ranks, ties = _midranks([abs(z) for z in shifted])
    w_plus = sum(r for z, r in zip(shifted, ranks) if z > 0.0)
    if n <= 25:
        doubled = [round(2.0 * r) for r in ranks]
        return _wilcoxon_sf_exact_dp(doubled, round(2.0 * w_plus))
    mean_w = n * (n + 1) / 4.0
    tie_corr = sum(t * t * t - t for t in ties) / 48.0
    var_w = n * (n + 1) * (2 * n + 1) / 24.0 - tie_corr
    if var_w <= 1e-15:
        return 0.0 if w_plus > mean_w else 1.0
    z_stat = (w_plus - 0.5 - mean_w) / math.sqrt(var_w)
    return 1.0 - norm_cdf(z_stat)


def _hodges_lehmann_ci(diffs: list[float], alpha: float) -> tuple[float, float, float]:
    """Hodges-Lehmann median of Walsh averages and exact (1 - 2*alpha) CI."""
    n = len(diffs)
    walsh = sorted(0.5 * (diffs[i] + diffs[j]) for i in range(n) for j in range(i, n))
    m = len(walsh)
    hl = walsh[m // 2] if m % 2 else 0.5 * (walsh[m // 2 - 1] + walsh[m // 2])
    if n <= 25:
        ranks_int = [2 * (i + 1) for i in range(n)]
        total = sum(ranks_int)
        counts = [0] * (total + 1)
        counts[0] = 1
        rmax = 0
        for r in ranks_int:
            for s in range(rmax, -1, -1):
                if counts[s]:
                    counts[s + r] += counts[s]
            rmax += r
        denom = float(1 << n)
        cdf = 0.0
        k_idx = 0
        for s in range(0, total + 1, 2):
            cdf += counts[s] / denom
            if cdf > alpha:
                break
            k_idx = (s // 2) + 1
    else:
        mean_w = n * (n + 1) / 4.0
        sd_w = math.sqrt(n * (n + 1) * (2 * n + 1) / 24.0)
        k_idx = max(0, math.floor(mean_w - norm_ppf(1.0 - alpha) * sd_w))
    k_idx = min(k_idx, (m - 1) // 2)
    return hl, walsh[k_idx], walsh[m - 1 - k_idx]


def _validate_tost_diffs(base: Sequence[float], cand: Sequence[float], margin: float, alpha: float) -> list[float]:
    if len(base) != len(cand) or len(base) == 0:
        raise ValueError("base and cand must be non-empty sequences of equal length")
    if isinstance(margin, bool) or not isinstance(margin, (int, float)) or not math.isfinite(float(margin)) or margin <= 0.0:
        raise ValueError("margin must be a finite positive number")
    if isinstance(alpha, bool) or not isinstance(alpha, (int, float)) or not 0.0 < alpha < 0.5:
        raise ValueError("alpha must lie in (0, 0.5)")
    diffs: list[float] = []
    for b, c in zip(base, cand):
        fb, fc = float(b), float(c)
        if not (math.isfinite(fb) and math.isfinite(fc)):
            raise ValueError("base and cand scores must be finite")
        diffs.append(fc - fb)
    return diffs


def wilcoxon_tost(
    base: Sequence[float],
    cand: Sequence[float],
    margin: float,
    *,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Exact paired Wilcoxon TOST parity gate with 3-way verdict and (1 - 2*alpha) Hodges-Lehmann CI."""
    diffs = _validate_tost_diffs(base, cand, margin, alpha)
    p_lo = _wilcoxon_greater_p(diffs, -float(margin))
    p_hi = _wilcoxon_greater_p([-d for d in diffs], -float(margin))
    p_tost = max(p_lo, p_hi)
    p_better = _wilcoxon_greater_p(diffs, 0.0)
    p_worse = _wilcoxon_greater_p([-d for d in diffs], 0.0)
    hl, ci_low, ci_high = _hodges_lehmann_ci(diffs, alpha)

    if p_tost < alpha:
        verdict = "PARITY"
    elif p_better < alpha:
        verdict = "BETTER"
    elif p_worse < alpha:
        verdict = "WORSE"
    else:
        verdict = "INCONCLUSIVE"
    return {
        "verdict": verdict,
        "n": len(diffs),
        "margin": float(margin),
        "alpha": float(alpha),
        "hl_estimate": hl,
        "ci90_low": ci_low,
        "ci90_high": ci_high,
        "p_lo": p_lo,
        "p_hi": p_hi,
        "p_tost": p_tost,
        "p_better": p_better,
        "p_worse": p_worse,
    }
