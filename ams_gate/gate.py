"""The gate (DESIGN 2): re-test a child against its parent on fresh (case, seed) pairs and return a Verdict."""

from __future__ import annotations

import argparse
import collections
import itertools
import math
import re
import shlex
import subprocess
import sys
from collections.abc import Callable, Iterable, Iterator, Sequence
from typing import Any, cast

import numpy as np

from ams_gate.contracts import EvalRecord, Mode, Plan, Verdict, read_jsonl
from ams_gate.stats.bounds import BOUNDS, FIXED_HORIZON, NEEDS_BOUNDS, ONE_PAIR_PER_CASE, STATEFUL_BOUNDS
from ams_gate.stats.core import clustered_se, kelley_shrink, prior_from

__all__ = ["cli_run", "gate", "prior_from"]

Evaluate = Callable[[str, str, int], float]


def _selection_summary(selection: Sequence[EvalRecord], parent: str, child: str):
    """(case, seed) keys and seeds seen in selection (any candidate), and the mean parent-child gain on them."""
    bad = [(r.candidate, r.case, r.seed) for r in selection if not math.isfinite(r.score)]
    if bad:
        raise ValueError(f"non-finite selection score on {bad[:3]}")
    keys = {(r.case, r.seed) for r in selection}
    seeds = sorted({r.seed for r in selection})
    by_key: dict[tuple[str, int], dict[str, float]] = {}
    for r in selection:
        if r.candidate in (parent, child):
            by_key.setdefault((r.case, r.seed), {})[r.candidate] = r.score
    d = [v[child] - v[parent] for v in by_key.values() if parent in v and child in v]
    return keys, seeds, (float(np.mean(d)) if d else None)


def _offline_pairs(
    confirm: Iterable[EvalRecord],
    parent: str,
    child: str,
    score_bounds: tuple[float, float] | None = None,
) -> list[tuple[str, int, float]]:
    """Fresh pairs from split == "confirm" records in file order: (case, seed, child - parent)."""
    order: list[tuple[str, int]] = []
    cells: dict[tuple[str, int], dict[str, float]] = {}
    for r in confirm:
        if r.candidate not in (parent, child):
            continue
        key = (r.case, r.seed)
        if not math.isfinite(r.score):
            raise ValueError(f"non-finite confirm score for {r.candidate} on (case, seed) {key}")
        if score_bounds is not None and not (score_bounds[0] <= r.score <= score_bounds[1]):
            raise ValueError(f"confirm score {r.score} outside bounds {score_bounds} for {r.candidate} on {key}")
        cell = cells.get(key)
        if cell is None:
            cell = cells[key] = {}
            order.append(key)
        if r.candidate in cell:
            raise ValueError(f"duplicate confirm record for {r.candidate} on (case, seed) {key}")
        cell[r.candidate] = r.score
    missing = [k for k in order if len(cells[k]) < 2]
    if missing:
        raise ValueError(f"confirm (case, seed) without both parent and child: {missing[:3]}")
    return [(c, s, cells[(c, s)][child] - cells[(c, s)][parent]) for c, s in order]


def _schedule(cases: list[str], seeds: Iterable[int], sel_keys: set[tuple[str, int]],
              once: bool = False) -> Iterator[tuple[str, int]]:
    """Case-major: every case with the first fresh seed (cases unseen in selection first), then the next seed.
    With `once`, each case is scored at most once, with its first fresh seed."""
    seen = {c for c, _ in sel_keys}
    ordered = [c for c in cases if c not in seen] + [c for c in cases if c in seen]
    done: set[str] = set()
    for seed in seeds:
        for case in ordered:
            if (case, seed) not in sel_keys and case not in done:
                if once:
                    done.add(case)
                yield case, seed
        if once and len(done) == len(ordered):
            return


def _validate_prior(prior: Any) -> tuple[float, float]:
    try:
        mu0, tau2 = (float(x) for x in prior)
    except (TypeError, ValueError):
        raise ValueError("prior must be a (mu0, tau2) pair") from None
    if not (math.isfinite(mu0) and math.isfinite(tau2)) or tau2 < 0:
        raise ValueError("prior needs finite mu0 and finite tau2 >= 0")
    return mu0, tau2


def _validate_bounds(bounds: Any) -> tuple[float, float]:
    try:
        lo, hi = (float(x) for x in bounds)
    except (TypeError, ValueError):
        raise ValueError("bounds must be a (lo, hi) pair") from None
    if not (math.isfinite(lo) and math.isfinite(hi)) or lo >= hi:
        raise ValueError("bounds needs finite lo < hi")
    return lo, hi


def _parse_bounds(raw: str) -> tuple[float, float]:
    parts = raw.split(",")
    if len(parts) != 2:
        raise ValueError(f"--bounds must be LO,HI, got {raw!r}")
    return _validate_bounds(parts)


def gate(
    evaluate: Evaluate | None = None,
    *,
    parent: str = "parent",
    child: str = "child",
    cases: Sequence[str] | None = None,
    seeds: Sequence[int] | None = None,
    records: Sequence[EvalRecord] | None = None,
    selection: Sequence[EvalRecord] = (),
    mode: str = "auto",
    alpha: float = 0.05,
    min_gain: float = 0.0,
    max_pairs: int = 200,
    batch: int = 10,
    min_pairs: int = 20,
    prior: tuple[float, float] | None = None,
    plan: Plan | None = None,
    bounds: tuple[float, float] | None = None,
    outcome: str | None = None,
    min_effect: float | None = None,
    alpha_f: float = 0.20,
    cache: bool = False,
    prescreen: Any = None,
    prescreen_input: Any = None,
    prescreen_mode: str = "shadow",
    allow_egress: str | None = None,
    **auto_kwargs: Any,
) -> Verdict:
    """Decide for child over parent on fresh pairs. mode="auto" (default, DESIGN-V02) routes by the declared outcome
    (`outcome`, `min_effect`, `alpha_f`, `cache`, `horizon`, `budget`, `state_dir`, ...); the explicit v0.1 modes
    "sequential", "fixed" and "betting" keep their v0.1.0 behaviour (CONTRACTS S4, DESIGN 2.1 to 2.6)."""
    if mode == "auto":
        from ams_gate.auto.engine import gate_auto

        return gate_auto(evaluate, parent=parent, child=child, cases=cases, seeds=seeds, records=records,
                         selection=selection, alpha=alpha, min_gain=min_gain, max_pairs=max_pairs, prior=prior,
                         plan=plan, bounds=bounds, outcome=outcome, min_effect=min_effect, alpha_f=alpha_f,
                         cache=cache, prescreen=prescreen, prescreen_input=prescreen_input,
                         prescreen_mode=prescreen_mode, allow_egress=allow_egress, **auto_kwargs)
    ps_state_dir = ".ams-gate"
    if prescreen is not None and prescreen != "none" and "state_dir" in auto_kwargs:
        # Stage-0 lock and kill-switch state follow the caller's state_dir; with Stage 0 off v0.1 still refuses it
        ps_state_dir = str(auto_kwargs.pop("state_dir"))
    if outcome is not None or min_effect is not None or cache:
        auto_kwargs = {**auto_kwargs, "outcome": outcome, "min_effect": min_effect, "cache": cache}
    if auto_kwargs:
        raise ValueError(f"{sorted(auto_kwargs)} apply to mode='auto' only, not mode={mode!r}")
    if (evaluate is None) == (records is None):
        raise ValueError("give exactly one of evaluate (live mode) or records (offline mode)")
    if mode not in BOUNDS:
        raise ValueError(f"mode must be one of {sorted(BOUNDS)}, got {mode!r}")
    if mode in NEEDS_BOUNDS and bounds is None:
        raise ValueError(f"mode {mode!r} requires bounds=(lo, hi)")
    score_bounds = _validate_bounds(bounds) if bounds is not None else None
    if not 0.0 < alpha < 0.5:
        raise ValueError("alpha must be in (0, 0.5)")
    if not math.isfinite(min_gain):
        raise ValueError("min_gain must be finite")
    if min_pairs < 2 or batch < 1:
        raise ValueError("min_pairs must be >= 2 and batch >= 1")
    if min_pairs > max_pairs:
        raise ValueError("min_pairs must not exceed max_pairs")
    if parent == child:
        raise ValueError("parent and child must differ")
    prior_mt = _validate_prior(prior) if prior is not None else None

    sel = list(selection)
    if records is not None:
        sel += [r for r in records if r.split == "selection"]
    sel_keys, sel_seeds, selection_gain = _selection_summary(sel, parent, child)

    ps_result = None
    screen = None
    if prescreen is not None and prescreen != "none":
        from ams_gate.prescreen.plumbing import (
            input_or_default,
            resolve_screen,
            run_prescreen,
            screened_verdict,
            should_drop,
        )

        screen = resolve_screen(prescreen, mode=prescreen_mode, state_dir=ps_state_dir, allow_egress=allow_egress)
        if screen is not None:
            inp = input_or_default(prescreen_input, parent=parent, child=child, selection=sel)
            ps_result = run_prescreen(screen, inp, mode=prescreen_mode)
            if should_drop(ps_result, prescreen_mode):
                return screened_verdict(ps_result, mode=cast(Mode, mode), alpha=alpha, min_gain=min_gain,
                                        selection_seeds=sel_seeds, selection_gain=selection_gain)

    pairs: list[tuple[str, int, float]] = []
    evals = 0
    if records is not None:
        fresh = _offline_pairs((r for r in records if r.split == "confirm"), parent, child, score_bounds)
        clash = [(c, s) for c, s, _ in fresh if (c, s) in sel_keys]
        if clash:
            raise ValueError(f"(case, seed) in both selection and confirm data: {clash[:3]}")
        if mode in ONE_PAIR_PER_CASE:
            counts = collections.Counter(c for c, _, _ in fresh)
            repeated = sorted(c for c, k in counts.items() if k > 1)
            if repeated:
                raise ValueError(f"mode {mode!r} assumes i.i.d. case draws (DESIGN 2.5b), but cases repeat in the "
                                 f"confirm data: {repeated[:3]}; give one pair per case or use sequential or fixed")
        if len(fresh) < min_pairs:
            raise ValueError(f"offline mode has {len(fresh)} fresh pairs, fewer than min_pairs={min_pairs}")
        n_max = min(max_pairs, len(fresh))
        source = iter(fresh)

        def take(k: int) -> None:
            pairs.extend(itertools.islice(source, k))
    else:
        assert evaluate is not None
        if not cases:
            raise ValueError("live mode needs cases")
        case_list = [str(c) for c in cases]
        if len(set(case_list)) != len(case_list):
            raise ValueError("cases must be unique")
        once = mode in ONE_PAIR_PER_CASE
        if seeds is None:
            seed_iter: Iterable[int] = itertools.count(max(sel_seeds) + 1 if sel_seeds else 0)
            n_max = max_pairs
            if once:  # the first default seed is above every selection seed, so every case is fresh with it
                if len(case_list) < min_pairs:
                    raise ValueError(f"mode {mode!r} scores each case once: {len(case_list)} cases, fewer than "
                                     f"min_pairs={min_pairs}")
                n_max = min(max_pairs, len(case_list))
        else:
            seed_list = [int(s) for s in seeds]
            if len(set(seed_list)) != len(seed_list):
                raise ValueError("seeds must be unique")
            overlap = set(seed_list) & set(sel_seeds)
            if overlap:
                raise ValueError(f"fresh seeds overlap selection seeds: {sorted(overlap)}")
            seed_iter = seed_list
            n_avail = sum(1 for _ in _schedule(case_list, seed_list, sel_keys, once))
            if n_avail < min_pairs:
                raise ValueError(f"cases x seeds give {n_avail} fresh pairs, fewer than min_pairs={min_pairs}")
            n_max = min(max_pairs, n_avail)
        if len(case_list) < 2:
            raise ValueError("live mode needs at least 2 distinct cases: with one case the clustered SE is 0")
        schedule = _schedule(case_list, seed_iter, sel_keys, once)

        def take(k: int) -> None:
            nonlocal evals
            for case, seed in itertools.islice(schedule, k):
                p = float(evaluate(parent, case, seed))
                c = float(evaluate(child, case, seed))
                evals += 2
                if not (math.isfinite(p) and math.isfinite(c)):
                    raise ValueError(f"evaluate returned a non-finite score on ({case!r}, {seed})")
                if score_bounds is not None and not (
                    score_bounds[0] <= p <= score_bounds[1] and score_bounds[0] <= c <= score_bounds[1]
                ):
                    raise ValueError(f"score outside bounds {score_bounds} on ({case!r}, {seed}): parent={p}, child={c}")
                pairs.append((case, seed, c - p))

    case_index: dict[str, int] = {}
    bound = BOUNDS[mode]
    bound_kw: dict[str, Any] = {"alpha": alpha, "t_star": max_pairs}
    if mode in NEEDS_BOUNDS:
        bound_kw["bounds"] = score_bounds
    state_factory = STATEFUL_BOUNDS.get(mode)
    if state_factory is not None:
        bound_kw["state"] = state_factory(alpha=alpha)
    looks = [n_max] if mode in FIXED_HORIZON else [*range(min_pairs, n_max, batch), n_max]
    verdict, stop = "NOISE", "budget_exhausted"
    mean = se = lo = hi = 0.0
    for t in looks:
        take(t - len(pairs))
        if t == looks[0] and len({c for c, _, _ in pairs}) < 2:
            raise ValueError("the first look covers fewer than 2 distinct cases, so its clustered SE is 0; "
                             "give at least 2 cases (offline: interleave cases in file order)")
        d = np.fromiter((x for _, _, x in pairs), dtype=float, count=len(pairs))
        idx = np.fromiter((case_index.setdefault(c, len(case_index)) for c, _, _ in pairs), dtype=np.int64)
        mean, se = float(d.mean()), clustered_se(d, idx)
        lo, hi = bound(d, idx, **bound_kw)
        if lo > min_gain:
            verdict, stop = "ACCEPT", "lcb_above_min_gain"
            break
        if hi < min_gain:
            verdict, stop = "REJECT", "ucb_below_min_gain"
            break

    if prior_mt is not None:
        (mu0, tau2), source_name = prior_mt, "prior"
    elif plan is not None:
        mu0, tau2, source_name = 0.0, 2.0 * plan.components.p, "plan"
    else:
        mu0, tau2, source_name = 0.0, max(0.0, mean * mean - se * se), "self"
    rel, shrunk = kelley_shrink(mean, se, mu0, tau2)

    v = Verdict(
        verdict=verdict,  # type: ignore[arg-type]
        n=len(pairs),
        paired_gain=mean,
        se=se,
        ci_low=lo,
        ci_high=hi,
        reliability=rel,
        reliability_source=source_name,  # type: ignore[arg-type]
        shrunk_gain=shrunk,
        stop_reason=stop,  # type: ignore[arg-type]
        mode=cast(Mode, mode),
        alpha=float(alpha),
        min_gain=float(min_gain),
        evals=evals,
        fresh_seeds=sorted({s for _, s, _ in pairs}),
        selection_seeds=sel_seeds,
        selection_gain=selection_gain,
    )
    if ps_result is not None:
        from ams_gate.prescreen.plumbing import fold_audited, switch_dir, with_prescreen

        # v0.1 modes keep no parent stream, so each gate is its own epoch and the outcome folds at once (I14)
        fold_audited(ps_result, v.verdict, switch_dir(screen, ps_state_dir))
        return with_prescreen(v, ps_result)
    return v


EVAL_TIMEOUT_S = 600.0  # seconds one eval call may run before it counts as a failed call
_PLACEHOLDER = re.compile(r"\{(candidate|case|seed)\}")


def validate_timeout(timeout: float) -> float:
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(float(timeout)) or float(timeout) <= 0.0:
        raise ValueError(f"--timeout must be a finite positive number of seconds, got {timeout!r}")
    return float(timeout)


def fill(tokens: Sequence[str], candidate: str, case: str, seed: int) -> list[str]:
    """Substitute {candidate}, {case} and {seed} in one pass, so a placeholder inside a value is never expanded."""
    values = {"candidate": candidate, "case": case, "seed": str(seed)}
    return [_PLACEHOLDER.sub(lambda m: values[m.group(1)], tok) for tok in tokens]


def parse_float_output(stdout: str) -> float:
    """v0.1 `--eval-cmd` output: the score is the last non-empty stdout line, as a float."""
    lines = [ln for ln in stdout.splitlines() if ln.strip()]
    if not lines:
        raise ValueError("printed no score")
    try:
        return float(lines[-1].strip())
    except ValueError:
        raise ValueError(f"last line is not a number: {lines[-1]!r}") from None


def _eval_cmd(template: str, timeout: float = EVAL_TIMEOUT_S) -> Evaluate:
    """`CMD {candidate} {case} {seed}`: split like a shell, substitute per token, run without a shell (at most
    `timeout` seconds), read the score from the last non-empty stdout line."""
    limit = validate_timeout(timeout)
    tokens = shlex.split(template)
    if not tokens:
        raise ValueError("--eval-cmd is empty")

    def evaluate(candidate: str, case: str, seed: int) -> float:
        try:
            proc = subprocess.run(fill(tokens, candidate, case, seed), capture_output=True, text=True, check=False,
                                  timeout=limit)
        except subprocess.TimeoutExpired:
            raise ValueError(f"eval command timed out after {limit:g}s on ({candidate}, {case}, {seed})") from None
        if proc.returncode != 0:
            raise ValueError(
                f"eval command exited {proc.returncode} on ({candidate}, {case}, {seed}): {proc.stderr.strip()[-500:]}"
            )
        try:
            return parse_float_output(proc.stdout)
        except ValueError as e:
            raise ValueError(f"eval command on ({candidate}, {case}, {seed}): {e}") from None

    return evaluate


def summary_line(v: Verdict) -> str:
    """One human line for stderr; the JSON on stdout stays the machine output."""
    return v.summary()


def _cli_selection_records(args: argparse.Namespace) -> tuple[EvalRecord, ...]:
    sel = list(read_jsonl(args.selection)) if args.selection else []
    if args.records:
        sel.extend(r for r in read_jsonl(args.records) if r.split == "selection")
    return tuple(sel)


def _cli_build_prescreen(args: argparse.Namespace) -> dict[str, Any]:
    from ams_gate.prescreen import make_screen
    from ams_gate.prescreen.types import PreScreenInput

    def read_text(path: str | None) -> str | None:
        return None if path is None else open(path, encoding="utf-8").read()

    targets = None
    if args.case_targets:
        targets = tuple(x for x in (read_text(args.case_targets) or "").splitlines() if x)
    inp = PreScreenInput(
        candidate_text=read_text(args.candidate_text) or "",
        parent_text=read_text(args.parent_text) or "",
        diff=read_text(args.diff),
        task_brief=read_text(args.task_brief),
        kind=args.kind,
        case_targets=targets,
        selection=_cli_selection_records(args),
    )
    screen = make_screen(
        args.prescreen, mode=args.prescreen_mode, state_dir=args.state_dir,
        allow_egress=args.allow_egress, no_traces=args.no_traces,
    )
    return {"prescreen": screen, "prescreen_input": inp, "prescreen_mode": args.prescreen_mode}


def cli_run(argv: list[str]) -> int:
    from ams_gate.cli import RUN_EXIT

    ap = argparse.ArgumentParser(prog="ams-gate run", description="Gate a child against its parent on fresh pairs.")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--records", help="EvalRecord .jsonl (offline mode)")
    src.add_argument("--eval-cmd", help="'CMD {candidate} {case} {seed}', score on the last stdout line (live mode)")
    src.add_argument("--eval", dest="eval_json", help="auto: 'CMD {candidate} {case} {seed}' printing one JSON value")
    ap.add_argument("--cases", help="file with one case per line (live mode)")
    ap.add_argument("--parent", default="parent")
    ap.add_argument("--child", default="child")
    ap.add_argument("--selection", help="EvalRecord .jsonl of the runs that picked the child")
    ap.add_argument("--mode", choices=("auto", *BOUNDS), default="auto")
    ap.add_argument("--alpha", type=float, default=0.05)
    ap.add_argument("--outcome", choices=("binary", "bounded", "unbounded"), help="auto: declared outcome type")
    ap.add_argument("--min-effect", type=float, help="auto: futility target (default: the plan's MDE)")
    ap.add_argument("--alpha-f", type=float, default=0.20)
    ap.add_argument("--budget", type=int, help="auto: eval calls the host will pay; a cut before the horizon is NOISE")
    ap.add_argument("--horizon", type=int, help="auto: fixed horizon in rows (default: plan, else cold)")
    ap.add_argument("--state-dir", default=".ams-gate")
    ap.add_argument("--timeout", type=float, default=EVAL_TIMEOUT_S, help="seconds per eval call (live mode)")
    ap.add_argument("--json", action="store_true", help="auto: JSON only, no human line")
    ap.add_argument("--flip", help="auto: counterfactual spec JSON probed after an ACCEPT")
    ap.add_argument("--min-gain", type=float, default=0.0)
    ap.add_argument("--max-pairs", type=int, default=200)
    ap.add_argument("--batch", type=int, default=10)
    ap.add_argument("--min-pairs", type=int, default=20)
    ap.add_argument("--bounds", help="LO,HI score bounds (required for --mode betting)")
    ap.add_argument("--prescreen", default="none", choices=("none", "lint", "jev"), help="Stage-0 screen")
    ap.add_argument("--prescreen-mode", default="shadow", choices=("shadow", "enforce"), help="screen enforcement")
    ap.add_argument("--allow-egress", choices=("typesafe",), help="per-invocation Stage-0b egress acknowledgement")
    ap.add_argument("--no-traces", action="store_true", help="omit selection traces from a Stage-0b request")
    ap.add_argument("--candidate-text", help="file with the child candidate text")
    ap.add_argument("--parent-text", help="file with the parent candidate text")
    ap.add_argument("--diff", help="file with the child-parent diff")
    ap.add_argument("--task-brief", help="file with the host task brief")
    ap.add_argument("--case-targets", help="file with expected answers, one per line")
    ap.add_argument("--kind", choices=("prompt", "code", "spec"), help="candidate artifact kind")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 2
    try:
        args.timeout = validate_timeout(args.timeout)
    except ValueError as e:
        print(f"ams-gate run: {e}", file=sys.stderr)
        return 2
    ps_kw: dict[str, Any] = {}
    if args.prescreen != "none":
        if not args.candidate_text or not args.parent_text:
            print("error: --prescreen lint or jev requires --candidate-text and --parent-text", file=sys.stderr)
            return 2
        try:
            ps_kw = _cli_build_prescreen(args)
        except (OSError, ValueError) as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
    args.prescreen_kwargs = ps_kw
    if args.mode == "auto":
        from ams_gate.auto.output import cli_run_auto

        return cli_run_auto(args)
    if args.eval_json:
        print("ams-gate run: --eval is the auto-mode eval; v0.1 modes take --eval-cmd", file=sys.stderr)
        return 2
    try:
        kw: dict[str, Any] = {
            "parent": args.parent,
            "child": args.child,
            "mode": args.mode,
            "alpha": args.alpha,
            "min_gain": args.min_gain,
            "max_pairs": args.max_pairs,
            "batch": args.batch,
            "min_pairs": args.min_pairs,
            "bounds": _parse_bounds(args.bounds) if args.bounds is not None else None,
            "selection": read_jsonl(args.selection) if args.selection else (),
            **ps_kw,
        }
        if args.records:
            if args.cases:
                raise ValueError("--cases goes with --eval-cmd, not --records")
            v = gate(records=read_jsonl(args.records), **kw)
        else:
            if not args.cases:
                raise ValueError("--eval-cmd needs --cases")
            with open(args.cases, encoding="utf-8") as f:
                cases = [ln.strip() for ln in f if ln.strip()]
            v = gate(_eval_cmd(args.eval_cmd, args.timeout), cases=cases, **kw)
    except (ValueError, OSError, KeyError) as e:
        print(f"ams-gate run: {e}", file=sys.stderr)
        return 2
    print(v.to_json())
    print(summary_line(v), file=sys.stderr)
    return RUN_EXIT[v.verdict]

