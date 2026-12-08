"""The auto planner (DESIGN-V02 7): horizon, zero-config MDE, pilot/history/cold sources, and `predict()`, which runs
the engine's own decision core on synthetic rows (no separate boundary code)."""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from ams_gate.auto import exact
from ams_gate.auto.engine import ACCEPT, FUTILE, NOISE, REJECT, Core, run_batch
from ams_gate.contracts import EvalRecord, Plan, VarianceComponents, read_jsonl
from ams_gate.stats.core import norm_cdf, norm_ppf
from ams_gate.stats.gstudy import dstudy_se

N_MIN = 10  # the planner refuses n < 10 (DESIGN-V02 7.2, 12)
HISTORY_GATES = 20
BINARY_PILOT_MIN = 50  # scores all in {0, 1} needed before `plan` proposes outcome binary


@dataclass(frozen=True)
class AutoPlan:
    """A frozen auto plan: route, horizon (rows), seeds per case, futility target, and the fitted model."""

    route: str
    horizon: int
    n_seeds: int
    min_effect: float | None
    min_effect_source: str  # user | mde | cold
    plan_source: str  # pilot | history | cold | user
    alpha: float = 0.05
    power: float = 0.8
    achieved_power: float | None = None
    min_gain: float = 0.0
    d_hat: float | None = None  # pooled discordance rate (binary)
    sd: float | None = None  # sd of one row's paired difference (bounded, unbounded)
    components: dict[str, float] | None = None  # v0.1 p x (s:c) components when the pilot had them
    cache_share: float = 0.0  # expected share of rows whose parent score is cached
    power_cost_vs_t: float | None = None  # BET-FIXED: power of T minus power of BET-FIXED at min_effect
    parent: str | None = None  # the incumbent this plan is frozen for
    r: float = 1.0
    notes: list[str] = field(default_factory=list)
    sim_power: float | None = None  # T: P(ACCEPT) at min_effect from simulating the gate on the plan's law (7.2)

    def to_dict(self) -> dict[str, Any]:
        """Standard JSON: the T route's unbounded range r = inf is written as null (I1, allow_nan=False)."""
        d = asdict(self)
        d["r"] = d["r"] if math.isfinite(d["r"]) else None
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> AutoPlan:
        kw = {k: d[k] for k in cls.__dataclass_fields__ if k in d}
        if "r" in kw and kw["r"] is None:
            kw["r"] = math.inf
        return cls(**kw)

    def summary(self) -> str:
        eff = "off" if self.min_effect is None else f"{self.min_effect:.4g} ({self.min_effect_source})"
        pw = "" if self.achieved_power is None else f", power {self.achieved_power:.2f}"
        return (f"plan: {self.route} horizon {self.horizon} rows ({self.n_seeds} seed/case), futility at {eff}{pw}"
                f" [{self.plan_source}]")


@dataclass(frozen=True)
class Resolved:
    horizon: int
    n_seeds: int
    min_effect: float | None
    plan_source: str
    min_effect_source: str


def resolve(*, plan: Any, horizon: int | None, route: str, pool: int | None, max_pairs: int,
            min_effect: float | None, alpha: float, min_gain: float) -> Resolved:
    """The horizon and futility target of one gate, fixed before its first row (I9). A user min_effect always wins;
    with no plan the gate is cold: n = min(max_pairs, pool) and futility off unless min_effect is given (4.4).
    `pool=None` (offline, no case list): no pool cap, so n never depends on how many rows were supplied."""
    del alpha, min_gain
    n_s, me, me_src = 1, min_effect, ("user" if min_effect is not None else "cold")
    if horizon is not None:
        n, src = int(horizon), "user"
    elif isinstance(plan, AutoPlan):
        if plan.route != route:
            raise ValueError(f"the plan was made for route {plan.route}, this gate routes to {route}")
        n, n_s, src = plan.horizon, plan.n_seeds, plan.plan_source
        if min_effect is None:
            me, me_src = plan.min_effect, (plan.min_effect_source if plan.min_effect is not None else "cold")
    elif isinstance(plan, Plan) and route == "T":
        n, n_s, src = plan.n_cases * plan.n_seeds, plan.n_seeds, "pilot"
        if min_effect is None:
            me, me_src = plan.min_effect, "user"
    else:
        n, src = (max_pairs if pool is None else min(max_pairs, pool * n_s)), "cold"
    n = min(n, max_pairs)
    if pool is not None:
        n = min(n, pool * n_s)  # rows are distinct cases (EXACT), or n_s seeds on each distinct case
    n -= n % n_s
    if n < n_s:
        raise ValueError(f"no rows to gate: horizon {n}, eligible pool {pool}")
    return Resolved(n, n_s, me, src, me_src)


def plan_tau2(plan: Any) -> float | None:
    if isinstance(plan, Plan):
        return 2.0 * plan.components.p
    if isinstance(plan, AutoPlan) and plan.components:
        return 2.0 * plan.components["p"]
    return None


def _vc(d: dict[str, float]) -> VarianceComponents:
    """v0.1 component keys, or the gtheory engine's ("s:c", "ps:c,e")."""
    return VarianceComponents(p=d["p"], c=d["c"], s_c=d.get("s_c", d.get("s:c", 0.0)), pc=d["pc"],
                              ps_c_e=d["ps_c_e"] if "ps_c_e" in d else d["ps:c,e"])


def planned_se_fn(plan: Any, route: str) -> Callable[[int, int], float] | None:
    """planned_se(C_t, t): the plan's SE at the gate's realized cases and rows, not at the horizon (10.5)."""
    if isinstance(plan, Plan):
        vc = plan.components
        return lambda c, t: dstudy_se(vc, c, max(1, t // max(1, c)))
    if not isinstance(plan, AutoPlan):
        return None
    if plan.components:
        vc2 = _vc(plan.components)
        return lambda c, t: dstudy_se(vc2, c, max(1, t // max(1, c)))
    if route == "EXACT" and plan.d_hat:
        dh = plan.d_hat
        return lambda c, t: math.sqrt(dh / t)
    if plan.sd:
        sd = plan.sd
        return lambda c, t: sd / math.sqrt(t)
    return None


# ------------------------------------------------------------------------------------------------ synthetic rows


def _clipped_gaussian_mean(mu: float, s: float, r: float) -> float:
    a, b = (-r - mu) / s, (r - mu) / s
    pa, pb = norm_cdf(a), norm_cdf(b)
    inv_sqrt_2pi = 0.3989422804014327
    fa = math.exp(-0.5 * a * a) * inv_sqrt_2pi
    fb = math.exp(-0.5 * b * b) * inv_sqrt_2pi
    return -r * pa + r * (1.0 - pb) + mu * (pb - pa) + s * (fa - fb)


def _match_clipped_mu(delta: float, s: float, r: float) -> float:
    """Shift mu so E[clip(mu + s*Z, -r, r)] == delta for bounded Gaussian synthetic laws."""
    if s <= 0.0 or not math.isfinite(r) or delta == 0.0:
        return delta
    target = max(-r * (1.0 - 1e-9), min(r * (1.0 - 1e-9), delta))
    lo, hi = -r - 8.0 * s, r + 8.0 * s
    for _ in range(50):
        mid = 0.5 * (lo + hi)
        if _clipped_gaussian_mean(mid, s, r) < target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def synth(route: str, n_rows: int, n_seeds: int, delta: float, g: int, rng: np.random.Generator, *,
          d_hat: float | None = None, sd: float | None = None, components: dict[str, float] | None = None,
          r: float = 1.0) -> np.ndarray:
    """Synthetic paired differences, shape (g, n_rows // n_seeds, n_seeds). Binary: the three-point law
    q+ = (d + Delta)/2, q- = (d - Delta)/2. Otherwise Gaussian with the plan's variance, clustered by case when
    n_seeds > 1 (mean-matched and clipped to [-R, R] when bounded)."""
    n_c = n_rows // n_seeds
    if d_hat is not None:
        dl = max(-d_hat, min(d_hat, delta))
        qp, qm = (d_hat + dl) / 2.0, (d_hat - dl) / 2.0
        u = rng.random((g, n_c, n_seeds))
        return (u < qp).astype(float) - ((u >= qp) & (u < qp + qm)).astype(float)
    if components:
        case_sd, row_sd = math.sqrt(2.0 * components["pc"]), math.sqrt(2.0 * components["ps_c_e"])
    else:
        case_sd, row_sd = 0.0, float(sd if sd is not None else 1.0)
    total_sd = math.hypot(case_sd, row_sd)
    mu = _match_clipped_mu(delta, total_sd, r) if math.isfinite(r) else delta
    x = mu + case_sd * rng.standard_normal((g, n_c, 1)) + row_sd * rng.standard_normal((g, n_c, n_seeds))
    return np.clip(x, -r, r) if math.isfinite(r) else x


def _core(route: str, horizon: int, n_seeds: int, alpha: float, alpha_f: float, min_gain: float,
          min_effect: float | None, r: float) -> Core:
    return Core(route, horizon, n_seeds, alpha, alpha_f, min_gain, min_effect, r if route != "T" else math.inf)


def _sim_power(route: str, n: int, n_s: int, delta: float, alpha: float, min_gain: float, r: float, reps: int,
               seed: int, *, min_effect: float | None = None, alpha_f: float = 0.20, **law: Any) -> float:
    core = _core(route, n, n_s, alpha, alpha_f, min_gain, min_effect, r)
    x = synth(route, n, n_s, delta, reps, np.random.default_rng(seed), r=r, **law)
    return run_batch(core, x).rate(ACCEPT)


# ------------------------------------------------------------------------------------------------ plans


def _t_design(max_pairs: int, pool: int | None, components: dict[str, float] | None, row_var: float,
              min_effect: float | None, min_gain: float, z: float) -> tuple[int, int, float]:
    """T horizon (7.2, section 10): (n_cases, n_seeds) from the D-study. With min_effect: the fewest rows with
    SE <= (min_effect - min_gain) / (z_{1-alpha} + z_power), at most max_pairs rows and `pool` cases; when no design
    reaches it (or with no min_effect), the design with the smallest SE inside the caps. Without components: one
    seed per case and SE = sqrt(row_var / n)."""
    case_cap = min(max_pairs, pool) if pool is not None else max_pairs
    if case_cap < N_MIN:
        raise ValueError(f"the planner refuses fewer than {N_MIN} cases: the cap is {case_cap}")
    if components:
        vc = _vc(components)
        seeds = range(1, max_pairs // N_MIN + 1)

        def se_of(n_c: int, n_s: int) -> float:
            return dstudy_se(vc, n_c, n_s)

        def var_num(n_s: int) -> float:  # SE^2 * n_cases
            return 2.0 * (vc.pc + vc.ps_c_e / n_s)
    else:
        seeds = range(1, 2)

        def se_of(n_c: int, n_s: int) -> float:
            return math.sqrt(row_var / n_c)

        def var_num(n_s: int) -> float:
            return row_var
    widest = [(min(case_cap, max_pairs // n_s), n_s) for n_s in seeds if min(case_cap, max_pairs // n_s) >= N_MIN]
    if min_effect is not None:
        target = (min_effect - min_gain) / z
        ok = []
        for n_c_max, n_s in widest:
            n_c = max(N_MIN, math.ceil(var_num(n_s) / (target * target) - 1e-9))
            while n_c > N_MIN and se_of(n_c - 1, n_s) <= target:
                n_c -= 1
            while n_c <= n_c_max and se_of(n_c, n_s) > target:
                n_c += 1
            if n_c <= n_c_max:
                ok.append((n_c, n_s))
        if ok:
            n_c, n_s = min(ok, key=lambda d: (d[0] * d[1], d[1]))
            return n_c, n_s, se_of(n_c, n_s)
    n_c, n_s = min(widest, key=lambda d: (se_of(*d), d[0] * d[1]))
    return n_c, n_s, se_of(n_c, n_s)


def make_plan(route: str, *, max_pairs: int = 200, pool: int | None = None, min_effect: float | None = None,
              alpha: float = 0.05, power: float = 0.8, min_gain: float = 0.0, d_hat: float | None = None,
              sd: float | None = None, components: dict[str, float] | None = None, r: float = 1.0,
              source: str = "pilot", parent: str | None = None, cache_share: float = 0.0, sims: int = 400,
              seed: int = 0) -> AutoPlan:
    """Horizon (7.2) and zero-config MDE (7.3). With min_effect: the smallest n reaching `power` (capped; the plan
    reports the achieved power). Without: n at the cap and min_effect = the MDE there."""
    cap = min(max_pairs, pool) if pool is not None else max_pairs
    if cap < N_MIN:
        raise ValueError(f"the planner refuses n < {N_MIN}: the cap is {cap}")
    if not 0.0 < alpha < power < 1.0:
        raise ValueError("the plan needs 0 < alpha < power < 1")
    z = norm_ppf(1.0 - alpha) + norm_ppf(power)
    notes: list[str] = []
    if route == "EXACT":
        if min_gain != 0.0:
            raise ValueError("an EXACT plan runs at min_gain 0")
        if min_effect is not None and not 0.0 < min_effect < 1.0:
            raise ValueError("an EXACT min_effect must lie in (0, 1)")
        if not d_hat or d_hat <= 0.0:
            raise ValueError("an EXACT plan needs a pooled discordance rate d_hat > 0")
        if min_effect is not None:
            n, pw = exact.horizon_for(min_effect, d_hat, power, alpha, cap, N_MIN)
            me, src = min_effect, "user"
        else:
            n = cap
            me = exact.mde(n, d_hat, power, alpha)
            src = "mde" if me is not None else "cold"
            if me is None:
                notes.append("no effect up to d_hat reaches the power at the cap: futility off")
            pw = exact.pi_n(n, me, d_hat, alpha) if me is not None else None
        return AutoPlan("EXACT", n, 1, me, src, source, alpha, power, pw, 0.0, d_hat=d_hat, parent=parent,
                        cache_share=cache_share, notes=notes)
    if not 0.0 < alpha < power < 1.0:
        raise ValueError("the plan needs 0 < alpha < power < 1")
    if min_effect is not None and not min_effect > min_gain:
        raise ValueError("min_effect must exceed min_gain")
    if components:
        components = {"p": components["p"], "c": components["c"], "s_c": components.get("s_c", components.get("s:c", 0.0)),
                      "pc": components["pc"], "ps_c_e": components.get("ps_c_e", components.get("ps:c,e", 0.0))}
    row_var = 2.0 * (components["pc"] + components["ps_c_e"]) if components else float(sd or 0.0) ** 2
    if row_var <= 0.0 and d_hat:
        row_var = d_hat  # binary: Var(x) = d - Delta^2, about d near the null
    if row_var <= 0.0:
        raise ValueError("the plan needs a positive paired-difference variance")
    if route == "T":
        n_c, n_s, se = _t_design(max_pairs, pool, components, row_var, min_effect, min_gain, z)
        n = n_c * n_s
        if min_effect is not None:
            me, src = min_effect, "user"
        else:
            me, src = min_gain + z * se, "mde"
        pw = 1.0 - norm_cdf(norm_ppf(1.0 - alpha) - (me - min_gain) / se)
        law: dict[str, Any] = {"components": components} if components else {"sd": math.sqrt(row_var)}
        sim = _sim_power("T", n, n_s, me, alpha, min_gain, math.inf, sims, seed, min_effect=me, **law)  # 7.2: checked by simulation
        return AutoPlan("T", n, n_s, me, src, source, alpha, power, pw, min_gain, sd=math.sqrt(row_var),
                        components=components, parent=parent, r=math.inf, notes=notes, sim_power=sim)
    # BET-FIXED: no closed form, so horizon and MDE come from simulating the procedure itself
    law: dict[str, Any] = {"d_hat": d_hat} if d_hat else {"sd": math.sqrt(row_var)}
    hi_eff = (d_hat if d_hat else r) * 0.999
    if min_effect is None:
        n = cap
        lo, hi = min_gain, hi_eff
        if _sim_power("BET-FIXED", n, 1, hi, alpha, min_gain, r, sims, seed, min_effect=hi, **law) < power:
            me, src = None, "cold"
            notes.append("no effect below R reaches the power at the cap: futility off")
        else:
            for _ in range(14):
                mid = 0.5 * (lo + hi)
                if _sim_power("BET-FIXED", n, 1, mid, alpha, min_gain, r, sims, seed, min_effect=mid, **law) >= power:
                    hi = mid
                else:
                    lo = mid
            me, src = hi, "mde"
    else:
        me, src = min_effect, "user"
        n = cap
        lo_n, hi_n = N_MIN, cap
        if _sim_power("BET-FIXED", cap, 1, me, alpha, min_gain, r, sims, seed, min_effect=me, **law) >= power:
            while hi_n - lo_n > 1:
                mid = (lo_n + hi_n) // 2
                if _sim_power("BET-FIXED", mid, 1, me, alpha, min_gain, r, sims, seed, min_effect=me, **law) >= power:
                    hi_n = mid
                else:
                    lo_n = mid
            n = hi_n
    pw = _sim_power("BET-FIXED", n, 1, me, alpha, min_gain, r, sims, seed, min_effect=me, **law) if me is not None else None
    cost = None
    if me is not None and pw is not None:
        cost = 1.0 - norm_cdf(norm_ppf(1.0 - alpha) - (me - min_gain) / math.sqrt(row_var / n)) - pw
    return AutoPlan("BET-FIXED", n, 1, me, src, source, alpha, power, pw, min_gain, d_hat=d_hat,
                    sd=None if d_hat else math.sqrt(row_var), parent=parent, power_cost_vs_t=cost, r=r, notes=notes)


def pilot_stats(records: Sequence[EvalRecord]) -> dict[str, Any]:
    """Pooled pilot statistics over every pair of candidates scored on the same (case, seed): discordance rate,
    paired-difference sd, all-binary flag, and v0.1 p x (s:c) components when the pilot is balanced."""
    by_key: dict[tuple[str, int], dict[str, float]] = {}
    for r in records:
        by_key.setdefault((r.case, r.seed), {})[r.candidate] = r.score
    diffs: list[float] = []
    for cell in by_key.values():
        names = sorted(cell)
        diffs += [cell[b] - cell[a] for i, a in enumerate(names) for b in names[i + 1:]]
    if not diffs:
        raise ValueError("the pilot needs at least two candidates scored on the same (case, seed)")
    scores = [r.score for r in records]
    d = np.array(diffs)
    out: dict[str, Any] = {"n_scores": len(scores), "binary": all(s in (0.0, 1.0) for s in scores),
                           "d_hat": float(np.mean(d != 0.0)), "sd": float(d.std(ddof=1)) if d.size > 1 else 0.0,
                           "components": None}
    try:
        from ams_gate.stats.gstudy import _cube, gstudy

        vc = gstudy(_cube(records)[0])
        out["components"] = {"p": vc.p, "c": vc.c, "s_c": vc.s_c, "pc": vc.pc, "ps_c_e": vc.ps_c_e}
    except ValueError:
        pass
    return out


def propose_outcome(stats: dict[str, Any]) -> str | None:
    """binary when at least 50 pilot or history scores are all in {0, 1} (4.1); else no proposal."""
    return "binary" if stats["binary"] and stats["n_scores"] >= BINARY_PILOT_MIN else None


def write_outcome_config(state_dir: str, outcome: str, type_source: str = "pilot") -> bool:
    """Write `outcome` to <state_dir>/config.json once; an existing outcome is kept. True when written."""
    path = Path(state_dir) / "config.json"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        doc = {}
    if doc.get("outcome"):
        return False
    doc.update(outcome=outcome, type_source=type_source)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"config.json.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)  # atomic, and replaces a link at the path instead of writing through it
    return True


def history_stats(state_dir: str, parent: str | None) -> dict[str, Any] | None:
    """Pooled row statistics of the last <= 20 gates of earlier parents (7.4): gates logged before `parent`'s first
    gate, against other parents. None when there are none."""
    from ams_gate.auto.many import read_ledger

    entries = read_ledger(state_dir)
    if parent is not None:
        first = next((i for i, e in enumerate(entries) if e.get("parent") == parent), len(entries))
        entries = [e for e in entries[:first] if e.get("parent") != parent]
    # completed gates only: an ERROR gate carries no decision and its rows stop wherever the error fell (4.1)
    entries = [e for e in entries if e.get("stats") and e["stats"].get("rows", 0) >= 2
               and (e.get("verdict") or {}).get("verdict") != "ERROR"][-HISTORY_GATES:]
    if not entries:
        return None
    rows = sum(e["stats"]["rows"] for e in entries)
    disc = [e["stats"] for e in entries if e["stats"].get("b") is not None]
    ss_within = sum(s["ss_dev"] if "ss_dev" in s else s["sumsq"] - s["sum"] ** 2 / s["rows"]
                    for s in (e["stats"] for e in entries))
    dof = sum(e["stats"]["rows"] - 1 for e in entries)
    return {"gates": len(entries), "rows": rows,
            "d_hat": (sum(s["b"] + s["c"] for s in disc) / sum(s["rows"] for s in disc)) if disc else None,
            "sd": math.sqrt(max(ss_within, 0.0) / dof) if dof > 0 else None,
            "parents": sorted({str(e.get("parent")) for e in entries})}


def frozen_plan(state_dir: str, parent: str, route: str, *, max_pairs: int = 200, pool: int | None = None,
                alpha: float = 0.05, power: float = 0.8, min_gain: float = 0.0, r: float = 1.0) -> AutoPlan | None:
    """The plan for every sibling gate against `parent`: read when frozen, else fitted from earlier parents' history
    and frozen now (I9). None on a cold start (no history), which the gate then runs as cold."""
    path = Path(state_dir) / "plans" / f"{_safe(parent)}.json"
    # the plan is frozen per parent (I9); it is reused only for the same test (route, levels, range). Caps (max_pairs,
    # pool) are applied by resolve() at each gate, so a smaller pool clamps the horizon, never the frozen MDE's level
    key = {"route": route, "alpha": alpha, "power": power, "min_gain": min_gain, "r": r if math.isfinite(r) else None}
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc.get("frozen_for") == key:  # the frozen plan answers this gate's inputs only, never changed ones
            return AutoPlan.from_dict(doc)
    except (OSError, ValueError, TypeError):
        pass
    hist = history_stats(state_dir, parent)
    if hist is None:
        return None
    try:
        if route == "EXACT" and hist["d_hat"]:
            pl = make_plan("EXACT", max_pairs=max_pairs, pool=pool, d_hat=hist["d_hat"], alpha=alpha, power=power,
                           source="history", parent=parent)
        elif route != "EXACT" and hist["sd"]:
            pl = make_plan(route, max_pairs=max_pairs, pool=pool, sd=hist["sd"], alpha=alpha, power=power,
                           min_gain=min_gain, r=r, source="history", parent=parent,
                           d_hat=hist["d_hat"] if route == "BET-FIXED" and hist["d_hat"] else None)
        else:
            return None
    except ValueError:
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({**pl.to_dict(), "frozen_for": key}, sort_keys=True, allow_nan=False), encoding="utf-8")
    return pl


def _safe(s: str) -> str:
    from ams_gate.auto.cache import _file_id

    return _file_id(s)


# ------------------------------------------------------------------------------------------------ predict


def predict(plan: AutoPlan, deltas: Sequence[float] | None = None, R: int = 2000, seed: int = 0,
            alpha_f: float = 0.20) -> dict[str, Any]:
    """Run the engine's decision core on R synthetic gates per Delta (7.3). Per Delta: P(ACCEPT), P(REJECT),
    P(FUTILE), P(NOISE), E[pairs], E[calls] (with the plan's cache share), pair quantiles and the CDF of pairs given
    ACCEPT."""
    m = plan.min_effect if plan.min_effect is not None else (plan.d_hat or plan.sd or 1.0) / 4.0
    ds = list(deltas) if deltas is not None else [-m, 0.0, m, 2.0 * m]
    core = _core(plan.route, plan.horizon, plan.n_seeds, plan.alpha, alpha_f, plan.min_gain, plan.min_effect, plan.r)
    rng = np.random.default_rng(seed)
    out: dict[str, Any] = {"route": plan.route, "horizon": plan.horizon, "R": R, "seed": seed, "deltas": {}}
    grid = sorted({max(1, round(plan.horizon * q / 10)) for q in range(1, 11)})
    for dl in ds:
        x = synth(plan.route, plan.horizon, plan.n_seeds, dl, R, rng, d_hat=plan.d_hat,
                  sd=plan.sd if not plan.components else None, components=plan.components, r=plan.r)
        res = run_batch(core, x)
        acc = res.code == ACCEPT
        pairs = res.rows.astype(float)
        out["deltas"][repr(float(dl))] = {
            "delta": float(dl), "p_accept": res.rate(ACCEPT), "p_reject": res.rate(REJECT),
            "p_futile": res.rate(FUTILE), "p_noise": res.rate(NOISE), "e_pairs": float(pairs.mean()),
            "e_calls": float(pairs.mean() * (2.0 - plan.cache_share)),
            "q_pairs": {str(q): float(np.quantile(pairs, q / 100)) for q in (10, 50, 90)},
            "cdf_pairs_given_accept": ([[t, float(np.mean(pairs[acc] <= t))] for t in grid] if acc.any() else []),
        }
    return out


# ------------------------------------------------------------------------------------------------ CLI


def cli_plan(argv: list[str]) -> int:
    """`ams-gate plan [pilot.jsonl]` (v0.2: pilot, else history) or the v0.1 form `--pilot F --min-effect X`."""
    if "--pilot" in argv:
        from ams_gate.stats.gstudy import cli_plan as v01

        return v01(argv)
    ap = argparse.ArgumentParser(prog="ams-gate plan", description="Auto plan: horizon, MDE, predicted gate costs.")
    ap.add_argument("pilot", nargs="?", help="pilot EvalRecord .jsonl; history from .ams-gate/log when omitted")
    ap.add_argument("--state-dir", default=".ams-gate")
    ap.add_argument("--outcome", choices=("binary", "bounded", "unbounded"))
    ap.add_argument("--bounds", help="LO,HI for a bounded outcome")
    ap.add_argument("--parent", help="incumbent to freeze the plan for (history source)")
    ap.add_argument("--min-effect", type=float)
    ap.add_argument("--min-gain", type=float, default=0.0)
    ap.add_argument("--alpha", type=float, default=0.05)
    ap.add_argument("--power", type=float, default=0.8)
    ap.add_argument("--max-pairs", type=int, default=200)
    ap.add_argument("--pool", type=int, help="eligible confirm cases")
    ap.add_argument("--predict", type=int, default=0, metavar="R", help="also run predict() with R gates per Delta")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 2
    from ams_gate.auto.engine import route as route_fn

    try:
        outcome, type_source = args.outcome, "user"
        from ams_gate.gate import _validate_bounds

        lo_hi = _validate_bounds(tuple(float(x) for x in args.bounds.split(","))) if args.bounds else None
        if outcome == "bounded" and lo_hi is None:
            raise ValueError("--outcome bounded needs --bounds lo,hi")
        if args.pilot:
            st = pilot_stats(read_jsonl(args.pilot))
            source = "pilot"
        else:
            hist = history_stats(args.state_dir, args.parent)
            if hist is None:
                raise ValueError("no pilot given and no history in the ledger: the first gate runs cold")
            st = {"d_hat": hist["d_hat"], "sd": hist["sd"], "components": None, "binary": False, "n_scores": 0}
            source = "history"
        if outcome is None:  # 4.1: a declared outcome in config.json ranks above a proposal from the scores
            from ams_gate.auto.engine import _read_config

            outcome, cfg_b, cfg_src = _read_config(args.state_dir)
            if outcome is not None:
                type_source = cfg_src
                lo_hi = lo_hi or cfg_b
        if outcome is None and lo_hi is not None:  # --bounds alone declares bounded (4.1: a user declaration)
            outcome, type_source = "bounded", "user"
        if outcome is None:
            proposed = propose_outcome(st)
            if proposed is not None:
                write_outcome_config(args.state_dir, proposed, "pilot")
                outcome, type_source = proposed, "pilot"
            else:
                outcome = "bounded" if lo_hi else "unbounded"
                type_source = "user" if lo_hi else "default"
        r = 1.0 if outcome == "binary" else ((lo_hi[1] - lo_hi[0]) if lo_hi else math.inf)
        rt = route_fn(outcome, args.min_gain)
        pl = make_plan(rt, max_pairs=args.max_pairs, pool=args.pool, min_effect=args.min_effect, alpha=args.alpha,
                       power=args.power, min_gain=args.min_gain, d_hat=st["d_hat"] if outcome == "binary" else None,
                       sd=st["sd"], components=st["components"] if rt == "T" else None, r=r, source=source,
                       parent=args.parent)
        doc: dict[str, Any] = {"plan": pl.to_dict(), "outcome": outcome, "type_source": type_source}
        if args.predict:
            doc["predict"] = predict(pl, R=args.predict)
    except (ValueError, OSError, KeyError) as e:
        print(f"ams-gate plan: {e}", file=sys.stderr)
        return 2
    print(pl.summary(), file=sys.stderr)
    print(json.dumps(doc, sort_keys=True, allow_nan=False, default=lambda v: None))
    return 0
