"""G-study and D-study for a p x (s:c) pilot (DESIGN 3), and `ams-gate plan`."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Sequence

import numpy as np

from ams_gate.contracts import EvalRecord, Plan, VarianceComponents, read_jsonl
from ams_gate.stats.core import cs_radius_factor, norm_ppf

SEED_GRID = (1, 2, 3, 5)
CAPPED_SEED_GRID = (1, 2, 3, 5, 10)
_T_SEARCH_CAP = 10_000_000


def _cube(records: Sequence[EvalRecord]) -> tuple[np.ndarray, list[str], list[str]]:
    """Scores as X[p, c, s] for a balanced p x (s:c) design. Seeds are nested: labels may differ across cases."""
    cands: list[str] = []
    cases: list[str] = []
    seeds_of: dict[str, list[int]] = {}
    cells: dict[tuple[str, str, int], float] = {}
    for r in records:
        key = (r.candidate, r.case, r.seed)
        if key in cells:
            raise ValueError(f"duplicate pilot cell {key}")
        cells[key] = r.score
        if r.candidate not in cands:
            cands.append(r.candidate)
        if r.case not in seeds_of:
            cases.append(r.case)
            seeds_of[r.case] = []
        if r.seed not in seeds_of[r.case]:
            seeds_of[r.case].append(r.seed)
    n_p, n_c = len(cands), len(cases)
    if n_p < 2:
        raise ValueError("plan needs at least two candidates on the same cells")
    if n_c < 2:
        raise ValueError("plan needs at least two cases")
    n_s = len(seeds_of[cases[0]])
    if any(len(seeds_of[c]) != n_s for c in cases):
        raise ValueError("unbalanced pilot: cases carry different numbers of seeds")
    if n_s < 2:
        raise ValueError("plan needs at least two seeds per case to separate s:c from the residual")
    x = np.empty((n_p, n_c, n_s))
    for pi, p in enumerate(cands):
        for ci, c in enumerate(cases):
            for si, s in enumerate(seeds_of[c]):
                if (p, c, s) not in cells:
                    raise ValueError(f"unbalanced pilot: missing cell {(p, c, s)}")
                x[pi, ci, si] = cells[(p, c, s)]
    if not np.all(np.isfinite(x)):
        raise ValueError("pilot scores must be finite")
    return x, cands, cases


def gstudy(x: np.ndarray) -> VarianceComponents:
    """ANOVA mean squares and Brennan (2001) expected mean squares for X[p, c, s], seeds nested in cases."""
    n_p, n_c, n_s = x.shape
    m = x.mean()
    m_p = x.mean(axis=(1, 2))
    m_c = x.mean(axis=(0, 2))
    m_pc = x.mean(axis=2)
    m_cs = x.mean(axis=0)
    ss_p = n_c * n_s * float(np.sum((m_p - m) ** 2))
    ss_c = n_p * n_s * float(np.sum((m_c - m) ** 2))
    ss_sc = n_p * float(np.sum((m_cs - m_c[:, None]) ** 2))
    ss_pc = n_s * float(np.sum((m_pc - m_p[:, None] - m_c[None, :] + m) ** 2))
    ss_e = float(np.sum((x - m_pc[:, :, None] - m_cs[None, :, :] + m_c[None, :, None]) ** 2))
    ms_p = ss_p / (n_p - 1)
    ms_c = ss_c / (n_c - 1)
    ms_sc = ss_sc / (n_c * (n_s - 1))
    ms_pc = ss_pc / ((n_p - 1) * (n_c - 1))
    ms_e = ss_e / ((n_p - 1) * n_c * (n_s - 1))
    raw = {
        "p": (ms_p - ms_pc) / (n_c * n_s),
        "c": (ms_c - ms_sc - ms_pc + ms_e) / (n_p * n_s),
        "s_c": (ms_sc - ms_e) / n_p,
        "pc": (ms_pc - ms_e) / n_s,
        "ps_c_e": ms_e,
    }
    clip = {k: max(0.0, v) for k, v in raw.items()}
    return VarianceComponents(raw=raw, **clip)


def dstudy_se(vc: VarianceComponents, n_cases: int, n_seeds: int) -> float:
    """Paired-gain SE for n_cases cases and n_seeds seeds per case: sqrt(2 (pc / n_c + ps:c,e / (n_c n_s)))."""
    return math.sqrt(2.0 * (vc.pc / n_cases + vc.ps_c_e / (n_cases * n_seeds)))


def g_coefficient(vc: VarianceComponents, n_cases: int, n_seeds: int) -> float:
    """Relative G coefficient; 1 when every component in it is 0."""
    rel_err = vc.pc / n_cases + vc.ps_c_e / (n_cases * n_seeds)
    den = vc.p + rel_err
    return 1.0 if den == 0.0 else vc.p / den


def choose_design(
    vc: VarianceComponents,
    min_effect: float,
    alpha: float,
    power: float,
    max_cases: int | None = None,
) -> tuple[int, int]:
    """For each n_s in SEED_GRID (or CAPPED_SEED_GRID when max_cases is set) the smallest n_c <= max_cases with
    SE <= min_effect / (z_{1-alpha} + z_power); fewest evals 2 n_c n_s wins, ties to fewer seeds."""
    if max_cases is not None and (isinstance(max_cases, bool) or not isinstance(max_cases, int) or max_cases < 1):
        raise ValueError("max_cases must be a positive integer")
    z_sum = norm_ppf(1.0 - alpha) + norm_ppf(power)
    if z_sum <= 0:
        raise ValueError("power must exceed alpha")
    target = min_effect / z_sum
    grid = SEED_GRID if max_cases is None else CAPPED_SEED_GRID
    best: tuple[int, int, int] | None = None
    for n_s in grid:
        n_c = max(1, math.ceil(2.0 * (vc.pc + vc.ps_c_e / n_s) / (target * target)))
        while n_c > 1 and dstudy_se(vc, n_c - 1, n_s) <= target:
            n_c -= 1
        while dstudy_se(vc, n_c, n_s) > target:
            n_c += 1
        if max_cases is not None and n_c > max_cases:
            continue
        cand = (2 * n_c * n_s, n_s, n_c)
        if best is None or cand[:2] < best[:2]:
            best = cand
    if best is None:
        assert max_cases is not None
        min_se = dstudy_se(vc, max_cases, grid[-1])
        raise ValueError(
            f"max_cases={max_cases} cannot reach target SE {target:.6g}; smallest achievable SE is {min_se:.6g}"
        )
    return best[2], best[1]


def predicted_sequential_pairs(vc: VarianceComponents, min_effect: float, alpha: float, t_star: int) -> int:
    """Smallest t with min_effect > radius(t), radius from the CS with per-pair sd sqrt(2 (pc + ps:c,e))."""
    sd = math.sqrt(2.0 * (vc.pc + vc.ps_c_e))
    if sd == 0.0:
        return 1
    start, chunk = 1, 4096
    while start <= _T_SEARCH_CAP:
        t = np.arange(start, start + chunk, dtype=float)
        hit = np.flatnonzero(sd * np.asarray(cs_radius_factor(t, alpha, t_star)) < min_effect)
        if hit.size:
            return int(t[hit[0]])
        start += chunk
        chunk *= 2
    raise ValueError("min_effect too small: no sequential crossing within 1e7 pairs")


def plan(
    records: Sequence[EvalRecord],
    *,
    min_effect: float,
    alpha: float = 0.05,
    power: float = 0.8,
    max_cases: int | None = None,
) -> Plan:
    """G-study on balanced pilot records, then the D-study answer (DESIGN 3). Every record given is pilot data."""
    if not min_effect > 0:
        raise ValueError("min_effect must be positive")
    if not 0.0 < alpha < 0.5:
        raise ValueError("alpha must be in (0, 0.5)")
    if not 0.0 < power < 1.0:
        raise ValueError("power must be in (0, 1)")
    x, cands, cases = _cube(records)
    vc = gstudy(x)
    n_cases, n_seeds = choose_design(vc, min_effect, alpha, power, max_cases=max_cases)
    max_pairs = n_cases * n_seeds
    return Plan(
        components=vc,
        n_candidates=len(cands),
        n_cases_pilot=len(cases),
        n_seeds_pilot=x.shape[2],
        min_effect=float(min_effect),
        alpha=float(alpha),
        power=float(power),
        n_cases=n_cases,
        n_seeds=n_seeds,
        expected_se=dstudy_se(vc, n_cases, n_seeds),
        g_coefficient=g_coefficient(vc, n_cases, n_seeds),
        max_pairs=max_pairs,
        predicted_sequential_pairs=predicted_sequential_pairs(vc, min_effect, alpha, max_pairs),
    )


def cli_plan(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="ams-gate plan", description="G-study and D-study from pilot runs.")
    ap.add_argument("--pilot", required=True, help="pilot EvalRecord .jsonl (balanced p x (s:c))")
    ap.add_argument("--min-effect", type=float, required=True)
    ap.add_argument("--alpha", type=float, default=0.05)
    ap.add_argument("--power", type=float, default=0.8)
    ap.add_argument("--max-cases", type=int, default=None, help="cap on cases (seeds range over 1, 2, 3, 5, 10)")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 2
    try:
        pl = plan(
            read_jsonl(args.pilot),
            min_effect=args.min_effect,
            alpha=args.alpha,
            power=args.power,
            max_cases=args.max_cases,
        )
    except (ValueError, OSError, KeyError) as e:
        print(f"ams-gate plan: {e}", file=sys.stderr)
        return 2
    print(pl.summary(), file=sys.stderr)
    print(json.dumps(pl.to_dict(), sort_keys=True))
    return 0
