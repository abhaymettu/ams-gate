"""The auto gate (DESIGN-V02 3): `route()`, the batch decision core, `Gate.step(records) -> State`, and `gate_auto`,
which `gate(..., mode="auto")` calls.

The decision core works on a batch of G gates at once (numpy arrays over gates). The single `Gate` runs the same core
with G = 1, and the planner's `predict()` runs it on synthetic rows, so there is one copy of every boundary.
Precedence at one look: ACCEPT certain, REJECT certain, FUTILE, NOISE certain (BET-FIXED: ACCEPT, REJECT, FUTILE,
curtailment NOISE). The T route has no early ACCEPT or REJECT: futility, then the endpoint at the horizon.
"""

from __future__ import annotations

import json
import math
import warnings
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

import numpy as np

from ams_gate.auto import emix, exact, tpath
from ams_gate.contracts import V01_MODES, ContractError, EvalRecord, Row, State, Verdict
from ams_gate.stats.bounds import student_t
from ams_gate.stats.core import clustered_se, kelley_shrink, norm_ppf, t_ppf

OPEN, ACCEPT, REJECT, FUTILE, NOISE = 0, 1, 2, 3, 4
NAMES = {ACCEPT: "ACCEPT", REJECT: "REJECT", FUTILE: "FUTILE", NOISE: "NOISE"}
R_NONE, R_CERT, R_HORIZON, R_FUT, R_LCB, R_UCB = 0, 1, 2, 3, 4, 5
REASONS = {R_CERT: "certificate", R_HORIZON: "horizon_reached", R_FUT: "futility_e", R_LCB: "lcb_above_min_gain",
           R_UCB: "ucb_below_min_gain"}
OUTCOMES = ("binary", "bounded", "unbounded")
_EPS_FLOOR = 64.0 * np.finfo(float).eps  # v0.1.0 C93 tie floor, relative to max |d|


class EvalError(RuntimeError):
    """An eval call failed after its retry (CLI `--eval`) or explicitly raised EvalError: gate ends ERROR (eval_error)."""


def route(outcome: str | None, min_gain: float, mode: str = "auto") -> str:
    """Pure: the test a gate runs, from the declared outcome type, min_gain and mode (DESIGN-V02 3)."""
    if mode in V01_MODES:
        return mode
    if mode != "auto":
        raise ValueError(f"mode must be 'auto' or one of {V01_MODES}, got {mode!r}")
    if outcome == "binary":
        return "EXACT" if min_gain == 0 else "BET-FIXED"
    if outcome == "bounded":
        return "BET-FIXED"
    if outcome in ("unbounded", None):
        return "T"
    raise ValueError(f"outcome must be one of {OUTCOMES}, got {outcome!r}")


@dataclass(frozen=True)
class Core:
    """One gate design: route, horizon in rows, seeds per case, levels, and the futility target (None: off)."""

    route: str
    horizon: int
    n_seeds: int = 1
    alpha: float = 0.05
    alpha_f: float = 0.20
    min_gain: float = 0.0
    min_effect: float | None = None
    r: float = 1.0  # score range R = hi - lo (EXACT: 1; T: unused)
    kt: np.ndarray = field(default=None, repr=False, compare=False)  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.route not in ("EXACT", "BET-FIXED", "T"):
            raise ValueError(f"unknown route {self.route!r}")
        if not 0.0 < self.alpha < 0.5:
            raise ValueError("alpha must be in (0, 0.5)")
        if not 0.0 < self.alpha_f < 0.5:
            raise ValueError("alpha_f must be in (0, 0.5)")
        if not math.isfinite(self.min_gain):
            raise ValueError("min_gain must be finite")
        if self.n_seeds < 1 or self.horizon < 1 or self.horizon % self.n_seeds:
            raise ValueError("horizon must be a positive multiple of n_seeds")
        if self.route == "EXACT" and (self.n_seeds != 1 or self.min_gain != 0):
            raise ValueError("EXACT runs one seed per case at min_gain 0")
        if self.route != "T":
            if not self.min_gain < self.r:
                raise ValueError(f"min_gain must be below R = {self.r} (else the null is vacuous)")
            if not self.min_gain > -self.r:
                raise ValueError(f"min_gain must exceed -R = {-self.r} (else the null is vacuous)")
        if self.min_effect is not None:
            if not math.isfinite(self.min_effect):
                raise ValueError("min_effect must be finite")
            if not self.min_effect > self.min_gain:
                raise ValueError("min_effect must exceed min_gain (futility needs min_effect > min_gain)")
            if self.route != "T" and not self.min_effect < self.r:
                raise ValueError(f"min_effect must be below R = {self.r} (else the futility null is vacuous)")
        if self.route == "EXACT":
            object.__setattr__(self, "kt", exact.k_table(self.horizon, self.alpha))
        if self.route == "T":
            tpath.check_min_cases(self.n_cases)

    @property
    def n_cases(self) -> int:
        return self.horizon // self.n_seeds

    @property
    def futility(self) -> bool:
        return self.min_effect is not None

    @property
    def m0(self) -> float:
        return emix.null_mean(self.min_gain, self.r)

    @property
    def m1(self) -> float:
        return emix.null_mean(cast(float, self.min_effect), self.r)

    # ---------------------------------------------------------------- state
    def init(self, g: int) -> dict[str, Any]:
        st: dict[str, Any] = {"cases": 0, "b": np.zeros(g, np.int64), "c": np.zeros(g, np.int64),
                              "s": np.zeros(g), "ss": np.zeros(g), "k": np.zeros(g), "maxabs": np.zeros(g)}
        if self.futility and self.route != "T":
            st["F"] = emix.init((g,))
        if self.route == "BET-FIXED":
            st["A"], st["J"] = emix.init((g,)), emix.init((g,))
        return st

    def observe(self, st: dict[str, Any], dcase: np.ndarray, maxabs: np.ndarray | None = None) -> None:
        """One completed case per gate: dcase is its mean paired difference over its seeds (shape (G,))."""
        if st["cases"] == 0:
            st["k"] = np.array(dcase, dtype=float)  # shift: sums run over dcase - k, so no cancellation at |mean| >> sd
        st["cases"] += 1
        dk = dcase - st["k"]
        st["s"] = st["s"] + dk
        st["ss"] = st["ss"] + dk * dk
        st["maxabs"] = np.maximum(st["maxabs"], np.abs(dcase) if maxabs is None else maxabs)
        if self.route == "EXACT":
            st["b"] = st["b"] + (dcase > 0.5)
            st["c"] = st["c"] + (dcase < -0.5)
        if self.route != "T":
            x = np.clip((dcase + self.r) / (2.0 * self.r), 0.0, 1.0)
            if self.futility:
                st["F"] = emix.update(st["F"], x, self.m1, -1)
            if self.route == "BET-FIXED":
                st["A"] = emix.update(st["A"], x, self.m0, +1)
                st["J"] = emix.update(st["J"], x, self.m0, -1)

    def t_stats(self, st: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
        """Mean and se of the per-case means (balanced: equals the CR1 clustered se over rows), v0.1.0 tie floor."""
        c = st["cases"]
        mk = st["s"] / c
        mean = st["k"] + mk
        if c < 2:
            return mean, np.full_like(mean, np.inf)
        var = np.maximum(st["ss"] - c * mk * mk, 0.0) / (c - 1)
        se = np.sqrt(var / c)
        se = np.where(se <= _EPS_FLOOR * st["maxabs"], 0.0, se)
        return mean, se

    def decide(self, st: dict[str, Any], rows: int, u0: np.ndarray | int = 0, u1: np.ndarray | int = 0,
               t_rows: tuple[np.ndarray, np.ndarray] | None = None) -> tuple[np.ndarray, np.ndarray]:
        """Codes and reasons for every gate after `rows` completed rows (a completed case boundary for T and
        BET-FIXED). u0, u1: unread rows with a known parent score 0 or 1 (EXACT cached prefix)."""
        g = st["s"].shape[0]
        code = np.zeros(g, np.int8)
        why = np.zeros(g, np.int8)
        at_end = rows >= self.horizon
        if self.route == "EXACT":
            b, c = st["b"], st["c"]
            f = self.horizon - rows - np.asarray(u0) - np.asarray(u1)
            up_b, up_c = b + u0 + f, c + u1 + f
            kt = self.kt
            acc = b >= kt[b + up_c]
            rej = c >= kt[c + up_b]
            noise = (up_b < kt[up_b + c]) & (up_c < kt[up_c + b])
            final = R_HORIZON if at_end else R_CERT
            for mask, cd, rs in ((acc, ACCEPT, final), (rej, REJECT, final)):
                hit = mask & (code == OPEN)
                code[hit], why[hit] = cd, rs
            self._futility(st, code, why)
            hit = noise & (code == OPEN)
            code[hit], why[hit] = NOISE, final
            return code, why
        if self.route == "BET-FIXED":
            thr = emix.threshold(self.alpha)
            la, lj = emix.value(st["A"]), emix.value(st["J"])
            hit = la >= thr
            code[hit], why[hit] = ACCEPT, R_LCB
            hit = (lj >= thr) & (code == OPEN)
            code[hit], why[hit] = REJECT, R_UCB
            self._futility(st, code, why)
            f = self.n_cases - st["cases"]
            noise = (emix.best_completion(st["A"], f, self.m0, +1) < thr) & (
                emix.best_completion(st["J"], f, self.m0, -1) < thr)
            hit = noise & (code == OPEN)
            code[hit], why[hit] = NOISE, (R_HORIZON if at_end else R_CERT)
            return code, why
        # T
        if at_end:
            if t_rows is not None and g == 1:
                verdict, _, _ = tpath.endpoint(t_rows[0], t_rows[1], self.alpha, self.min_gain)
                code[0] = {"ACCEPT": ACCEPT, "REJECT": REJECT, "NOISE": NOISE}[verdict]
            else:
                mean, se = self.t_stats(st)
                crit = t_ppf(1.0 - self.alpha, st["cases"] - 1)
                ok = (se > 0) & np.isfinite(se)
                code[ok & (mean - crit * se > self.min_gain)] = ACCEPT
                code[ok & (code == OPEN) & (mean + crit * se < self.min_gain)] = REJECT
                code[code == OPEN] = NOISE
            why[:] = R_HORIZON
            return code, why
        if self.futility and rows >= tpath.MIN_ROWS_LOOK and st["cases"] >= tpath.MIN_CASES:
            mean, se = self.t_stats(st)
            rad = tpath.radius_in_se(int(st["cases"]), self.alpha_f, self.n_cases)
            ok = (se > 0) & np.isfinite(se)  # an all-tie prefix carries no variance information (audit P1-5)
            hit = ok & (mean + rad * se < cast(float, self.min_effect)) & (code == OPEN)
            code[hit], why[hit] = FUTILE, R_FUT
        return code, why

    def _futility(self, st: dict[str, Any], code: np.ndarray, why: np.ndarray) -> None:
        if not self.futility:
            return
        hit = (emix.value(st["F"]) >= emix.threshold(self.alpha_f)) & (code == OPEN)
        code[hit], why[hit] = FUTILE, R_FUT


@dataclass
class BatchResult:
    code: np.ndarray  # final verdict code per gate
    why: np.ndarray
    rows: np.ndarray  # rows used at the stop
    gain: np.ndarray  # mean paired difference over the rows used
    b: np.ndarray
    c: np.ndarray

    def rate(self, cd: int) -> float:
        return float(np.mean(self.code == cd))


def run_batch(core: Core, x: np.ndarray) -> BatchResult:
    """Run G gates on complete streams x of shape (G, n_cases, n_seeds) (or (G, n_rows) with one seed), every look,
    through the same decide() the single Gate uses. Returns verdicts and stopping rows."""
    if x.ndim == 2:
        x = x[:, :, None]
    g, n_c, n_s = x.shape
    if n_s != core.n_seeds or n_c < core.n_cases:
        raise ValueError(f"x must have shape (G, >= {core.n_cases}, {core.n_seeds})")
    st = core.init(g)
    code = np.zeros(g, np.int8)
    why = np.zeros(g, np.int8)
    stop = np.full(g, core.horizon)
    csum = np.zeros(g)
    gain = np.zeros(g)
    b_at, c_at = np.zeros(g, np.int64), np.zeros(g, np.int64)
    case_means = x.mean(axis=2)
    case_max = np.abs(x).max(axis=2)
    for j in range(core.n_cases):
        core.observe(st, case_means[:, j], case_max[:, j])
        csum += case_means[:, j] * n_s
        rows = (j + 1) * n_s
        cd, rs = core.decide(st, rows)
        new = (code == OPEN) & (cd != OPEN)
        if new.any():
            code[new], why[new], stop[new] = cd[new], rs[new], rows
            gain[new] = csum[new] / rows
            b_at[new], c_at[new] = st["b"][new], st["c"][new]
        if not (code == OPEN).any():
            break
    return BatchResult(code, why, stop, gain, b_at, c_at)


# ------------------------------------------------------------------------------------------------ the single gate


def check_score(v: Any, outcome: str, bounds: tuple[float, float] | None) -> float:
    """A score inside the declared type, as a float; ContractError otherwise (never coerced, never re-routed)."""
    if isinstance(v, dict):
        if "type" in v and v["type"] != outcome:
            raise ContractError(f"eval declared type {v['type']!r} in a {outcome} gate")
        if "bounds" in v and outcome == "bounded" and bounds is not None and tuple(map(float, v["bounds"])) != bounds:
            raise ContractError(f"eval declared bounds {v['bounds']} in a gate with bounds {bounds}")
        v = v.get("score")
    if isinstance(v, bool) and outcome != "binary":
        raise ContractError(f"a bool score declares binary (4.1), in a {outcome} gate")
    if isinstance(v, (bool, int, float, np.integer, np.floating)):
        x = float(v)
    else:
        raise ContractError(f"score {v!r} is not a number")
    if not math.isfinite(x):
        raise ContractError(f"non-finite score {x}")
    if outcome == "binary" and x not in (0.0, 1.0):
        raise ContractError(f"score {x} outside {{0, 1}} in a binary gate")
    if outcome == "bounded" and bounds is not None and not bounds[0] <= x <= bounds[1]:
        raise ContractError(f"score {x} outside bounds {bounds}")
    return x


def _check_strata(strata: dict[str, str] | None, weights: dict[str, float] | None, cases: Iterable[str]) -> None:
    """Strata (10.3) are checked before any eval call: every scheduled case has a stratum, and weights (if given) are
    finite, non-negative, cover every stratum and have a positive sum."""
    if strata is None:
        if weights is not None:
            raise ValueError("strata_weights needs strata")
        return
    missing = sorted({c for c in cases if c not in strata})
    if missing:
        raise ValueError(f"{len(missing)} scheduled case(s) have no stratum, e.g. {missing[:3]}")
    if weights is not None:
        hs = set(strata.values())
        if not hs <= set(weights):
            raise ValueError(f"strata_weights misses strata {sorted(hs - set(weights))}")
        ws = [float(weights[h]) for h in hs]
        if not all(math.isfinite(w) and w >= 0 for w in ws) or not sum(ws) > 0:
            raise ValueError("strata_weights must be finite, non-negative, with a positive sum")


def _stratum_stats(rows: list[tuple[str, float]]) -> tuple[float, float, int]:
    d = np.array([x for _, x in rows], dtype=float)
    idx: dict[str, int] = {}
    ci = np.array([idx.setdefault(c, len(idx)) for c, _ in rows], dtype=np.int64)
    n_c = len(idx)
    se_h = clustered_se(d, ci) if n_c >= 2 else math.inf
    return float(d.mean()), se_h, n_c


def _stratified_composite(
    used: list[tuple[str, int, float]],
    strata: dict[str, str],
    strata_weights: dict[str, float],
) -> tuple[float, float, float]:
    """Weighted stratified composite (mean, SE, Welch-Satterthwaite df) per DESIGN-V02 section 10.3."""
    by: dict[str, list[tuple[str, float]]] = {}
    for case, _, x in used:
        by.setdefault(strata[case], []).append((case, x))
    tot_w = sum(float(strata_weights[h]) for h in by)
    if tot_w <= 0.0:
        return 0.0, math.inf, 1.0
    comp_mean = 0.0
    var_terms: list[tuple[float, int]] = []
    for h, rows in by.items():
        w = float(strata_weights[h]) / tot_w
        mean_h, se_h, n_c = _stratum_stats(rows)
        comp_mean += w * mean_h
        if w == 0.0:
            continue
        if not math.isfinite(se_h):
            return comp_mean, math.inf, 1.0
        var_terms.append(((w * se_h) ** 2, n_c - 1))
    total_var = sum(v for v, _ in var_terms)
    if total_var <= 0.0:
        return comp_mean, 0.0, float(sum(df_h for _, df_h in var_terms) or 1)
    denom = sum((v * v) / df_h for v, df_h in var_terms if v > 0.0)
    return comp_mean, math.sqrt(total_var), max(1.0, (total_var * total_var) / denom) if denom > 0.0 else 1.0


def _stratified_t_decide(
    used: list[tuple[str, int, float]],
    strata: dict[str, str],
    strata_weights: dict[str, float],
    core: Core,
    rows: int,
) -> tuple[int, int]:
    """T-route endpoint and futility decision using the DESIGN-V02 10.3 weighted stratified composite."""
    mean, se, df = _stratified_composite(used, strata, strata_weights)
    if rows >= core.horizon:
        if se > 0.0 and math.isfinite(se):
            crit = t_ppf(1.0 - core.alpha, df)
            if mean - crit * se > core.min_gain:
                return ACCEPT, R_HORIZON
            if mean + crit * se < core.min_gain:
                return REJECT, R_HORIZON
        return NOISE, R_HORIZON
    n_cases = len({c for c, _, _ in used})
    if core.futility and rows >= tpath.MIN_ROWS_LOOK and n_cases >= tpath.MIN_CASES and se > 0.0 and math.isfinite(se):
        rad = tpath.radius_in_se(max(2, round(df) + 1), core.alpha_f, core.n_cases)
        if mean + rad * se < cast(float, core.min_effect):
            return FUTILE, R_FUT
    return OPEN, 0


def _merge_decls(
    vals: list[tuple[str | None, tuple[float, float] | None, str | None]],
) -> tuple[str | None, tuple[float, float] | None, str | None, Exception | None]:
    o1, b1, s1 = vals[0]
    if len(vals) < 2:
        return o1, b1, s1, None
    o2, b2, s2 = vals[1]
    if o1 != o2 and None not in (o1, o2):
        return None, None, None, ContractError(f"parent and child declare different types: {o1} and {o2}")
    if b1 and b2 and b1 != b2:
        return None, None, None, ContractError(f"parent and child declare different bounds: {b1} and {b2}")
    return (o1 or o2), (b1 or b2), (s1 or s2), None


def _sniff_offline(
    records: Sequence[EvalRecord], parent: str, child: str
) -> tuple[str | None, tuple[float, float] | None, str | None, Exception | None]:
    """Offline type sniff (C102): read declared bool/typed-dict form from confirm records."""
    found: dict[str, tuple[str | None, tuple[float, float] | None, str | None]] = {}
    for r in records:
        if r.split != "confirm" or r.candidate not in (parent, child) or r.candidate in found:
            continue
        try:
            decl = _declared(r.score)
        except ContractError as e:
            return None, None, None, e
        if decl[0] is not None:
            found[r.candidate] = decl
            if len(found) == 2:
                break
    return _merge_decls(list(found.values())) if found else (None, None, None, None)


def _prepare_pools(
    records: Sequence[EvalRecord] | None,
    cases: Sequence[str] | None,
    seeds: Sequence[int] | None,
    sel_cases: set[str],
    outcome: str | None,
    min_gain: float,
) -> tuple[bool, list[str], list[str], list[str], list[str], dict[str, list[int]], list[int] | None]:
    offline_open = records is not None and cases is None
    if offline_open:
        return True, [], [], [], [], {}, None
    if not cases:
        raise ValueError("live mode needs cases")
    case_list = [str(c) for c in cases]
    if len(set(case_list)) != len(case_list):
        raise ValueError("cases must be unique")
    pool_exact = [c for c in case_list if c not in sel_cases]
    pool_all = list(case_list)
    per_case: dict[str, list[int]] = {}
    offline_seeds: list[int] | None = None
    if records is not None and seeds is None:
        per_case, offline_seeds = _offline_case_seeds(records)
    pool = pool_exact if outcome == "binary" and min_gain == 0.0 else pool_all
    return False, case_list, pool_exact, pool_all, pool, per_case, offline_seeds


def _build_gate_schedule(
    *,
    rt: str,
    pool_exact: list[str],
    pool_all: list[str],
    perm: list[str],
    perm_key: tuple[Any, ...],
    stream_seed: int | None,
    seeds: Sequence[int] | None,
    offline_seeds: list[int] | None,
    offline_per_case: dict[str, list[int]],
    sel_seeds: list[int],
    sel_cases: set[str],
    sel_keys: set[tuple[str, int]],
    n_seeds: int,
    stream: Any,
) -> tuple[list[Row], dict[tuple[str, int], int], dict[tuple[str, int], float]]:
    active_pool = pool_exact if rt == "EXACT" else pool_all
    lab = (_offline_labels(offline_seeds, sel_seeds, n_seeds) if offline_seeds is not None
           else _seed_labels(seeds, sel_seeds, n_seeds))
    if not perm or len(perm) != len(active_pool):
        from ams_gate.auto import cache as cache_mod

        rng = np.random.default_rng(cache_mod.H(*perm_key, stream_seed if stream_seed is not None else lab[0]))
        perm = [active_pool[i] for i in rng.permutation(len(active_pool))]
    jmap: dict[tuple[str, int], int] = {}
    known: dict[tuple[str, int], float] = {}
    if stream is not None:
        schedule = [Row(perm[0], lab[0])]
        for j in stream.eligible(sel_cases, sel_keys):
            case, sd = stream.row(j)
            if case == perm[0]:
                continue
            p = stream.cached(j)
            schedule.append(Row(case, sd, p is not None))
            jmap[(case, sd)] = j
            if p is not None:
                known[(case, sd)] = p
        return schedule, jmap, known
    if offline_seeds is not None:
        return _build_offline_schedule(perm, offline_per_case, offline_seeds, sel_seeds, n_seeds), jmap, known
    return [Row(c, s) for c in perm for s in lab], jmap, known


def _offline_case_seeds(records: Sequence[EvalRecord]) -> tuple[dict[str, list[int]], list[int]]:
    per_case: dict[str, set[int]] = {}
    all_seeds: set[int] = set()
    for r in records:
        if r.split == "confirm":
            sd = int(r.seed)
            per_case.setdefault(str(r.case), set()).add(sd)
            all_seeds.add(sd)
    return {c: sorted(s) for c, s in per_case.items()}, sorted(all_seeds)


def _build_offline_schedule(
    perm: list[str],
    per_case: dict[str, list[int]],
    fallback_seeds: list[int],
    sel_seeds: list[int],
    n_seeds: int,
) -> list[Row]:
    rows: list[Row] = []
    for c in perm:
        found = per_case.get(c) or fallback_seeds
        for s in _offline_labels(found, sel_seeds, n_seeds):
            rows.append(Row(c, s))
    return rows


@dataclass
class GateMeta:
    """Fields the verdict reports that the core does not decide."""

    outcome: str = "unbounded"
    type_source: str = "default"
    plan_source: str = "cold"
    min_effect_source: str = "cold"
    selection_gain: float | None = None
    selection_seeds: list[int] = field(default_factory=list)
    prior: tuple[float, float] | None = None
    plan_tau2: float | None = None
    planned_se: Callable[[int, int], float] | None = None  # planned_se(C_t, t)


class Gate:
    """Incremental auto gate. `step(records)` takes EvalRecords of parent and child (any order, any batch) and returns
    a State: KEEP_SAMPLING with the next rows it wants, or terminal with a Verdict. `stop()` is the host's budget cut
    (NOISE, `host_budget`, never ACCEPT)."""

    def __init__(self, core: Core, *, parent: str = "parent", child: str = "child", schedule: Sequence[Row] | None,
                 bounds: tuple[float, float] | None = None, sel_keys: Iterable[tuple[str, int]] = (),
                 sel_cases: Iterable[str] = (), meta: GateMeta | None = None,
                 known_parent: dict[tuple[str, int], float] | None = None, strata: dict[str, str] | None = None,
                 strata_weights: dict[str, float] | None = None, prescreen: Any = None,
                 prescreen_input: Any = None, prescreen_mode: str = "shadow", _prescreen_result: Any = None,
                 allow_egress: str | None = None):
        if parent == child:
            raise ValueError("parent and child must differ")
        self.core, self.parent, self.child = core, parent, child
        self.meta = meta or GateMeta()
        self.bounds = bounds
        self.schedule = list(schedule) if schedule is not None else None
        if self.schedule is not None and len(self.schedule) < core.horizon:
            raise ValueError(f"schedule has {len(self.schedule)} rows, fewer than the horizon {core.horizon}")
        self.sel_keys = set(sel_keys)
        self.sel_cases = set(sel_cases)
        self.known_parent = dict(known_parent or {})
        self.strata = dict(strata) if strata is not None else None  # case -> stratum (10.3): reported, never decided
        self.strata_weights = dict(strata_weights) if strata_weights is not None else None
        _check_strata(self.strata, self.strata_weights,
                      [r.case for r in self.schedule] if self.schedule is not None else ())
        self.cache_used = False
        self.in_contract = True
        self.cells: dict[tuple[str, int], dict[str, float]] = {}
        self.order: list[tuple[str, int]] = []  # offline: complete keys in arrival order
        self.used: list[tuple[str, int, float]] = []
        self.st = core.init(1)
        self._case_rows: list[float] = []
        self._cases_seen: set[str] = set()
        self.calls = 0
        self.cached_parent_calls = 0
        self.prescreen = _prescreen_result
        self._audit_dir: str | None = None  # set when this Gate ran the screen itself and must record its audit (I14)
        if self.prescreen is None and prescreen is not None and prescreen != "none":
            from ams_gate.prescreen.plumbing import input_or_default, resolve_screen, run_prescreen, switch_dir

            screen = resolve_screen(prescreen, mode=prescreen_mode, state_dir=".ams-gate", allow_egress=allow_egress)
            if screen is not None:
                inp = input_or_default(prescreen_input, parent=parent, child=child)
                self.prescreen = run_prescreen(screen, inp, mode=prescreen_mode)
                self._audit_dir = switch_dir(screen, ".ams-gate")
        if self.prescreen is not None:
            from ams_gate.prescreen.plumbing import screened_verdict, should_drop

            if should_drop(self.prescreen, prescreen_mode):
                v = screened_verdict(self.prescreen, mode="auto", alpha=core.alpha, min_gain=core.min_gain,
                                     selection_seeds=self.meta.selection_seeds,
                                     selection_gain=self.meta.selection_gain, outcome=self.meta.outcome,
                                     type_source=self.meta.type_source, route=core.route, horizon=core.horizon)
                self.state = State("SCREENED", 0, core.horizon, verdict=v)
                return
        self.state: State = State("KEEP_SAMPLING", 0, core.horizon, pending=self._pending())

    # -------------------------------------------------------------- input
    def _key_ok(self, case: str, seed: int) -> None:
        if (case, seed) in self.sel_keys or (self.core.route == "EXACT" and case in self.sel_cases):
            raise ValueError(f"confirm row ({case!r}, {seed}) overlaps the selection records (I1)")

    def _ingest(self, r: EvalRecord | dict[str, Any]) -> None:
        if isinstance(r, dict):
            r = EvalRecord.from_dict(r)
        if r.candidate not in (self.parent, self.child):
            return
        if r.split == "selection":
            raise ValueError("selection records go to the gate at construction, never to step() (I1)")
        if r.split != "confirm":
            return
        key = (r.case, int(r.seed))
        self._key_ok(*key)
        if self.strata is not None and r.case not in self.strata:
            raise ContractError(f"case {r.case!r} has no stratum")
        x = check_score(r.score, self.meta.outcome, self.bounds)
        cell = self.cells.setdefault(key, {})
        if r.candidate in cell:
            raise ValueError(f"duplicate confirm record for {r.candidate} on (case, seed) {key}")
        cell[r.candidate] = x
        if len(cell) == 2 and self.schedule is None:
            self.order.append(key)

    def step(self, records: Iterable[EvalRecord | dict[str, Any]] = ()) -> State:
        if self.state.status != "KEEP_SAMPLING":
            return self.state
        try:
            for r in records:
                self._ingest(r)
            self._advance()
        except ContractError as e:
            return self.error(str(e), "contract_error")
        return self.state

    def error(self, message: str, reason: str = "contract_error") -> State:
        self.error_message = message
        self.state = State("ERROR", len(self.used), self.core.horizon, verdict=self._verdict("ERROR", reason))
        return self.state

    def stop(self) -> State:
        """Host budget cut before the horizon: NOISE with stop_reason host_budget (never ACCEPT)."""
        if self.state.status == "KEEP_SAMPLING":
            self.state = State("NOISE", len(self.used), self.core.horizon,
                               verdict=self._verdict("NOISE", "host_budget"))
            self._fold_audit()
        return self.state

    def _fold_audit(self) -> None:
        """Step API only: a Gate that ran its own screen has no parent stream, so an audited outcome folds once, at
        its final verdict (I14). gate()/gate_many() pass the screen result in and record it themselves."""
        if self._audit_dir is not None:
            from ams_gate.prescreen.plumbing import fold_audited

            fold_audited(self.prescreen, self.state.status, self._audit_dir)
            self._audit_dir = None

    # -------------------------------------------------------------- the loop
    def _next_key(self) -> tuple[str, int] | None:
        i = len(self.used)
        if self.schedule is not None:
            return (self.schedule[i].case, self.schedule[i].seed) if i < len(self.schedule) else None
        return self.order[i] if i < len(self.order) else None

    def _decide_step(self, rows: int) -> tuple[int, int]:
        core = self.core
        if core.route == "T" and self.strata is not None and self.strata_weights is not None:
            return _stratified_t_decide(self.used, self.strata, self.strata_weights, core, rows)
        u0, u1 = self._known_ahead()
        t_rows = self._rows_arrays() if (core.route == "T" and rows >= core.horizon) else None
        cd, rs = core.decide(self.st, rows, u0, u1, t_rows)
        return int(cd[0]), int(rs[0])

    def _advance(self) -> None:
        core = self.core
        while len(self.used) < core.horizon:
            key = self._next_key()
            if key is None or len(self.cells.get(key, {})) < 2:
                break
            cell = self.cells[key]
            d = cell[self.child] - cell[self.parent]
            case = key[0]
            if not self._case_rows and case in self._cases_seen:
                raise ValueError(f"case {case!r} repeats: auto rows are distinct cases, case-major over seeds (4.2)")
            if self._case_rows and self.used[-1][0] != case:
                raise ValueError(f"case {case!r} starts before case {self.used[-1][0]!r} has its {core.n_seeds} "
                                 "seeds: the auto scheduler is case-major")
            self._cases_seen.add(case)
            self.used.append((case, key[1], d))
            self._case_rows.append(d)
            if len(self._case_rows) < core.n_seeds:
                continue
            arr = np.array(self._case_rows)
            core.observe(self.st, np.array([arr.mean()]), np.array([np.abs(arr).max()]))
            self._case_rows = []
            rows = len(self.used)
            cd0, rs0 = self._decide_step(rows)
            if cd0 != OPEN:
                name = NAMES[cd0]
                self.state = State(name, rows, core.horizon, verdict=self._verdict(name, REASONS[rs0]))
                self._fold_audit()
                return
        self.state = State("KEEP_SAMPLING", len(self.used), core.horizon, pending=self._pending())

    def _known_ahead(self) -> tuple[int, int]:
        """EXACT on a cached sibling prefix: unread scheduled rows inside the horizon whose parent score is known."""
        if self.core.route != "EXACT" or not self.known_parent or self.schedule is None:
            return 0, 0
        u0 = u1 = 0
        for row in self.schedule[len(self.used):self.core.horizon]:
            p = self.known_parent.get((row.case, row.seed))
            if p == 0.0:
                u0 += 1
            elif p == 1.0:
                u1 += 1
        return u0, u1

    def _pending(self) -> tuple[Row, ...]:
        if self.schedule is None:
            return ()
        return tuple(self.schedule[len(self.used):self.core.horizon])

    def _rows_arrays(self) -> tuple[np.ndarray, np.ndarray]:
        idx: dict[str, int] = {}
        d = np.array([x for _, _, x in self.used], dtype=float)
        ci = np.array([idx.setdefault(c, len(idx)) for c, _, _ in self.used], dtype=np.int64)
        return d, ci

    def _verdict_stats(self) -> tuple[float, float, int, float, float]:
        n = len(self.used)
        if not n:
            return 0.0, math.inf, 0, -math.inf, math.inf
        d, ci = self._rows_arrays()
        n_cases = int(np.unique(ci).size)
        if self.strata is not None and self.strata_weights is not None:
            mean, se, df = _stratified_composite(self.used, self.strata, self.strata_weights)
            if se > 0.0 and math.isfinite(se):
                rad = t_ppf(1.0 - self.core.alpha, df) * se
                return mean, se, n_cases, mean - rad, mean + rad
            return mean, se, n_cases, -math.inf, math.inf
        mean = float(d.mean())
        se = clustered_se(d, ci)
        lo, hi = student_t(d, ci, alpha=self.core.alpha, t_star=n) if n_cases >= 2 else (-math.inf, math.inf)
        return mean, se, n_cases, lo, hi

    # -------------------------------------------------------------- the verdict
    def _verdict(self, name: str, reason: str) -> Verdict:
        core, meta = self.core, self.meta
        n = len(self.used)
        mean, se, n_cases, lo, hi = self._verdict_stats()
        if meta.prior is not None:
            (mu0, tau2), src = meta.prior, "prior"
        elif meta.plan_tau2 is not None:
            mu0, tau2, src = 0.0, meta.plan_tau2, "plan"
        else:
            sev = se if math.isfinite(se) else 0.0
            mu0, tau2, src = 0.0, max(0.0, mean * mean - sev * sev), "self"
        rel, shrunk = kelley_shrink(mean, se, mu0, tau2) if math.isfinite(se) else (0.0, mu0)
        stored = None
        if name == "ACCEPT":
            from ams_gate.auto.estimates import stored_gain

            stored = stored_gain(mean, se, self.accept_threshold(n, n_cases, se), core.min_gain)
        fut_e = None
        if core.futility and core.route != "T" and "F" in self.st:
            fut_e = math.exp(min(float(emix.value(self.st["F"])[0]), 700.0))
        sg = meta.selection_gain
        ratio = None
        if meta.planned_se is not None and n and math.isfinite(se):
            try:
                pse = meta.planned_se(n_cases, n)
                ratio = se / pse if pse > 0 else None
            except (ValueError, ZeroDivisionError):
                ratio = None
        return Verdict(
            verdict=cast(Any, name), n=n, paired_gain=mean, se=se, ci_low=lo, ci_high=hi, reliability=rel,
            reliability_source=cast(Any, src), shrunk_gain=shrunk, stop_reason=cast(Any, reason), mode="auto",
            alpha=float(core.alpha), min_gain=float(core.min_gain), evals=self.calls,
            fresh_seeds=sorted({s for _, s, _ in self.used}), selection_seeds=list(meta.selection_seeds),
            selection_gain=sg, outcome=cast(Any, meta.outcome), type_source=meta.type_source,
            route=cast(Any, core.route), guarantee="asymptotic" if core.route == "T" else "finite",
            horizon=core.horizon, min_effect=core.min_effect, min_effect_source=cast(Any, meta.min_effect_source),
            alpha_f=float(core.alpha_f), futility_e=fut_e, calls=self.calls,
            cached_parent_calls=self.cached_parent_calls, stored_gain=stored,
            selection_shrinkage=(mean / sg if sg not in (None, 0.0) and n else None),
            stratum_gains=self._safe_stratum_gains() if n else None,
            plan_source=cast(Any, meta.plan_source), realized_over_planned_se=ratio,
            counterfactual={"flip": "not_run", "placebo": "not_run"}, cases_used=n_cases,
            prescreen=self.prescreen.to_dict() if self.prescreen is not None else None,
        )

    def _safe_stratum_gains(self) -> dict[str, Any] | None:
        """A verdict never raises from its report-only strata (an ERROR verdict included)."""
        try:
            return self._stratum_gains()
        except (ContractError, ValueError, ZeroDivisionError):
            return None

    def _stratum_gains(self) -> dict[str, Any] | None:
        """DESIGN-V02 10.3: each stratum's raw gain and clustered SE over the rows used, Kelley-shrunk toward the
        weighted mean (gtheory.stratum_gains). Strata with fewer than 2 used cases have no SE and are listed raw only."""
        if self.strata is None:
            return None
        from ams_gate.stats.gtheory import stratum_gains

        by: dict[str, list[tuple[str, float]]] = {}
        for case, _, x in self.used:
            if case not in self.strata:
                raise ContractError(f"case {case!r} has no stratum")
            by.setdefault(self.strata[case], []).append((case, x))
        gains, ses, thin = {}, {}, {}
        for h, rows in by.items():
            d = np.array([x for _, x in rows], dtype=float)
            idx: dict[str, int] = {}
            ci = np.array([idx.setdefault(c, len(idx)) for c, _ in rows], dtype=np.int64)
            if len(idx) >= 2:
                gains[h], ses[h] = float(d.mean()), float(clustered_se(d, ci))
            else:
                thin[h] = {"gain": float(d.mean()), "se": None, "cases": len(idx)}
        out: dict[str, Any] = {"strata": dict(thin), "prior": None, "composite": None}
        if gains:
            w = None
            if self.strata_weights is not None:
                tot = sum(float(self.strata_weights[h]) for h in gains)
                w = {h: float(self.strata_weights[h]) / tot for h in gains}
            sg = stratum_gains(gains, ses, w)
            out["strata"].update(sg["strata"])
            out["prior"], out["composite"] = sg["prior"], sg["composite"]
        return out

    def accept_threshold(self, n: int, n_cases: int, se: float) -> float:
        """The accept threshold in gain units (DESIGN-V02 8): EXACT continuity-corrected, T t_crit, BET-FIXED z."""
        core = self.core
        if core.route == "EXACT":
            m = int(self.st["b"][0] + self.st["c"][0])
            return (2 * exact.k_alpha(m, core.alpha) - 1 - m) / n
        if core.route == "T":
            return core.min_gain + t_ppf(1.0 - core.alpha, max(1, n_cases - 1)) * se
        return core.min_gain + norm_ppf(1.0 - core.alpha) * se


# ------------------------------------------------------------------------------------------------ gate(mode="auto")


def _read_config_outcome(state_dir: str | None) -> tuple[str | None, tuple[float, float] | None]:
    return _read_config(state_dir)[:2]


def _read_config(state_dir: str | None) -> tuple[str | None, tuple[float, float] | None, str]:
    """(outcome, bounds, type_source) from <state_dir>/config.json; type_source "pilot" when init or plan proposed it
    from pilot or history scores (4.1), else "config"."""
    if not state_dir:
        return None, None, "config"
    try:
        doc = json.loads((Path(state_dir) / "config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, None, "config"
    b = doc.get("bounds")
    src = "pilot" if doc.get("type_source") == "pilot" else "config"
    return doc.get("outcome"), (tuple(map(float, b)) if b else None), src  # type: ignore[return-value]


def _declared(v: Any) -> tuple[str | None, tuple[float, float] | None, str | None]:
    """The type an eval's return value declares by its form (bool, or a dict with "type"), never by its value."""
    if isinstance(v, bool):
        return "binary", None, "bool"
    if isinstance(v, dict) and "type" in v:
        t, b = v["type"], v.get("bounds")
        if t not in OUTCOMES:
            raise ContractError(f"eval declared unknown type {t!r}; one of {OUTCOMES}")
        if b is None:
            if t == "bounded":
                raise ContractError("eval declared a bounded type without bounds")
            return str(t), None, "eval"
        try:
            lo, hi = (float(x) for x in b)
        except (TypeError, ValueError) as e:
            raise ContractError(f"eval declared invalid bounds {b!r}") from e
        if not (math.isfinite(lo) and math.isfinite(hi) and lo < hi):
            raise ContractError(f"eval declared invalid bounds {b!r}: need finite lo < hi")
        return str(t), (lo, hi), "eval"
    return None, None, None


def _seed_labels(seeds: Sequence[int] | None, sel_seeds: list[int], n_s: int) -> list[int]:
    if seeds is not None:
        lab = [int(s) for s in seeds]
        if len(set(lab)) != len(lab):
            raise ValueError("seeds must be unique")
        overlap = set(lab) & set(sel_seeds)
        if overlap:
            raise ValueError(f"fresh seeds overlap selection seeds: {sorted(overlap)}")
        if len(lab) < n_s:
            raise ValueError(f"the plan needs {n_s} seeds per case, got {len(lab)}")
        return lab[:n_s]
    base = max(sel_seeds) + 1 if sel_seeds else 0
    return list(range(base, base + n_s))


def _offline_labels(found: list[int], sel_seeds: list[int], n_s: int) -> list[int]:
    """Offline seed labels: the confirm records' own labels, padded with fresh ones while the host has logged fewer
    than the plan's n_s (the gate then asks for those rows: KEEP_SAMPLING)."""
    if not found:
        return _seed_labels(None, sel_seeds, n_s)
    lab = list(found[:n_s])
    nxt = max(lab + list(sel_seeds)) + 1
    while len(lab) < n_s:
        lab.append(nxt)
        nxt += 1
    return lab


def gate_auto(evaluate: Callable[[str, str, int], Any] | None = None, *, parent: str = "parent", child: str = "child",
              cases: Sequence[str] | None = None, seeds: Sequence[int] | None = None,
              records: Sequence[EvalRecord] | None = None, selection: Sequence[EvalRecord] = (), alpha: float = 0.05,
              min_gain: float = 0.0, max_pairs: int = 200, prior: tuple[float, float] | None = None,
              plan: Any = None, bounds: tuple[float, float] | None = None, outcome: str | None = None,
              min_effect: float | None = None, alpha_f: float = 0.20, cache: bool = False,
              horizon: int | None = None, budget: int | None = None, state_dir: str | None = None,
              stream_seed: int | None = None, parent_id: str | None = None, eval_id: str | None = None,
              scorer_version: str = "", executor_flags: Any = None,
              type_source: str | None = None, log_extra: dict[str, Any] | None = None, rotate: bool = True,
              cache_root: str | None = None, return_state: bool = False, shared_rows: bool = False,
              hooked: bool = False, ledger: bool = True, strata: dict[str, str] | None = None,
              strata_weights: dict[str, float] | None = None, prescreen: Any = None,
              prescreen_input: Any = None, prescreen_mode: str = "shadow", _prescreen_result: Any = None,
              _prescreen_state_dir: str | None = None, allow_egress: str | None = None) -> Any:
    """mode="auto" (DESIGN-V02): route by the declared outcome, fix the horizon before the first row, then run Gate."""
    from ams_gate.auto import cache as cache_mod
    from ams_gate.auto import planner
    from ams_gate.gate import _selection_summary, _validate_bounds, _validate_prior

    if (evaluate is None) == (records is None):
        raise ValueError("give exactly one of evaluate (live mode) or records (offline mode)")
    if parent == child:
        raise ValueError("parent and child must differ")
    if max_pairs < 1:
        raise ValueError("max_pairs must be positive")
    if not 0.0 < alpha_f < 0.5:
        raise ValueError("alpha_f must be in (0, 0.5)")
    prior_mt = _validate_prior(prior) if prior is not None else None
    bnds = _validate_bounds(bounds) if bounds is not None else None
    if outcome is not None and outcome not in OUTCOMES:
        raise ValueError(f"outcome must be one of {OUTCOMES}, got {outcome!r}")

    sel = list(selection)
    if records is not None:
        sel += [r for r in records if r.split == "selection"]
    sel_keys, sel_seeds, selection_gain = _selection_summary(sel, parent, child)
    sel_cases = {c for c, _ in sel_keys}

    ps_result = _prescreen_result
    screen = None
    if ps_result is None and prescreen is not None and prescreen != "none":
        from ams_gate.prescreen.plumbing import input_or_default, resolve_screen, run_prescreen

        screen = resolve_screen(prescreen, mode=prescreen_mode, state_dir=state_dir or cache_root or ".ams-gate",
                                allow_egress=allow_egress)
        if screen is not None:
            inp = input_or_default(prescreen_input, parent=parent, child=child, selection=sel)
            ps_result = run_prescreen(screen, inp, mode=prescreen_mode)
    if ps_result is not None:
        from ams_gate.prescreen.plumbing import screened_verdict, should_drop

        if should_drop(ps_result, prescreen_mode):
            v = screened_verdict(ps_result, mode="auto", alpha=alpha, min_gain=min_gain,
                                 selection_seeds=sel_seeds, selection_gain=selection_gain, horizon=horizon)
            if state_dir and ledger:
                from ams_gate.auto.many import append_ledger

                append_ledger(state_dir, v, parent=parent_id or parent, child=child, cache=False,
                              in_contract=True, stats=None, extra=log_extra)
            st = State("SCREENED", 0, int(horizon or 0), verdict=v)
            return (st, None) if return_state else v

    prescreen_state_dir = str(getattr(screen, "state_dir", None) or _prescreen_state_dir or state_dir or cache_root
                              or ".ams-gate")
    audit_recorded = False
    audit_fold_now = True  # no parent stream: each gate is its own epoch, so an audited outcome folds at once (I14)

    def record_audit_outcome(status: str) -> None:
        """Park an audited drop's Stage-1 outcome for the next stream rotation (I14)."""
        nonlocal audit_recorded
        if audit_recorded or ps_result is None or not getattr(ps_result, "audited", False):
            return
        if status not in ("ACCEPT", "REJECT", "NOISE", "FUTILE"):
            return
        try:
            from ams_gate.prescreen.killswitch import record_outcome

            record_outcome(prescreen_state_dir, status == "ACCEPT")
            audit_recorded = True
            if audit_fold_now:
                from ams_gate.prescreen.killswitch import on_rotation

                on_rotation(prescreen_state_dir)
        except OSError:
            pass

    # declared type (4.1), in priority order: the eval's own form (bool, or {"type": ...}), an adapter or user
    # declaration (outcome=, bounds=), outcome in <state_dir>/config.json, else undeclared numeric scores: unbounded
    if outcome is not None:
        t_src = type_source or "user"
    elif bnds is not None:
        outcome, t_src = "bounded", type_source or "user"
    else:
        outcome, cfg_b, t_src = _read_config(state_dir)
        bnds = bnds or cfg_b

    offline_open, case_list, pool_exact, pool_all, pool, offline_per_case, offline_seeds = _prepare_pools(
        records, cases, seeds, sel_cases, outcome, min_gain
    )
    _check_strata(strata, strata_weights, pool)
    perm_key: tuple[Any, ...] = (parent,) if shared_rows else (parent, child)

    def design(outcome_: str, bnds_: tuple[float, float] | None) -> tuple[str, float, Any, Any, Core]:
        """Route, plan, horizon and Core for one declared type: every check that needs no eval call."""
        if outcome_ == "bounded" and bnds_ is None:
            raise ValueError("a bounded outcome needs bounds=(lo, hi)")
        r_ = 1.0 if outcome_ == "binary" else (bnds_[1] - bnds_[0] if bnds_ else math.inf)
        rt_ = route(outcome_, min_gain, "auto")
        pn_ = None if offline_open else len(pool_exact if rt_ == "EXACT" else pool_all)
        plan_ = plan
        # zero-config plan source (2), DESIGN-V02 7.4: the loop's own history of earlier parents, frozen per parent
        if plan_ is None and horizon is None and min_effect is None and state_dir:
            plan_ = planner.frozen_plan(state_dir, parent_id or parent, rt_, max_pairs=max_pairs, pool=pn_,
                                        alpha=alpha, min_gain=min_gain, r=r_ if math.isfinite(r_) else 1.0)
        # horizon (I9): fixed here, before any row enters the gate, from data disjoint from the gate's rows; offline
        # with no case list it never depends on how many rows were supplied (rows that stop short: host budget cut)
        res_ = planner.resolve(plan=plan_, horizon=horizon, route=rt_, pool=pn_, max_pairs=max_pairs,
                               min_effect=min_effect, alpha=alpha, min_gain=min_gain)
        core_ = Core(rt_, res_.horizon, res_.n_seeds, alpha, alpha_f, min_gain, res_.min_effect, r_)
        if pn_ is not None and core_.n_cases > pn_:
            raise ValueError(f"horizon needs {core_.n_cases} distinct confirm cases, the eligible pool has {pn_}")
        return rt_, r_, plan_, res_, core_

    # the parent stream (6): asked for by cache=, live; on the cached EXACT route its own seed labels H(stream_id, j)
    # replace caller seeds (I7 b), on every other route caller seeds are used
    stream = None
    # (off without an eval identity, I7 c: two closures of one name would share a cache)
    eid = _cache_eval_id(cache, eval_id, evaluate)
    if eid and pool_exact:
        sha = cache_mod.eval_config_sha(eid, case_list, scorer_version=scorer_version, executor_flags=executor_flags)
        stream = cache_mod.ParentStream(parent_id or parent, case_list, sha, cache_root or state_dir or ".ams-gate")
        if not stream.eligible(sel_cases, sel_keys):
            stream = None
    # a declared type (user, adapter, config) is checked in full before the first eval call; the eval's own form may
    # still outrank it on row 1 (4.1), and then the design is made again for the type the eval declares
    if outcome is not None and not (outcome == "bounded" and bnds is None):
        design(outcome, bnds)
    # type sniff (4.1): the first row of the uncached schedule (the case permutation every uncached route uses, the
    # first caller seed label), parent and child both scored live before the route is fixed. It never reads the
    # cache (6, I7): on the cached EXACT route this row opens the schedule and the stream's rows follow.
    sniffed: dict[tuple[str, int], tuple[Any, Any]] = {}  # (parent raw, child raw) of the sniffed row
    sniff_calls = 0
    sniff_error: Exception | None = None
    perm: list[str] = []
    if evaluate is not None and pool:
        lab0 = _seed_labels(seeds, sel_seeds, 1)
        rng0 = np.random.default_rng(cache_mod.H(*perm_key, stream_seed if stream_seed is not None else lab0[0]))
        perm = [pool[i] for i in rng0.permutation(len(pool))]
        c0, s0 = perm[0], lab0[0]
        if budget is None or 2 <= budget:
            try:
                p0 = evaluate(parent, c0, s0)
                sniff_calls = 1
                c0v = evaluate(child, c0, s0)
                sniff_calls = 2
            except (ContractError, EvalError) as e:
                sniff_error = e
            else:
                sniffed[(c0, s0)] = (p0, c0v)
                try:
                    o1, b1, s1 = _declared(p0)
                    o2, b2, s2 = _declared(c0v)
                    if o1 != o2 and None not in (o1, o2):
                        raise ContractError(f"parent and child declare different types: {o1} and {o2}")
                    if b1 and b2 and b1 != b2:
                        raise ContractError(f"parent and child declare different bounds: {b1} and {b2}")
                except ContractError as e:
                    sniff_error = e
                    o1 = o2 = None
                if o1 or o2:  # the eval's own form outranks every other source
                    outcome, bnds, t_src = (o1 or o2), (b1 or b2 or bnds), (s1 or s2)
    elif records is not None:
        o_off, b_off, s_off, e_off = _sniff_offline(records, parent, child)
        sniff_error = e_off
        if o_off:
            outcome, bnds, t_src = o_off, (b_off or bnds), s_off
    if outcome is None:
        outcome, t_src = "unbounded", "default"
    try:
        rt, _, plan, resolved, core = design(outcome, bnds)
    except ValueError:
        if sniff_error is None:
            raise
        # the sniffed row already ended the gate (ERROR, no decision): carry it on the smallest valid design
        rt, plan = "EXACT", None
        pn_err = None if offline_open else len(pool_exact)
        resolved = planner.resolve(plan=None, horizon=1, route="EXACT", pool=pn_err, max_pairs=max_pairs,
                                   min_effect=None, alpha=alpha, min_gain=0.0)
        core = Core("EXACT", 1, 1, alpha, alpha_f, 0.0, None, 1.0)

    known: dict[tuple[str, int], float] = {}
    jmap: dict[tuple[str, int], int] = {}
    use_cache = stream is not None and rt == "EXACT" and sniff_error is None
    audit_fold_now = not use_cache  # with a cached stream the outcome waits for its rotation (I10, I14)
    if not use_cache:
        stream = None
    schedule: list[Row] | None = None
    if not offline_open:
        schedule, jmap, known = _build_gate_schedule(
            rt=rt, pool_exact=pool_exact, pool_all=pool_all, perm=perm, perm_key=perm_key,
            stream_seed=stream_seed, seeds=seeds, offline_seeds=offline_seeds,
            offline_per_case=offline_per_case, sel_seeds=sel_seeds, sel_cases=sel_cases,
            sel_keys=sel_keys, n_seeds=core.n_seeds, stream=stream,
        )
    planned_se = planner.planned_se_fn(plan, rt)
    meta = GateMeta(outcome=outcome, type_source=t_src, plan_source=resolved.plan_source,
                    min_effect_source=resolved.min_effect_source, selection_gain=selection_gain,
                    selection_seeds=sel_seeds, prior=prior_mt,
                    plan_tau2=planner.plan_tau2(plan), planned_se=planned_se)
    if rt == "T":
        warnings.warn(tpath.T_CONTRACT, tpath.AsymptoticContractWarning, stacklevel=3)
    g = Gate(core, parent=parent, child=child, schedule=schedule, bounds=bnds if outcome == "bounded" else None,
             sel_keys=sel_keys, sel_cases=sel_cases, meta=meta, known_parent=known, strata=strata,
             strata_weights=strata_weights, _prescreen_result=ps_result)

    if records is not None:
        st = g.step([r for r in records if r.split == "confirm"])
        if st.status == "KEEP_SAMPLING" and return_state and cases is not None:
            return st, g
        _require_pairs(g)
        if st.status == "KEEP_SAMPLING":
            st = g.stop()
    else:
        assert evaluate is not None
        st = g.state
        g.calls += sniff_calls
        new: list[EvalRecord] = []
        if sniff_error is not None:
            st = g.error(str(sniff_error), "contract_error" if isinstance(sniff_error, ContractError) else "eval_error")
        while sniff_error is None:
            st = g.step(new)
            if st.status != "KEEP_SAMPLING":
                break
            if not st.pending:
                st = g.stop()
                break
            row = st.pending[0]
            pre = sniffed.pop((row.case, row.seed), None)
            p_cached = row.parent_cached and stream is not None
            if pre is not None:
                need = 0 if (pre[0] is not None or p_cached) else 1
            else:
                need = 1 if p_cached else 2
            if budget is not None and g.calls + need > budget:
                st = g.stop()
                break
            try:
                if pre is not None:  # the type sniff already scored this row (its calls are counted)
                    p_raw, c_raw = pre
                    if p_raw is None and p_cached:
                        p_raw = known[(row.case, row.seed)]
                        g.cached_parent_calls += 1
                    elif p_raw is None:
                        p_raw = evaluate(parent, row.case, row.seed)
                        g.calls += 1
                elif p_cached:
                    p_raw = known[(row.case, row.seed)]
                    g.cached_parent_calls += 1
                    c_raw = evaluate(child, row.case, row.seed)
                    g.calls += 1
                else:
                    p_raw = evaluate(parent, row.case, row.seed)
                    g.calls += 1
                    c_raw = evaluate(child, row.case, row.seed)
                    g.calls += 1
                p = check_score(p_raw, outcome, g.bounds)
                c = check_score(c_raw, outcome, g.bounds)
            except ContractError as e:
                st = g.error(str(e))
                break
            except EvalError as e:
                st = g.error(str(e), "eval_error")
                break
            if stream is not None and not row.parent_cached and (row.case, row.seed) in jmap:
                stream.store(jmap[(row.case, row.seed)], p)
            new = [EvalRecord(parent, row.case, row.seed, "confirm", p),
                   EvalRecord(child, row.case, row.seed, "confirm", c)]
        record_audit_outcome(st.status)
        if stream is not None and st.status == "ACCEPT" and rotate:
            try:
                from ams_gate.prescreen.killswitch import on_rotation

                on_rotation(prescreen_state_dir)
            except OSError:
                pass
            stream.rotate()  # later siblings never condition on an accepting gate over the same rows (6)
    record_audit_outcome(st.status)
    g.cache_used = use_cache
    # inside the section 6 contract: no cache, or the cache in a hooked loop with bit-only feedback and rotation
    g.in_contract = (not use_cache) or (hooked and rotate)
    v = cast(Verdict, st.verdict)
    if ps_result is not None:
        from ams_gate.prescreen.plumbing import with_prescreen

        v = with_prescreen(v, ps_result)
    if state_dir and ledger:
        from ams_gate.auto.many import append_ledger

        append_ledger(state_dir, v, parent=parent_id or parent, child=child, cache=use_cache,
                      in_contract=g.in_contract, stats=gate_stats(g), extra=log_extra)
    return (st, g) if return_state else v


def gate_stats(g: Gate) -> dict[str, Any]:
    """Sufficient statistics of a finished gate's rows, for history plans (7.4)."""
    d = np.array([x for _, _, x in g.used], dtype=float)
    return {"route": g.core.route, "rows": int(d.size), "cases": len({c for c, _, _ in g.used}),
            "b": int(np.sum(d > 0.5)) if g.core.route == "EXACT" else None,
            "c": int(np.sum(d < -0.5)) if g.core.route == "EXACT" else None,
            "sum": float(d.sum()), "sumsq": float(np.dot(d, d)),
            "ss_dev": float(np.sum((d - d.mean()) ** 2)) if d.size else 0.0, "n_seeds": g.core.n_seeds}


def _cache_eval_id(cache: bool, eval_id: str | None, evaluate: Any) -> str | None:
    """The eval identity a parent stream is keyed by; None (no cache) when the caller named none and the callable's
    name and code do not fix one (I7 c)."""
    from ams_gate.auto import cache as cache_mod

    if not cache or evaluate is None:
        return None
    return eval_id or cache_mod.callable_id(evaluate)


def _require_pairs(g: Gate) -> None:
    """An offline batch is complete: a half-paired (case, seed) is a lost eval, never a row to drop (as v0.1)."""
    missing = [k for k, cell in g.cells.items() if len(cell) != 2]
    if missing:
        more = f" and {len(missing) - 3} more" if len(missing) > 3 else ""
        raise ValueError(f"confirm (case, seed) without both parent and child: {missing[:3]}{more}")


def rotate_parent_stream(evaluate: Any, *, parent: str, cases: Sequence[str], root: str = ".ams-gate",
                         eval_id: str | None = None, scorer_version: str = "",
                         executor_flags: Any = None) -> None:
    """Rotate P's stream after an ACCEPT of one of its children (gate_many rotates once, after all children)."""
    from ams_gate.auto import cache as cache_mod

    eid = eval_id or cache_mod.callable_id(evaluate)
    if eid is None:  # no eval identity, no stream to rotate (I7 c)
        return
    case_list = [str(c) for c in cases]
    sha = cache_mod.eval_config_sha(eid, case_list, scorer_version=scorer_version, executor_flags=executor_flags)
    cache_mod.ParentStream(parent, case_list, sha, root).rotate()
