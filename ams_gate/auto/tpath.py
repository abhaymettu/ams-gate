"""The T route for unbounded scores (DESIGN-V02 5): v0.1.0 `student_t` at the horizon, and futility from the one-sided
asymptotic confidence sequence of Waudby-Smith et al. 2021, Prop. B.1, on per-case mean differences."""

from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

from ams_gate.stats.bounds import student_t
from ams_gate.stats.core import cluster_critical

MIN_CASES = 10  # C at the horizon, and C at any futility look
MIN_ROWS_LOOK = 20  # first row count at which futility looks
T_CONTRACT = ("iid rows, finite variance; heavy tails or strong skew can push the false-futility rate above alpha_f")


class AsymptoticContractWarning(UserWarning):
    """The T route's guarantee is asymptotic; the message is its contract (DESIGN-V02 5.2)."""


def check_min_cases(n_cases: int) -> None:
    if n_cases < MIN_CASES:
        raise ValueError(f"the T route (student_t at the horizon) needs C >= {MIN_CASES} distinct cases at the "
                         f"horizon, got {n_cases}")


def rho2(alpha_f: float, t_star: int) -> float:
    """rho^2 tuned to t_star, as v0.1.0 tunes its CS."""
    la = math.log(2.0 * alpha_f)
    return (-2.0 * la + math.log(-2.0 * la + 1.0)) / t_star


def ucb_factor(t: int, alpha_f: float, t_star: int) -> float:
    """sqrt( 2 (t rho^2 + 1) / (t^2 rho^2) * log( (1 + sqrt(t rho^2 + 1)) / (2 alpha_f) ) ): Prop. B.1, with the
    `1 +` inside the log. UCB_t = mean_t + sd_t * factor."""
    r2 = rho2(alpha_f, t_star)
    tr = t * r2 + 1.0
    return math.sqrt(2.0 * tr / (t * t * r2) * math.log((1.0 + math.sqrt(tr)) / (2.0 * alpha_f)))


@lru_cache(maxsize=65536)
def radius_in_se(c: int, alpha_f: float, t_star: int) -> float:
    """Futility radius in units of se = sd / sqrt(C), mapped to Student-t with C - 1 df by `cluster_critical`."""
    return cluster_critical(math.sqrt(c) * ucb_factor(c, alpha_f, t_star), c)


def futile(mean: float, se: float, c: int, rows: int, alpha_f: float, t_star: int, min_effect: float) -> bool:
    """FUTILE when mean + radius < min_effect; looks only from 20 rows and C >= 10, and never on se == 0."""
    if rows < MIN_ROWS_LOOK or c < MIN_CASES or not (se > 0 and math.isfinite(se)):
        return False
    return mean + radius_in_se(c, alpha_f, t_star) * se < min_effect


def endpoint(d: np.ndarray, case_idx: np.ndarray, alpha: float, min_gain: float) -> tuple[str, float, float]:
    """v0.1.0 `student_t` verbatim: ACCEPT iff lo > min_gain, REJECT iff hi < min_gain, else NOISE."""
    check_min_cases(int(np.unique(case_idx).size))
    lo, hi = student_t(d, case_idx, alpha=alpha, t_star=d.size)
    if lo > min_gain:
        return "ACCEPT", lo, hi
    if hi < min_gain:
        return "REJECT", lo, hi
    return "NOISE", lo, hi
