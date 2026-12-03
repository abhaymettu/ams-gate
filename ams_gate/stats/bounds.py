"""Confidence bounds on the mean paired difference, one function per bound (DESIGN 2.5).

Every bound has the signature `bound(d, case_idx, *, alpha, t_star) -> (lo, hi)`: `d` is the prefix of paired
differences seen so far (child minus parent, schedule order), `case_idx` the case index of each, `alpha` the error per
side, `t_star` the planned budget (`max_pairs`). The gate looks up a bound by its mode name in `BOUNDS` and never
branches on the mode itself. A new bound, for example a finite-sample betting confidence sequence for bounded scores,
is one function here plus one `BOUNDS` entry (and the mode name in `ams_gate.contracts.Mode`); add its name to
`FIXED_HORIZON` only if it is valid at a single final look rather than at every look.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

import numpy as np

from ams_gate.stats.betting import BettingCS, betting_cs
from ams_gate.stats.core import cluster_critical, clustered_se, cs_radius_factor, n_clusters, t_ppf

Bound = Callable[..., tuple[float, float]]


def asymptotic_cs(d: np.ndarray, case_idx: np.ndarray, *, alpha: float, t_star: int) -> tuple[float, float]:
    """Waudby-Smith et al. (2024) asymptotic confidence sequence, two-sided at 1 - 2 alpha, valid at every look.
    Its boundary is mapped to Student-t with C - 1 degrees of freedom (C distinct cases) at the same tail
    probability, so few cases repeated across seeds do not undercover."""
    mean, se = float(d.mean()), clustered_se(d, case_idx)
    if not 0.0 < se < math.inf:  # zero variance (all ties) or one case: no bound, so no decision
        return -math.inf, math.inf
    k = math.sqrt(d.size) * float(cs_radius_factor(d.size, alpha, t_star))  # the boundary in se units
    radius = cluster_critical(k, n_clusters(case_idx)) * se  # same tail probability under t with C - 1 df
    return mean - radius, mean + radius


def student_t(d: np.ndarray, case_idx: np.ndarray, *, alpha: float, t_star: int) -> tuple[float, float]:
    """One Student-t bound with C - 1 degrees of freedom (C distinct cases) at alpha per side, valid at one final
    look."""
    del t_star  # fixed horizon: the look is at the end
    mean, se = float(d.mean()), clustered_se(d, case_idx)
    c = n_clusters(case_idx)
    if c < 2 or not 0.0 < se < math.inf:  # one case or zero variance (all ties): no bound, so no decision
        return -math.inf, math.inf
    radius = t_ppf(1.0 - alpha, c - 1) * se
    return mean - radius, mean + radius


def betting(
    d: np.ndarray,
    case_idx: np.ndarray,
    *,
    alpha: float,
    t_star: int,
    bounds: tuple[float, float] | None = None,
    state: BettingCS | None = None,
) -> tuple[float, float]:
    """Hedged-capital betting CS on bounded scores (DESIGN 2.5b), two-sided at 1 - 2 alpha, valid at every look."""
    del case_idx, t_star  # betting CS is finite-sample and does not use clustered SE or t_star
    if bounds is None:
        raise ValueError("betting bound requires bounds=(lo, hi)")
    lo_b, hi_b = float(bounds[0]), float(bounds[1])
    if not (math.isfinite(lo_b) and math.isfinite(hi_b)) or lo_b >= hi_b:
        raise ValueError("bounds needs finite lo < hi")
    span = hi_b - lo_b
    tol = 1e-12 * span
    if d.size and (not np.all(np.isfinite(d)) or bool(np.any(d < -span - tol)) or bool(np.any(d > span + tol))):
        raise ValueError(f"paired differences outside [{-span}, {span}] for bounds={bounds}")
    if state is not None:
        new_d = d[state.n :]
        x_new = np.clip((new_d + span) / (2.0 * span), 0.0, 1.0)
        m_lo, m_hi = state.update(x_new)
    else:
        x = np.clip((d + span) / (2.0 * span), 0.0, 1.0)
        m_lo, m_hi = betting_cs(x, alpha)
    return 2.0 * span * m_lo - span, 2.0 * span * m_hi - span


BOUNDS: dict[str, Bound] = {"sequential": asymptotic_cs, "fixed": student_t, "betting": betting}
FIXED_HORIZON: frozenset[str] = frozenset({"fixed"})
NEEDS_BOUNDS: frozenset[str] = frozenset({"betting"})
# Bounds valid for i.i.d. case draws only (DESIGN 2.5b): seeds repeated on one case are not new draws, so the gate
# scores each case at most once and refuses offline data where a case repeats.
ONE_PAIR_PER_CASE: frozenset[str] = frozenset({"betting"})
STATEFUL_BOUNDS: dict[str, Callable[..., Any]] = {"betting": BettingCS}
