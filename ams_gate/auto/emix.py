"""Constant-bet mixture e-processes (DESIGN-V02 4.4, 4.5), in log space, one update per completed case.

A process is K = 8 capital products held as log wealths `logW[..., k]`; its value is their mean. `side = -1` bets that
the mean of x lies below `m` (futility F: H_f E[x] >= m1; REJECT J: H E[x] >= m0); `side = +1` bets above (ACCEPT A:
H0 E[x] <= m0). Bet sizes `lam_k = rho_k / (1 - m)` (side -1) or `rho_k / m` (side +1) keep every factor >= 1 - rho_k.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from fractions import Fraction

import numpy as np

RHO: tuple[float, ...] = (0.05, 0.1, 0.2, 0.3, 0.45, 0.6, 0.8, 0.95)
RHO_EXACT: tuple[Fraction, ...] = tuple(Fraction(str(r)) for r in RHO)
K = len(RHO)
_RHO = np.array(RHO)


def rescale(d: np.ndarray | float, r: float) -> np.ndarray | float:
    """x = (d + R) / (2 R) in [0, 1] for a case-mean difference d in [-R, R]."""
    return (np.asarray(d, dtype=float) + r) / (2.0 * r) if isinstance(d, np.ndarray) else (float(d) + r) / (2.0 * r)


def null_mean(effect: float, r: float) -> float:
    """m = (effect + R) / (2 R): the null mean of x for a gain `effect` (m1 for futility, m0 for ACCEPT/REJECT)."""
    return (effect + r) / (2.0 * r)


def lams(m: float, side: int) -> np.ndarray:
    if not 0.0 < m < 1.0:
        raise ValueError(f"null mean {m} must lie in (0, 1): the null is vacuous")
    return _RHO / (m if side > 0 else 1.0 - m)


def init(shape: tuple[int, ...] = ()) -> np.ndarray:
    """Log wealths at t = 0 (all products 1)."""
    return np.zeros((*shape, K))


def update(logw: np.ndarray, x: np.ndarray | float, m: float, side: int) -> np.ndarray:
    """One completed case: logW += log(1 + side * lam_k (x - m))."""
    lam = lams(m, side)
    xx = np.asarray(x, dtype=float)[..., None]
    return logw + np.log1p(side * lam * (xx - m))


def value(logw: np.ndarray) -> np.ndarray:
    """log of the mixture (1/K) sum_k W_k, stable."""
    mx = logw.max(axis=-1)
    return mx + np.log(np.mean(np.exp(logw - mx[..., None]), axis=-1))


def best_completion(logw: np.ndarray, f: int | np.ndarray, m: float, side: int) -> np.ndarray:
    """log of the largest mixture value reachable from here: every remaining case at the extreme in the bet's favour
    (x = 1 for side +1, x = 0 for side -1). Each such factor exceeds 1, so the path's maximum is at its end."""
    lam = lams(m, side)
    xe = 1.0 if side > 0 else 0.0
    ff = np.asarray(f, dtype=float)[..., None]
    return value(logw + ff * np.log1p(side * lam * (xe - m)))


def exact_value(xs: Sequence[Fraction | int | str], m: Fraction | str, side: int) -> Fraction:
    """The mixture at the end of `xs` in exact rationals (golden vectors): (1/8) sum_k prod_i (1 + side lam_k (x_i - m))."""
    mm = Fraction(m)
    total = Fraction(0)
    for rho in RHO_EXACT:
        lam = rho / (mm if side > 0 else 1 - mm)
        w = Fraction(1)
        for x in xs:
            w *= 1 + side * lam * (Fraction(x) - mm)
        total += w
    return total / K


def threshold(level: float) -> float:
    """log(1 / level): a process crosses when its log value reaches it."""
    return math.log(1.0 / level)
