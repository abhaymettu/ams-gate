"""Many candidates and the loop ledger (DESIGN-V02 9): `gate_many`, `.ams-gate/log/verdicts.jsonl`, `ams-gate report`."""

from __future__ import annotations

import argparse
import json
import statistics
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from ams_gate.contracts import EvalRecord, Verdict
from ams_gate.stats.gtheory import FLAG_WINDOW, heldout_flag

LEDGER = "log/verdicts.jsonl"


def append_ledger(state_dir: str, v: Verdict, *, parent: str, child: str, cache: bool, in_contract: bool,
                  stats: dict[str, Any] | None = None, extra: dict[str, Any] | None = None) -> None:
    """One line per verdict. `in_contract`: run without the cache, or with it inside section 6 (hooked, bit-only
    feedback, rotation on ACCEPT)."""
    path = Path(state_dir) / LEDGER
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = {"ts": round(time.time(), 3), "parent": parent, "child": child, "cache": bool(cache),
           "in_contract": bool(in_contract or not cache), "stats": stats, "verdict": v.to_dict(), **(extra or {})}
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(doc, sort_keys=True, allow_nan=False, default=str) + "\n")


def read_ledger(state_dir: str) -> list[dict[str, Any]]:
    try:
        lines = (Path(state_dir) / LEDGER).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for ln in lines:
        try:
            out.append(json.loads(ln))
        except ValueError:
            continue
    return out


def _heldout(ratios: list[float]) -> tuple[float | None, bool]:
    """Median realized/planned SE over the last 10 gates and the held-out flag (DESIGN-V02 10.5)."""
    window = ratios[-FLAG_WINDOW:]
    if not window:
        return None, False
    return statistics.median(window), bool(heldout_flag(window))


def report(state_dir: str) -> dict[str, Any]:
    """The loop ledger summary (9): gates, mean selection_shrinkage, realized vs planned SE, false-keep bound."""
    entries = read_ledger(state_dir)
    vs = [e.get("verdict", {}) for e in entries]
    shr = [v["selection_shrinkage"] for v in vs if isinstance(v.get("selection_shrinkage"), (int, float))]
    ratios = [v["realized_over_planned_se"] for v in vs if isinstance(v.get("realized_over_planned_se"), (int, float))]
    med, flag = _heldout(ratios)
    active = [e for e in entries if (e.get("verdict") or {}).get("verdict") != "SCREENED"]
    # the union bound sums each gate's own level (gate_many children run at alpha / K); a gate outside the section 6
    # contract counts every proposal it stands for: `proposals` in its line (log_extra), else 1
    outside = [e for e in active if not e.get("in_contract", True)]
    lvl = [float((e.get("verdict") or {}).get("alpha", 0.05)) for e in active]
    if outside:
        bound = sum(a * int(e.get("proposals", 1)) for a, e in zip(lvl, active))
        basis = (f"alpha * proposals scheduled, summed per gate: {len(outside)} cached gate(s) ran outside the "
                 "section 6 contract (feedback beyond one bit, or no rotation)")
    else:
        bound = sum(lvl)
        basis = "alpha * gates, summed per gate: every gate ran without the cache or inside the section 6 contract"
    counts: dict[str, int] = {}
    for v in vs:
        counts[str(v.get("verdict"))] = counts.get(str(v.get("verdict")), 0) + 1
    out = {"gates": len(active), "verdicts": counts,
           "mean_selection_shrinkage": statistics.mean(shr) if shr else None,
           "realized_over_planned_se_median_last10": med, "plan_flagged": flag, "false_keep_bound": bound,
           "false_keep_basis": basis}
    n_screened = len(entries) - len(active)
    if n_screened:
        accepts = sum((e.get("verdict") or {}).get("verdict") == "ACCEPT" for e in active)
        passed = [e for e in active if ((e.get("verdict") or {}).get("prescreen") or {}).get("action") == "PASS"]
        pass_accepts = sum((e.get("verdict") or {}).get("verdict") == "ACCEPT" for e in passed)
        out["screened"] = n_screened
        # DESIGN-V03 8: the pre-screen rate (ACCEPTs over every proposed edit) beside the passes' rate, because the
        # screen enriches what reaches the gate
        out["pre_screen_accept_rate"] = accepts / len(entries)
        out["accept_rate"] = accepts / len(active) if active else None
        out["prescreen_pass_accept_rate"] = pass_accepts / len(passed) if passed else None
    return out


def cli_report(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="ams-gate report", description="Summarize the loop ledger.")
    ap.add_argument("--state-dir", default=".ams-gate")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 2
    doc = report(args.state_dir)
    shr = doc["mean_selection_shrinkage"]
    med = doc["realized_over_planned_se_median_last10"]
    print(f"gates {doc['gates']}  mean selection_shrinkage {'n/a' if shr is None else f'{shr:.3f}'}  "
          f"realized/planned SE {'n/a' if med is None else f'{med:.2f}'}{'  PLAN FLAGGED' if doc['plan_flagged'] else ''}"
          f"  false-keep bound {doc['false_keep_bound']:.3g} ({doc['false_keep_basis']})")
    print(json.dumps(doc, sort_keys=True, allow_nan=False))
    return 0


def _many_eval_id(evaluate: Callable[[str, str, int], Any]) -> str | None:
    """The caller's eval names the cache; an opaque closure gets none, so no cache (I7 c)."""
    from ams_gate.auto.cache import callable_id

    cid = callable_id(evaluate)
    return f"gate_many:{cid}" if cid else None


def _any_cache_used(gates: dict[str, Any]) -> bool:
    return any(g.cache_used for g in gates.values())


def gate_many(evaluate: Callable[[str, str, int], Any], *, parent: str, children: Sequence[str],
              cases: Sequence[str], selection: Sequence[EvalRecord] = (), alpha: float = 0.05,
              state_dir: str | None = ".ams-gate", cache: bool = True, prescreen: Any = None,
              prescreen_inputs: dict[str, Any] | None = None, prescreen_mode: str = "shadow",
              allow_egress: str | None = None, **gate_kwargs: Any) -> tuple[str | None, dict[str, Verdict]]:
    """Gate K children against one parent on the parent's shared stream (one parent call per row). Each ACCEPT test
    runs at alpha / K (Bonferroni); futility stays at alpha_f per child. Returns the accepted child with the largest
    stored_gain (or None) and every verdict. P(any false ACCEPT) <= alpha by the union bound, whatever the children's
    dependence, because no child's gate conditions on another's verdict."""
    from ams_gate.auto.engine import gate_auto

    kids = list(children)
    if not kids or len(set(kids)) != len(kids) or parent in kids:
        raise ValueError("children must be distinct, non-empty, and differ from the parent")
    k = len(kids)
    screen_results: dict[str, Any] = {}
    switch_state = state_dir or ".ams-gate"
    if prescreen is not None and prescreen != "none":
        from ams_gate.prescreen.plumbing import input_or_default, resolve_screen, run_prescreen, switch_dir

        screen = resolve_screen(prescreen, mode=prescreen_mode, state_dir=state_dir or ".ams-gate",
                                allow_egress=allow_egress)
        switch_state = switch_dir(screen, state_dir)
        if screen is not None:
            for child in kids:
                supplied = prescreen_inputs.get(child) if prescreen_inputs else None
                inp = input_or_default(supplied, parent=parent, child=child, selection=selection)
                screen_results[child] = run_prescreen(screen, inp, mode=prescreen_mode)
    memo: dict[tuple[str, int], Any] = {}

    def shared(candidate: str, case: str, seed: int) -> Any:
        if candidate == parent:
            key = (case, seed)
            if key not in memo:
                memo[key] = evaluate(parent, case, seed)
            return memo[key]
        return evaluate(candidate, case, seed)

    kw = dict(gate_kwargs)
    kw.setdefault("eval_id", _many_eval_id(evaluate))
    seed_base = kw.pop("stream_seed", 0)
    hooked = bool(kw.pop("hooked", True))
    out: dict[str, Verdict] = {}
    gates: dict[str, Any] = {}
    for child in kids:
        # every child runs on the same rows (shared_rows: the permutation is keyed by the parent alone), so the
        # parent memo scores each row once on every route; state_dir gives config.json and the frozen history plan
        # (4.1, 7.4); this function owns the ledger so each child's line carries its row statistics
        res = screen_results.get(child)
        if res is not None:
            from ams_gate.prescreen.plumbing import screened_verdict, should_drop

            if should_drop(res, prescreen_mode):
                out[child] = screened_verdict(res, mode="auto", alpha=alpha / k,
                                              min_gain=float(kw.get("min_gain", 0.0)))
                continue
        st, g = gate_auto(shared, parent=parent, child=child, cases=cases, selection=selection, alpha=alpha / k,
                          state_dir=state_dir, cache_root=state_dir, cache=cache, stream_seed=seed_base, rotate=False,
                          shared_rows=True, hooked=hooked, ledger=False, return_state=True,
                          _prescreen_result=res, _prescreen_state_dir=switch_state, **kw)
        out[child], gates[child] = st.verdict, g
    accepted = [c for c in kids if out[c].verdict == "ACCEPT"]
    winner = max(accepted, key=lambda c: out[c].stored_gain or 0.0) if accepted else None
    if winner is not None and _any_cache_used(gates):
        from ams_gate.auto.engine import rotate_parent_stream

        try:
            from ams_gate.prescreen.killswitch import on_rotation

            on_rotation(switch_state)
        except OSError:
            pass
        rotate_parent_stream(
            evaluate, parent=kw.get("parent_id", parent), cases=cases, root=state_dir or ".ams-gate",
            eval_id=kw["eval_id"], scorer_version=kw.get("scorer_version", ""),
            executor_flags=kw.get("executor_flags"),
        )
    if state_dir:
        from ams_gate.auto.engine import gate_stats

        for c in kids:
            g = gates.get(c)
            in_contract = (not g.cache_used) or hooked if g is not None else True
            append_ledger(state_dir, out[c], parent=kw.get("parent_id", parent), child=c,
                          cache=g.cache_used if g is not None else False, in_contract=in_contract,
                          stats=gate_stats(g) if g is not None else None, extra={"gate_many": k})
    return winner, out
