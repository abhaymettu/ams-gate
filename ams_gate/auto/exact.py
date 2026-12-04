"""Exact one-sided McNemar test at a fixed horizon, completion certificates, exact power and MDE (DESIGN-V02 4.3, 7.2).

Tails are exact: integer binomial sums over a power of two, compared with alpha as a Fraction. Floats appear only in
the power sums of `pi_n` and in the returned p-values.
"""

from __future__ import annotations

import math
from fractions import Fraction
from functools import cache, lru_cache

import numpy as np

ACCEPT_CERTAIN, REJECT_CERTAIN, NOISE_CERTAIN, OPEN = "ACCEPT", "REJECT", "NOISE", None


def _frac(alpha: float | Fraction) -> Fraction:
    return alpha if isinstance(alpha, Fraction) else Fraction(alpha)


@cache
def _upper_sums(m: int) -> tuple[int, ...]:
    """S[r] = sum_{j=r}^{m} C(m, j) for r = 0..m+1 (S[m+1] = 0)."""
    out = [0] * (m + 2)
    run = 0
    for r in range(m, -1, -1):
        run += math.comb(m, r)
        out[r] = run
    return tuple(out)


def p_acc_exact(b: int, c: int) -> Fraction:
    """p_acc(b, c) = 2^-(b+c) sum_{r=b}^{b+c} C(b+c, r), and 1 at (0, 0) (Chen and Li eq. 4)."""
    if b < 0 or c < 0:
        raise ValueError("counts must be non-negative")
    m = b + c
    if m == 0:
        return Fraction(1)
    return Fraction(_upper_sums(m)[b], 2**m)


def p_rej_exact(b: int, c: int) -> Fraction:
    return p_acc_exact(c, b)


def p_acc(b: int, c: int) -> float:
    return float(p_acc_exact(b, c))


def p_rej(b: int, c: int) -> float:
    return float(p_rej_exact(b, c))


def _leq(b: int, c: int, alpha: Fraction) -> bool:
    """p_acc(b, c) <= alpha, in integers: S[b] <= alpha * 2^m."""
    m = b + c
    if m == 0:
        return 1 <= alpha
    return _upper_sums(m)[b] * alpha.denominator <= alpha.numerator * 2**m


@lru_cache(maxsize=4096)
def _k_alpha(m: int, alpha: Fraction) -> int:
    for k in range(m + 1):
        if _leq(k, m - k, alpha):
            return k
    return m + 1


def k_alpha(m: int, alpha: float | Fraction = 0.05) -> int:
    """Smallest repair count k with p_acc(k, m - k) <= alpha, or m + 1 when none (Chen and Li Table A.3)."""
    return _k_alpha(int(m), _frac(alpha))


def null_size(m: int, alpha: float | Fraction = 0.05) -> Fraction:
    """Exact size a_m = P(Bin(m, 1/2) >= k_alpha(m))."""
    k = k_alpha(m, alpha)
    return Fraction(0) if k > m else p_acc_exact(k, m - k)


def k_table(n: int, alpha: float | Fraction) -> np.ndarray:
    """k_alpha(m) for m = 0..n, as an int array the batch core indexes. Exact (integer comparisons)."""
    a = _frac(alpha)
    return np.array([_k_alpha(m, a) for m in range(n + 1)], dtype=np.int64)


def certificate(b: int, c: int, f: int, alpha: float | Fraction = 0.05, u0: int = 0, u1: int = 0) -> str | None:
    """Action certain from a prefix with repairs b, regressions c and f rows left (DESIGN-V02 4.3, Chen Prop. 3.5).

    u0, u1: unread rows whose parent score is already known (cached sibling prefix, DESIGN-V02 12): a row with
    parent 0 can only repair or tie (u0), a row with parent 1 can only regress or tie (u1); f then counts the rows with
    nothing known. Returns "ACCEPT", "REJECT", "NOISE" (neither can happen) or None (still open). At f = u0 = u1 = 0
    this is the endpoint rule."""
    a = _frac(alpha)
    up_b, up_c = b + u0 + f, c + u1 + f
    if _leq(b, up_c, a):
        return ACCEPT_CERTAIN
    if _leq(c, up_b, a):
        return REJECT_CERTAIN
    if not _leq(up_b, c, a) and not _leq(up_c, b, a):
        return NOISE_CERTAIN
    return OPEN


def endpoint(b: int, c: int, alpha: float | Fraction = 0.05) -> str:
    """ACCEPT iff p_acc <= alpha, REJECT iff p_rej <= alpha, else NOISE."""
    a = _frac(alpha)
    if _leq(b, c, a):
        return "ACCEPT"
    if _leq(c, b, a):
        return "REJECT"
    return "NOISE"


@lru_cache(maxsize=64)
def _logfact(n: int) -> np.ndarray:
    return np.concatenate([[0.0], np.cumsum(np.log(np.arange(1, n + 1, dtype=float)))])


def pi_n(n: int, delta: float, d: float, alpha: float | Fraction = 0.05) -> float:
    """Exact power of the endpoint test (Chen and Li eq. 8):
    sum_m C(n, m) d^m (1 - d)^(n - m) P(Bin(m, theta) >= k_alpha(m)), theta = (d + delta) / (2 d)."""
    if not 0.0 < d <= 1.0:
        raise ValueError("discordance rate d must be in (0, 1]")
    if abs(delta) > d + 1e-15:
        raise ValueError("|delta| must not exceed d")
    theta = min(1.0, max(0.0, (d + delta) / (2.0 * d)))
    ks = k_table(n, alpha)
    lf = _logfact(n)
    m = np.arange(n + 1)
    with np.errstate(divide="ignore", invalid="ignore"):
        lw = lf[n] - lf[m] - lf[n - m] + np.where(m > 0, m * math.log(d), 0.0)
        lw = lw + (np.where(n - m > 0, (n - m) * math.log1p(-d), 0.0) if d < 1.0 else np.where(m == n, 0.0, -np.inf))
    total = 0.0
    for mm in range(n + 1):
        if lw[mm] < -700.0:
            continue
        k = int(ks[mm])
        if k > mm:
            continue
        if theta >= 1.0:
            tail = 1.0
        elif theta <= 0.0:
            tail = 0.0 if k > 0 else 1.0
        else:
            r = np.arange(k, mm + 1)
            tail = float(np.exp(lf[mm] - lf[r] - lf[mm - r] + r * math.log(theta) + (mm - r) * math.log1p(-theta)).sum())
        total += math.exp(lw[mm]) * tail
    return min(1.0, total)


def mde(n: int, d: float, power: float = 0.8, alpha: float | Fraction = 0.05, tol: float = 1e-6) -> float | None:
    """Smallest delta in (0, d] with pi_n(delta, d) >= power, by bisection (pi_n is monotone in delta). None when even
    delta = d (every discordance a repair) misses the power."""
    if pi_n(n, d, d, alpha) < power:
        return None
    lo, hi = 0.0, d
    while hi - lo > tol:
        mid = 0.5 * (lo + hi)
        if pi_n(n, mid, d, alpha) >= power:
            hi = mid
        else:
            lo = mid
    return hi


def horizon_for(min_effect: float, d: float, power: float, alpha: float | Fraction, n_max: int,
                n_min: int = 10) -> tuple[int, float]:
    """Smallest n in [n_min, n_max] with pi_n(min_effect, d) >= power; (n_max, achieved power) when the cap binds."""
    if n_max < n_min:
        raise ValueError(f"the planner refuses n < {n_min}: cap is {n_max}")
    eff = min(min_effect, d)
    for n in range(n_min, n_max + 1):  # exact power is not monotone in n (lattice): scan for the smallest
        pw = pi_n(n, eff, d, alpha)
        if pw >= power:
            return n, pw
    return n_max, pi_n(n_max, eff, d, alpha)
