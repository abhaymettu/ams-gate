"""Statistics behind the gate (DESIGN 2.3 to 2.6): quantiles, clustered SE, confidence sequence, Kelley shrinkage.

Stdlib and numpy only. The Student-t quantile inverts the t CDF, written through the regularized incomplete beta
function (continued fraction, modified Lentz).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from functools import lru_cache
from statistics import NormalDist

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
