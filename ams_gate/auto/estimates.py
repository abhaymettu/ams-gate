"""Reported estimates (DESIGN-V02 8): the conditional median-unbiased `stored_gain` and `selection_shrinkage`."""

from __future__ import annotations

import math

from ams_gate.stats.core import _log_norm_sf

_LOG_HALF = -math.log(2.0)


def _log_sf(z: float) -> float:
    """log P(Z > z) for any real z, in log space (v0.1.0 `_log_norm_sf`; the lower half by its complement)."""
    if z >= 0.0:
        return _log_norm_sf(z)
    return math.log1p(-math.exp(_log_norm_sf(-z)))


def _ratio(g: float, c: float, se: float, mu: float) -> float:
    """log P(G >= g | G > c) under G ~ N(mu, se^2): increasing in mu from -inf to 0 when g > c."""
    return _log_sf((g - mu) / se) - _log_sf((c - mu) / se)


def median_unbiased(g: float, se: float, c: float, tol: float = 1e-12) -> float:
    """mu solving log_sf((g - mu)/se) - log_sf((c - mu)/se) = -log 2, by bisection on an expanding bracket.
    -inf when g <= c (no root: the conditional probability is 1 for every mu)."""
    if g <= c:
        return -math.inf
    hi = g  # at mu = g the ratio is log(1/2) - log_sf((c - g)/se) >= -log 2
    step = se
    lo = g - step
    while _ratio(g, c, se, lo) >= _LOG_HALF:
        step *= 2.0
        lo = g - step
        if step > 1e12 * max(1.0, se):
            return -math.inf
    for _ in range(400):
        mid = 0.5 * (lo + hi)
        if _ratio(g, c, se, mid) >= _LOG_HALF:
            hi = mid
        else:
            lo = mid
        if hi - lo <= tol * max(1.0, abs(hi)):
            break
    return 0.5 * (lo + hi)


def stored_gain(g: float, se: float, c: float, min_gain: float) -> float:
    """max(min_gain, mu_hat): what a host adds to the incumbent's stored score on ACCEPT. g when se is 0."""
    if not se > 0.0 or not math.isfinite(se):
        return float(g)
    return max(float(min_gain), median_unbiased(g, se, c))


def selection_shrinkage(paired_gain: float, selection_gain: float | None) -> float | None:
    """paired_gain / selection_gain (Hu's h, sample form); None without a nonzero selection gain."""
    if selection_gain is None or selection_gain == 0.0:
        return None
    return paired_gain / selection_gain
