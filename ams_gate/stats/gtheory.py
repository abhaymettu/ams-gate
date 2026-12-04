"""Generic balanced G-study and D-study (DESIGN-V02 10).

A design is the object of measurement `p` plus facets, each crossed or nested (`s:c`). The G-study computes ANOVA
mean squares from the data cube and solves the expected-mean-square system by the Cornfield-Tukey rules for a fully
random model (Brennan 2001, ch. 3). Raw estimates are kept; negatives are clipped to 0 for use and flagged. The D-study
gives the relative and absolute error variances, G, Phi and the paired-gain SE. Strata (10.3), cost-optimal stratified
allocation (10.4) and the held-out check (10.5) build on it.

Component names follow Brennan: primary facets, then `:` and the nesting facets; the highest-order component (the
residual) carries `,e`. For `p x (s:c)`: `p`, `c`, `s:c`, `pc`, `ps:c,e`.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np

from ams_gate.contracts import VarianceComponents
from ams_gate.stats.core import kelley_shrink, prior_from

SEED_GRID = (1, 2, 3, 5, 10)
FLAG_RATIO = 1.2
FLAG_WINDOW = 10
_V01_KEYS = {"p": "p", "c": "c", "s:c": "s_c", "pc": "pc", "ps:c,e": "ps_c_e"}


@dataclass(frozen=True)
class Design:
    """`facets` is the axis order of the data cube and starts with the object of measurement `p`; `nested` maps a
    facet to the facets it is nested in (`{"s": ("c",)}` for `s:c`). Every other pair of facets is crossed."""

    facets: tuple[str, ...]
    nested: Mapping[str, tuple[str, ...]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        fs = self.facets
        if not fs or fs[0] != "p":
            raise ValueError("the first facet must be the object of measurement 'p'")
        if len(set(fs)) != len(fs) or any(len(f) != 1 or not f.islower() for f in fs):
            raise ValueError("facets must be distinct single lowercase letters")
        for f, parents in self.nested.items():
            if f not in fs or f == "p" or any(g not in fs or g == f for g in parents):
                raise ValueError(f"bad nesting {f}:{''.join(parents)}")

    def parents(self, f: str) -> frozenset[str]:
        """Every facet f is nested in, transitively."""
        out: set[str] = set()
        todo = list(self.nested.get(f, ()))
        while todo:
            g = todo.pop()
            if g not in out:
                out.add(g)
                todo.extend(self.nested.get(g, ()))
        return frozenset(out)

    def effects(self) -> list[frozenset[str]]:
        """All nonempty facet sets closed under nesting, in canonical order (size, then facet order)."""
        order = {f: i for i, f in enumerate(self.facets)}
        out = []
        for k in range(1, len(self.facets) + 1):
            for combo in itertools.combinations(self.facets, k):
                s = frozenset(combo)
                if all(self.parents(f) <= s for f in s):
                    out.append(s)
        return sorted(out, key=lambda s: (len(s), [order[f] for f in self.facets if f in s]))

    def nesting(self, s: frozenset[str]) -> frozenset[str]:
        return frozenset().union(*(self.parents(f) for f in s))

    def name(self, s: frozenset[str]) -> str:
        nest = self.nesting(s)
        primary = "".join(f for f in self.facets if f in s and f not in nest)
        label = primary + (":" + "".join(f for f in self.facets if f in nest) if nest else "")
        return label + (",e" if len(s) == len(self.facets) else "")

    def facet_sets(self) -> dict[str, frozenset[str]]:
        return {self.name(s): s for s in self.effects()}


PXSC = Design(("p", "c", "s"), {"s": ("c",)})
PXJXSC = Design(("p", "j", "c", "s"), {"s": ("c",)})


@dataclass(frozen=True)
class GStudy:
    design: Design
    sizes: dict[str, int]
    ms: dict[str, float]
    df: dict[str, int]
    ems: dict[str, dict[str, int]]  # E[MS_row] = sum over columns of coefficient * sigma2_column
    raw: dict[str, float]
    components: dict[str, float]  # raw clipped at 0; use these
    negative: tuple[str, ...]  # components whose raw estimate was below 0 (flagged)


def _check_sizes(design: Design, sizes: Mapping[str, int]) -> dict[str, int]:
    if set(sizes) != set(design.facets):
        raise ValueError(f"sizes must name every facet {design.facets}")
    out = {f: int(sizes[f]) for f in design.facets}
    if any(n < 1 for n in out.values()):
        raise ValueError("every facet size must be >= 1")
    return out


def ems_table(design: Design, sizes: Mapping[str, int]) -> dict[str, dict[str, int]]:
    """Cornfield-Tukey, random model: E[MS_S] = sum over effects T containing S of (product of n_f, f not in T)
    times sigma2_T."""
    n = _check_sizes(design, sizes)
    effs = design.effects()
    return {design.name(s): {design.name(t): math.prod(n[f] for f in design.facets if f not in t)
                             for t in effs if s <= t} for s in effs}


def gstudy(x: np.ndarray, design: Design = PXSC) -> GStudy:
    """Mean squares from the balanced cube x (axes in `design.facets` order) and the variance components solving
    the EMS system by back-substitution, highest-order component first."""
    x = np.asarray(x, dtype=float)
    if x.ndim != len(design.facets):
        raise ValueError(f"cube has {x.ndim} axes, design {design.facets} needs {len(design.facets)}")
    if not np.all(np.isfinite(x)):
        raise ValueError("scores must be finite")
    sizes = dict(zip(design.facets, x.shape))
    total = x.size
    axis = {f: i for i, f in enumerate(design.facets)}
    means: dict[frozenset[str], np.ndarray] = {}

    def mean(u: frozenset[str]) -> np.ndarray:
        if u not in means:
            drop = tuple(axis[f] for f in design.facets if f not in u)
            means[u] = x.mean(axis=drop, keepdims=True) if drop else x
        return means[u]

    ms: dict[str, float] = {}
    df: dict[str, int] = {}
    for s in design.effects():
        nest = design.nesting(s)
        primary = [f for f in design.facets if f in s and f not in nest]
        eff = np.zeros([sizes[f] if f in s else 1 for f in design.facets])
        for k in range(len(primary) + 1):
            for sub in itertools.combinations(primary, k):
                eff = eff + (-1) ** (len(primary) - k) * mean(frozenset(sub) | nest)
        name = design.name(s)
        df[name] = math.prod(sizes[f] - 1 for f in primary) * math.prod(sizes[f] for f in nest)
        if df[name] < 1:
            raise ValueError(f"component {name} has 0 degrees of freedom: every facet in it needs >= 2 levels")
        ss = total / math.prod(sizes[f] for f in s) * float(np.sum(eff * eff))
        ms[name] = ss / df[name]
    table = ems_table(design, sizes)
    raw: dict[str, float] = {}
    for s in sorted(design.effects(), key=len, reverse=True):
        name = design.name(s)
        row = table[name]
        rest = sum(c * raw[t] for t, c in row.items() if t != name)
        raw[name] = (ms[name] - rest) / row[name]
    order = [design.name(s) for s in design.effects()]
    raw = {k: raw[k] for k in order}
    return GStudy(design, sizes, ms, df, table, raw, {k: max(0.0, v) for k, v in raw.items()},
                  tuple(k for k in order if raw[k] < 0))


def to_variance_components(g: GStudy) -> VarianceComponents:
    """The v0.1 `VarianceComponents` of a p x (s:c) G-study (v0.1 key names)."""
    if g.design != PXSC:
        raise ValueError("v0.1 VarianceComponents exist for the p x (s:c) design only")
    raw = {_V01_KEYS[k]: v for k, v in g.raw.items()}
    return VarianceComponents(raw=raw, **{k: max(0.0, v) for k, v in raw.items()})


def _components(c: Mapping[str, float] | VarianceComponents) -> dict[str, float]:
    if isinstance(c, VarianceComponents):
        return {"p": c.p, "c": c.c, "s:c": c.s_c, "pc": c.pc, "ps:c,e": c.ps_c_e}
    back = {v: k for k, v in _V01_KEYS.items()}
    return {back.get(k, k): float(v) for k, v in c.items()}


@dataclass(frozen=True)
class DStudy:
    sigma2_delta: float  # relative error variance
    sigma2_Delta: float  # absolute error variance
    g: float
    phi: float
    se_gain: float  # SE of a paired gain between two candidates: sqrt(2 sigma2_delta)


def dstudy(components: Mapping[str, float] | VarianceComponents, sizes: Mapping[str, int],
           design: Design = PXSC) -> DStudy:
    """DESIGN-V02 10.2 at D-study sizes n' (every non-p facet). pi(alpha) is the product of n'_f over the non-p
    facets of component alpha; a nested facet's size is per level of its parents."""
    comp = _components(components)
    sets = design.facet_sets()
    if set(comp) != set(sets):
        raise ValueError(f"components must be exactly {sorted(sets)}")
    n = {f: int(sizes[f]) for f in design.facets if f != "p"}
    if any(v < 1 for v in n.values()):
        raise ValueError("D-study sizes must be >= 1")
    rel = absolute = 0.0
    for name, s in sets.items():
        if s == {"p"}:
            continue
        term = comp[name] / math.prod(n[f] for f in s if f != "p")
        if "p" in s:
            rel += term
        else:
            absolute += term
    sp = comp["p"]
    big = rel + absolute

    def ratio(err: float) -> float:
        return 1.0 if sp + err == 0.0 else sp / (sp + err)

    return DStudy(rel, big, ratio(rel), ratio(big), math.sqrt(2.0 * rel))


# ------------------------------------------------------------------ strata (10.3)


def default_weights(pools: Mapping[str, int]) -> dict[str, float]:
    """Stratum weights proportional to the pool sizes."""
    tot = sum(pools.values())
    if tot <= 0 or any(v <= 0 for v in pools.values()):
        raise ValueError("pool sizes must be positive")
    return {h: v / tot for h, v in pools.items()}


def _sigma2_delta_pxsc(comp: Mapping[str, float] | VarianceComponents, n_c: float, n_s: float) -> float:
    c = _components(comp)
    return c["pc"] / n_c + c["ps:c,e"] / (n_c * n_s)


def composite_se(strata: Mapping[str, Mapping[str, float] | VarianceComponents], weights: Mapping[str, float],
                 n_cases: Mapping[str, float], n_seeds: float) -> float:
    """SE of the weighted composite paired gain: SE^2 = sum_h w_h^2 * 2 sigma2_delta,h(n_h, n_s), p x (s:c) per
    stratum. Strata are independent because cases are nested in them."""
    return math.sqrt(sum(weights[h] ** 2 * 2.0 * _sigma2_delta_pxsc(strata[h], n_cases[h], n_seeds) for h in strata))


def stratum_gains(gains: Mapping[str, float], ses: Mapping[str, float],
                  weights: Mapping[str, float] | None = None) -> dict:
    """The verdict's `stratum_gains`: each stratum's raw gain and SE, and its Kelley shrinkage toward the weighted
    mean with tau2 from `prior_from` (v0.1 method of moments). Reported only; decisions use the composite."""
    hs = list(gains)
    if set(ses) != set(hs) or not hs:
        raise ValueError("gains and ses must name the same nonempty strata")
    w = {h: 1.0 / len(hs) for h in hs} if weights is None else {h: float(weights[h]) for h in hs}
    if any(v < 0 for v in w.values()) or not math.isclose(sum(w.values()), 1.0, rel_tol=1e-9):
        raise ValueError("weights must be non-negative and sum to 1")
    _, tau2 = prior_from([gains[h] for h in hs], [ses[h] for h in hs])
    mu0 = sum(w[h] * gains[h] for h in hs)
    strata = {}
    for h in hs:
        rel, shrunk = kelley_shrink(gains[h], ses[h], mu0, tau2)
        strata[h] = {"gain": float(gains[h]), "se": float(ses[h]), "weight": w[h], "shrunk": float(shrunk),
                     "reliability": float(rel)}
    comp = sum(w[h] * gains[h] for h in hs)
    comp_se = math.sqrt(sum(w[h] ** 2 * ses[h] ** 2 for h in hs))
    return {"strata": strata, "prior": {"mu0": mu0, "tau2": tau2}, "composite": {"gain": comp, "se": comp_se}}


# ------------------------------------------------------------------ allocation (10.4)


@dataclass(frozen=True)
class Allocation:
    n_cases: dict[str, int]
    n_seeds: int
    se: float
    cost: float
    target: float


def _strata_inputs(strata, weights, kappa, pools):
    hs = list(strata)
    w = default_weights(pools) if weights is None and pools is not None else (
        {h: 1.0 / len(hs) for h in hs} if weights is None else {h: float(weights[h]) for h in hs})
    k = {h: 2.0 for h in hs} if kappa is None else {h: float(kappa[h]) for h in hs}
    if any(v <= 0 for v in k.values()):
        raise ValueError("kappa (expected cost per row) must be positive")
    cap = None if pools is None else {h: int(pools[h]) for h in hs}
    if cap is not None and any(v < 2 for v in cap.values()):
        raise ValueError("each stratum pool needs at least 2 cases")
    return hs, w, k, cap


def _s2(comp, n_s: int) -> float:
    c = _components(comp)
    return 2.0 * (c["pc"] + c["ps:c,e"] / n_s)


def _ceil(v: float) -> int:
    """Round up, forgiving only float residue (relative 1e-12, the same tolerance allocate() checks the SE with)."""
    return math.ceil(v * (1 - 1e-12))


def _allocate_fixed_ns(hs, w, k, cap, strata, n_s: int, target: float) -> dict[str, int] | None:
    """Lagrange solution n_h = (w_h S_h / sqrt(kappa_h)) (sum_g w_g S_g sqrt(kappa_g)) / budget over the strata
    not at their cap, re-solved until no new stratum hits its cap; then round up, floor 2, cap."""
    s = {h: math.sqrt(_s2(strata[h], n_s)) for h in hs}
    fixed: dict[str, int] = {}
    while True:
        free = [h for h in hs if h not in fixed]
        budget = target ** 2 - sum(w[h] ** 2 * s[h] ** 2 / fixed[h] for h in fixed)
        if free and budget <= 0:
            return None
        lam = sum(w[g] * s[g] * math.sqrt(k[g]) for g in free) / budget if free else 0.0
        cont = {h: w[h] * s[h] / math.sqrt(k[h]) * lam for h in free}
        over = [h for h in free if cap is not None and cont[h] > cap[h]]
        if not over:
            break
        for h in over:
            fixed[h] = cap[h]
    n = {h: fixed.get(h, max(2, _ceil(cont.get(h, 0.0)))) for h in hs}
    if cap is not None:
        n = {h: min(n[h], cap[h]) for h in hs}
    return n


def allocate(strata: Mapping[str, Mapping[str, float] | VarianceComponents], target: float, *,
             weights: Mapping[str, float] | None = None, kappa: Mapping[str, float] | None = None,
             pools: Mapping[str, int] | None = None, seed_grid: Sequence[int] = SEED_GRID) -> Allocation:
    """DESIGN-V02 10.4: the cheapest stratified allocation with composite SE <= target. Cost sum_h n_h n_s kappa_h,
    kappa_h = expected calls per row times per-call cost (default 2: no cache). Searches n_s in `seed_grid`, ties to
    fewer seeds. Raises ValueError naming the smallest achievable SE when no allocation meets the target."""
    if not target > 0:
        raise ValueError("target SE must be positive")
    hs, w, k, cap = _strata_inputs(strata, weights, kappa, pools)
    best: Allocation | None = None
    for n_s in sorted(seed_grid):
        n = _allocate_fixed_ns(hs, w, k, cap, strata, n_s, target)
        if n is None:
            continue
        se = composite_se(strata, w, n, n_s)
        if se > target * (1 + 1e-12):
            continue
        cost = sum(n[h] * n_s * k[h] for h in hs)
        if best is None or cost < best.cost:
            best = Allocation(n, n_s, se, cost, target)
    if best is None:
        assert cap is not None
        min_se = min(composite_se(strata, w, cap, n_s) for n_s in seed_grid)
        raise ValueError(f"no allocation within the pools reaches target SE {target:.6g}; smallest achievable SE is "
                         f"{min_se:.6g}")
    return best


def proportional_allocation(strata: Mapping[str, Mapping[str, float] | VarianceComponents], target: float,
                            n_seeds: int, *, weights: Mapping[str, float] | None = None,
                            kappa: Mapping[str, float] | None = None, pools: Mapping[str, int] | None = None,
                            ) -> Allocation:
    """The baseline of claim H3: n_h proportional to w_h, scaled (rounded up, floor 2) to reach the target SE."""
    hs, w, k, _ = _strata_inputs(strata, weights, kappa, pools)
    lam = sum(w[h] * _s2(strata[h], n_seeds) for h in hs) / target ** 2
    n = {h: max(2, _ceil(lam * w[h])) for h in hs}
    while composite_se(strata, w, n, n_seeds) > target * (1 + 1e-12):  # rounding can leave a hair over
        lam *= 1.001
        n = {h: max(2, _ceil(lam * w[h])) for h in hs}
    return Allocation(n, n_seeds, composite_se(strata, w, n, n_seeds), sum(n[h] * n_seeds * k[h] for h in hs), target)


# ------------------------------------------------------------------ held-out check (10.5)


def planned_se(plan: Mapping[str, float] | VarianceComponents, n_cases: float, rows: float) -> float:
    """Planned paired-gain SE of a p x (s:c) plan at C cases and t rows (t / C seeds per case):
    sqrt(2 (pc / C + ps:c,e / t))."""
    if n_cases < 1 or rows < n_cases:
        raise ValueError("need 1 <= cases <= rows")
    c = _components(plan)
    return math.sqrt(2.0 * (c["pc"] / n_cases + c["ps:c,e"] / rows))


def realized_over_planned(realized_se: float, plan: Mapping[str, float] | VarianceComponents, C_t: int,
                          t: int) -> float:
    """The log's `realized_over_planned_se`: realized SE over the planned SE at the gate's realized (C_t, t), not at
    the horizon (DESIGN-V02 10.5, referee S5)."""
    den = planned_se(plan, C_t, t)
    if den == 0.0:
        raise ValueError("planned SE is 0: the plan's pc and ps:c,e are both 0")
    return float(realized_se) / den


def heldout_flag(ratios_last_10: Sequence[float]) -> bool:
    """True when the median of the last 10 realized-over-planned ratios exceeds 1.2."""
    last = [float(r) for r in list(ratios_last_10)[-FLAG_WINDOW:]]
    return bool(last) and float(np.median(last)) > FLAG_RATIO
