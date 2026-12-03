"""Finite-sample anytime-valid betting confidence sequence for bounded data (DESIGN 2.5b).

Hedged-capital confidence sequence of Waudby-Smith and Ramdas (JRSS-B 2024, Section 4.4, Theorem 3) in its tighter
convex-combination form with the predictable plug-in bet of Eq. (26). Pure numpy; vectorized over the candidate-mean
grid and incremental-friendly across sequential looks.
"""

from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

DEFAULT_C = 0.5
DEFAULT_GRID_SIZE = 1001
_LOG2 = math.log(2.0)


@lru_cache(maxsize=16)
def _grid(grid_size: int, c: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Candidate-mean grid on [0, 1] with endpoints, plus truncation caps c / m and c / (1 - m)."""
    m = np.linspace(0.0, 1.0, grid_size)
    safe_m = np.where(m > 0.0, m, 1.0)
    safe_1mm = np.where(m < 1.0, 1.0 - m, 1.0)
    c_over_m = np.where(m > 0.0, c / safe_m, np.inf)
    c_over_1mm = np.where(m < 1.0, c / safe_1mm, np.inf)
    m.setflags(write=False)
    c_over_m.setflags(write=False)
    c_over_1mm.setflags(write=False)
    return m, c_over_m, c_over_1mm


def _validate_params(alpha: float, c: float, grid_size: int) -> None:
    if not (isinstance(alpha, (int, float)) and math.isfinite(alpha) and 0.0 < alpha < 0.5):
        raise ValueError("alpha must be in (0, 0.5)")
    if not (isinstance(c, (int, float)) and math.isfinite(c) and 0.0 < c < 1.0):
        raise ValueError("c must be in (0, 1)")
    if isinstance(grid_size, bool) or not isinstance(grid_size, int) or grid_size < 3:
        raise ValueError("grid_size must be an integer >= 3")


def _validate_x(x: np.ndarray) -> np.ndarray:
    arr = np.asarray(x, dtype=float)
    if arr.ndim != 1:
        raise ValueError("x must be a 1-D sequence")
    if arr.size and (not np.all(np.isfinite(arr)) or bool(np.any(arr < 0.0)) or bool(np.any(arr > 1.0))):
        raise ValueError("x values must be finite and in [0, 1]")
    return arr


def _bracket(m: np.ndarray, a_idx: np.ndarray, still: np.ndarray, log_wealth: np.ndarray, lo: float,
             hi: float) -> tuple[float, float]:
    """Conservative grid bracket of {m : M_t(m) < 1 / (2 alpha)}, intersected with the previous (lo, hi).

    The continuous set's inf lies between the first surviving grid point and its rejected outer neighbour, so the
    bracket reports that neighbour (likewise for the sup); a surviving endpoint 0 or 1 is reported as itself. When
    every remaining grid point crossed at this look, the set lies strictly between grid points next to the least
    rejected one, so the bracket is that point's two neighbours."""
    last = m.size - 1
    if np.any(still):
        kept = a_idx[still]
        i_lo, i_hi = int(kept[0]) - 1, int(kept[-1]) + 1
    else:
        j = int(a_idx[int(np.argmin(log_wealth))])
        i_lo, i_hi = j - 1, j + 1
    return max(lo, float(m[max(i_lo, 0)])), min(hi, float(m[min(i_hi, last)]))


class BettingCS:
    """Incremental hedged-capital confidence sequence on [0, 1] observations (DESIGN 2.5b).

    Maintains cumulative log-wealth for the + and - hedged bets on the candidate-mean grid and intersects
    {m : M_t(m) < 1 / (2 alpha)} at each `update` call (each sequential look).
    """

    def __init__(self, alpha: float, *, c: float = DEFAULT_C, grid_size: int = DEFAULT_GRID_SIZE) -> None:
        _validate_params(alpha, c, grid_size)
        self.alpha = float(alpha)
        self.c = float(c)
        self.grid_size = grid_size
        self.m, self._c_over_m, self._c_over_1mm = _grid(grid_size, self.c)
        self._log_thresh = math.log(1.0 / (2.0 * self.alpha))
        self._two_log_inv_alpha = 2.0 * math.log(1.0 / self.alpha)

        self.n = 0
        self._sum_x = 0.0
        self._sum_sq = 0.0
        self._sigma2 = 0.25  # sigma2_0 = (0.25 + 0) / (0 + 1)
        self._log_kp = np.zeros(grid_size, dtype=float)
        self._log_km = np.zeros(grid_size, dtype=float)
        self._alive = np.ones(grid_size, dtype=bool)
        self._lo = 0.0
        self._hi = 1.0

    @property
    def interval(self) -> tuple[float, float]:
        return self._lo, self._hi

    def update(self, x_new: np.ndarray | list[float] | tuple[float, ...]) -> tuple[float, float]:
        """Ingest new [0, 1] observations and return the updated running-intersection (low, high)."""
        arr = _validate_x(np.asarray(x_new, dtype=float))
        k = arr.size
        if k == 0:
            return self._lo, self._hi

        # Running regularized mean mu_i = (0.5 + sum_{j<=i} x_j) / (i + 1)
        # and variance sigma2_i = (0.25 + sum_{j<=i} (x_j - mu_j)^2) / (i + 1).
        idx = np.arange(self.n + 1, self.n + k + 1, dtype=float)
        cum_x = self._sum_x + np.cumsum(arr)
        mu = (0.5 + cum_x) / (idx + 1.0)
        cum_sq = self._sum_sq + np.cumsum((arr - mu) ** 2)
        sigma2 = (0.25 + cum_sq) / (idx + 1.0)

        # Predictable plug-in bet scale lt_i uses sigma2_{i-1} only.
        s2_prev = np.empty(k, dtype=float)
        s2_prev[0] = self._sigma2
        if k > 1:
            s2_prev[1:] = sigma2[:-1]
        lt = np.sqrt(self._two_log_inv_alpha / (s2_prev * idx * np.log(idx + 1.0)))

        self.n += k
        self._sum_x = float(cum_x[-1])
        self._sum_sq = float(cum_sq[-1])
        self._sigma2 = float(sigma2[-1])

        a_idx = np.flatnonzero(self._alive)
        if a_idx.size == 0:
            return self._lo, self._hi

        m = self.m[a_idx]
        diff = arr[:, None] - m[None, :]
        lam_p = np.minimum(lt[:, None], self._c_over_m[a_idx][None, :])
        lam_m = np.minimum(lt[:, None], self._c_over_1mm[a_idx][None, :])

        # Every factor is >= 1 - c > 0 on m in [0, 1], x in [0, 1], so log1p is always finite.
        lkp = self._log_kp[a_idx] + np.log1p(lam_p * diff).sum(axis=0)
        lkm = self._log_km[a_idx] + np.log1p(-lam_m * diff).sum(axis=0)
        self._log_kp[a_idx] = lkp
        self._log_km[a_idx] = lkm

        log_wealth = np.logaddexp(lkp, lkm) - _LOG2
        still = log_wealth < self._log_thresh
        self._lo, self._hi = _bracket(self.m, a_idx, still, log_wealth, self._lo, self._hi)
        self._alive[a_idx[~still]] = False
        return self._lo, self._hi


def betting_cs(
    x: np.ndarray | list[float] | tuple[float, ...],
    alpha: float,
    *,
    c: float = DEFAULT_C,
    grid_size: int = DEFAULT_GRID_SIZE,
) -> tuple[float, float]:
    """Two-sided (1 - 2 alpha) hedged-capital confidence sequence on [0, 1] data (DESIGN 2.5b).

    Evaluates {m : M_t(m) < 1 / (2 alpha)} at t = len(x) and returns (low, high) in [0, 1].
    """
    cs = BettingCS(alpha, c=c, grid_size=grid_size)
    return cs.update(x)


def betting_cs_path(
    x: np.ndarray | list[float] | tuple[float, ...],
    alpha: float,
    *,
    c: float = DEFAULT_C,
    grid_size: int = DEFAULT_GRID_SIZE,
) -> tuple[np.ndarray, np.ndarray]:
    """Return arrays (lows, highs) of length len(x) giving the running-intersection CS at every t = 1..len(x)."""
    _validate_params(alpha, c, grid_size)
    arr = _validate_x(np.asarray(x, dtype=float))
    n = arr.size
    if n == 0:
        return np.empty(0, dtype=float), np.empty(0, dtype=float)

    m, c_over_m, c_over_1mm = _grid(grid_size, float(c))
    log_thresh = math.log(1.0 / (2.0 * float(alpha)))
    two_log_inv_alpha = 2.0 * math.log(1.0 / float(alpha))

    idx = np.arange(1, n + 1, dtype=float)
    mu = (0.5 + np.cumsum(arr)) / (idx + 1.0)
    sigma2 = (0.25 + np.cumsum((arr - mu) ** 2)) / (idx + 1.0)
    s2_prev = np.empty(n, dtype=float)
    s2_prev[0] = 0.25
    if n > 1:
        s2_prev[1:] = sigma2[:-1]
    lt = np.sqrt(two_log_inv_alpha / (s2_prev * idx * np.log(idx + 1.0)))

    lows = np.empty(n, dtype=float)
    highs = np.empty(n, dtype=float)
    lkp = np.zeros(grid_size, dtype=float)
    lkm = np.zeros(grid_size, dtype=float)
    alive = np.ones(grid_size, dtype=bool)
    lo, hi = 0.0, 1.0
    chunk = 25
    for start in range(0, n, chunk):
        end = min(n, start + chunk)
        a_idx = np.flatnonzero(alive)
        if a_idx.size == 0:
            lows[start:end] = lo
            highs[start:end] = hi
            continue
        x_c = arr[start:end]
        lt_c = lt[start:end]
        diff = x_c[:, None] - m[a_idx][None, :]
        lam_p = np.minimum(lt_c[:, None], c_over_m[a_idx][None, :])
        lam_m = np.minimum(lt_c[:, None], c_over_1mm[a_idx][None, :])
        ckp = lkp[a_idx][None, :] + np.cumsum(np.log1p(lam_p * diff), axis=0)
        ckm = lkm[a_idx][None, :] + np.cumsum(np.log1p(-lam_m * diff), axis=0)
        top = np.maximum(ckp, ckm)
        log_wealth = top + np.log1p(np.exp(-np.abs(ckp - ckm))) - _LOG2
        step_alive = np.minimum.accumulate(log_wealth < log_thresh, axis=0)
        lkp[a_idx] = ckp[-1]
        lkm[a_idx] = ckm[-1]
        for j in range(end - start):
            if j == 0 or step_alive[j - 1].any():  # once every point has crossed, the bracket stays frozen
                lo, hi = _bracket(m, a_idx, step_alive[j], log_wealth[j], lo, hi)
            lows[start + j] = lo
            highs[start + j] = hi
        alive[a_idx[~step_alive[-1]]] = False
    return lows, highs
