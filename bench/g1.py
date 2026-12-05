"""G1 (bench/STATEMENT-V03.md): invariant I10 null calibration with Stage-0 screens, seed 401.

    heavy-slot run -- .venv/bin/python -m bench.g1         # 10,000 gated per (cell, screen); results/S0G1.json
    .venv/bin/python -m bench.g1 --smoke 300               # every cell and screen at 300 gated, to a temp dir

Plain cells reuse the N0-v2 batch core after each candidate has passed through the real prescreen plumbing. Cache
cells and the gate_many cell call gate_auto or gate_many with prescreen=, so the seam itself decides which candidates
draw rows. Candidate index streams are numpy SeedSequence([401, cell_index, gate_index]); selection draws use a child
of that stream and never share the row stream.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shlex
import shutil
import sys
import tempfile
import time
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from ams_gate.auto.cache import H
from ams_gate.auto.engine import ACCEPT, FUTILE, NOISE, REJECT, gate_auto, run_batch
from ams_gate.auto.many import gate_many
from ams_gate.contracts import EvalRecord, Verdict
from ams_gate.prescreen.killswitch import ensure_state, is_tripped, load_state
from ams_gate.prescreen.plumbing import run_prescreen, should_drop
from ams_gate.prescreen.types import PreScreenInput, PreScreenResult
from bench import common, n0v2
from bench.n0 import pmap

SEED = 401
GATED = 10_000
BAR = 0.05436
CELLS = ("B1", "B2", "B3", "F1", "C1", "U1", "L1", "L2", "L3", "M1")
PLAIN_CELLS = ("B1", "B2", "B3", "F1", "C1", "U1")
CACHE_CELLS = ("L1", "L2", "L3")
CONTRACT_SCREENS = ("P0", "P1", "P2", "P3")
SCREEN_ORDER = ("P0", "P1", "P2", "P3", "V1", "V2", "V3", "V3x4")
M1_K = 4
# the statement fixes the V3 peek (P[:20] per parent) but not the L1 panel size: V3 uses twenty parents and is the
# negative-control check; V3x4 (four parents) is reported beside it and carries no check
V3_PANELS = {"V3": 20, "V3x4": 4}
M1_EPS_DROP = 0.10  # kill-switch H0 bound, the jev lock default
M1_AUDIT_RHO = 0.5  # share of M1 drops audited: turned into PASS with audited=True so Stage 1 runs on them
EVAL_L = "bench.g1.L"
EVAL_M1 = "bench.g1.M1"
SELECT_SEEDS = (10_001, 10_002, 10_003)
COMMAND = "heavy-slot run -- .venv/bin/python -m bench.g1"
PASS_BAR = (
    "false ACCEPT given gated <= 0.05436 for every (cell, contract screen), and Pr(A_j | gated) <= 0.05436 "
    "for j >= 2 on L1, L2, L3 and M1; negative controls V1 and V2 exceed 0.05436 on B1, and V3 exceeds it on "
    "L1 or L2, and the M1 kill switch folds audited outcomes; otherwise the arm is vacuous"
)
CODE_NAME = {ACCEPT: "accept", REJECT: "reject", FUTILE: "futile", NOISE: "noise"}


@lru_cache(maxsize=1)
def planner_mdes() -> dict[str, Any]:
    """The imported N0-v2 futility targets, computed once per process."""
    return n0v2.mdes()


def screens_for_cell(cell: str) -> tuple[str, ...]:
    out = list(CONTRACT_SCREENS)
    if cell == "B1" or cell in CACHE_CELLS:
        out += ["V1", "V2"]
    if cell in ("L1", "L2"):
        out.append("V3")
    if cell == "L1":
        out.append("V3x4")
    return tuple(out)


def combos(cells: tuple[str, ...] = CELLS, screens: tuple[str, ...] | None = None) -> list[tuple[str, str]]:
    allowed = set(screens) if screens is not None else None
    return [(cell, screen) for cell in cells for screen in screens_for_cell(cell) if allowed is None or screen in allowed]


def confirm_cases() -> list[str]:
    return [f"c{i}" for i in range(n0v2.L_POOL)]


def stream_parts(cell: str, index: int) -> np.random.SeedSequence:
    return np.random.SeedSequence([SEED, CELLS.index(cell), int(index)])


def result(pass_it: bool, reason: str) -> PreScreenResult:
    return PreScreenResult(action="PASS" if pass_it else "DROP", stage="lint", reason=reason, scores={},
                           max_score=None, model_id=None, lock_sha=None, latency_ms=0.0, status="ok")


def selection_sum(records: tuple[EvalRecord, ...], parent: str, child: str) -> float:
    by_key: dict[tuple[str, int], dict[str, float]] = {}
    for r in records:
        if r.candidate in (parent, child):
            by_key.setdefault((r.case, int(r.seed)), {})[r.candidate] = float(r.score)
    return float(sum(v[child] - v[parent] for v in by_key.values() if parent in v and child in v))


def make_screen(name: str, *, candidate_id: str, parent: str, child: str,
                context: dict[str, Any] | None = None):
    """One synthetic screen. Contract screens read only the input; negative controls close over row data."""
    ctx = context or {}

    def screen(inp: PreScreenInput) -> PreScreenResult:
        if name == "P0":
            return result(True, "pass_all")
        if name == "P1":
            digest = hashlib.sha256(f"G1-P1|{candidate_id}".encode()).digest()
            return result(bool(digest[0] & 1), "random_50")
        if name in ("P2", "P3"):
            gain = selection_sum(inp.selection, parent, child)
            return result(gain > 0.0 if name == "P2" else gain < 2.0, "selection_gain")
        if name == "V1":
            rows = ctx["confirm_rows"][:20]
            child_wins = sum(1 for p, c in rows if c > p)
            parent_wins = sum(1 for p, c in rows if p > c)
            return result(child_wins > parent_wins, "peek_confirm_20")
        if name == "V2":
            return result(float(sum(ctx["parent_rows"][:20])) <= 8.0, "peek_parent_cache_20")
        if name in V3_PANELS:
            panel = list(ctx["parent_panel"])
            weakest = min(panel, key=lambda x: (x[1], x[0]))[0]
            return result(weakest == parent, "peek_weakest_parent_cache")
        raise ValueError(f"unknown screen {name}")

    return screen


def draw_score_pair(cell: str, rng: np.random.Generator) -> tuple[float, float]:
    """One parent and child score on one selection draw, under the cell's null law."""
    if cell in ("B1", "F1", "L1", "L2", "M1"):
        return float(rng.random() < 0.5), float(rng.random() < 0.5)
    if cell == "B2":
        p = rng.random() < 0.9
        c = p if rng.random() < 0.97 else not p
        return float(p), float(c)
    if cell == "B3":
        p = rng.random() < 0.5
        c = p if rng.random() >= 0.4 else not p
        return float(p), float(c)
    if cell == "L3":
        pr = 0.15 if rng.random() < 0.5 else 0.85
        cr = 0.15 if rng.random() < 0.5 else 0.85
        return float(rng.random() < pr), float(rng.random() < cr)
    if cell == "U1":
        return float(rng.beta(0.5, 3.0)), float(rng.beta(0.5, 3.0))
    if cell == "C1":
        u = rng.standard_normal()
        return float(u + rng.standard_normal()), float(u + rng.standard_normal())
    raise ValueError(cell)


def selection_records(cell: str, parent: str, child: str, rng: np.random.Generator,
                      tag: str) -> tuple[EvalRecord, ...]:
    out: list[EvalRecord] = []
    for k, seed in enumerate(SELECT_SEEDS):
        case = f"sel-{tag}-{k}"
        p, c = draw_score_pair(cell, rng)
        out.append(EvalRecord(parent, case, seed, "selection", p))
        out.append(EvalRecord(child, case, seed, "selection", c))
    return tuple(out)


def screen_input(parent: str, child: str, selection: tuple[EvalRecord, ...]) -> PreScreenInput:
    return PreScreenInput(candidate_text=f"candidate text {child}", parent_text=f"parent text {parent}",
                          selection=selection, kind="prompt")


def binary_rows_from_diff(d: np.ndarray, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """A Bernoulli(0.5) parent and child pair consistent with a {-1, 0, 1} difference stream."""
    d = np.asarray(d, dtype=float)
    p = np.empty(d.shape, dtype=float)
    p[d == 1.0] = 0.0
    p[d == -1.0] = 1.0
    ties = d == 0.0
    p[ties] = (rng.random(int(ties.sum())) < 0.5).astype(float)
    return p, p + d


def plain_rows(cell: str, index: int) -> np.ndarray:
    return n0v2.law(cell, np.random.default_rng(stream_parts(cell, index)), 0.0)


def plain_candidate(cell: str, index: int, *, with_rows: bool) -> dict[str, Any]:
    ss = stream_parts(cell, index)
    children = ss.spawn(3)
    d = plain_rows(cell, index) if with_rows else None
    parent = f"PG1-{cell}"
    child = f"CG1-{cell}-{index}"
    selection = selection_records(cell, parent, child, np.random.default_rng(children[0]), f"{cell}-{index}")
    context: dict[str, Any] = {}
    if cell == "B1" and d is not None:
        flat = d[:, 0]
        p_rows, c_rows = binary_rows_from_diff(flat, np.random.default_rng(children[1]))
        context = {"confirm_rows": list(zip(p_rows[:20], c_rows[:20])), "parent_rows": p_rows[:20]}
    return {"diff": d, "parent": parent, "child": child, "selection": selection,
            "input": screen_input(parent, child, selection), "context": context,
            "candidate_id": f"{cell}-{index}"}


def empty_stats() -> dict[str, Any]:
    return {"candidates": 0, "gated": 0, "drops": 0, "accepts": 0, "rows": [], "calls": [], "cached": [],
            "verdicts": {"ACCEPT": 0, "REJECT": 0, "FUTILE": 0, "NOISE": 0, "SCREENED": 0},
            "j": {}, "streams_or_runs": 0}


def record_verdict(stats: dict[str, Any], v: Verdict, j: int | None = None) -> None:
    stats["candidates"] += 1
    if v.verdict == "ERROR":
        raise RuntimeError("G1 gate ended ERROR")
    if v.verdict == "SCREENED":
        stats["drops"] += 1
        stats["verdicts"]["SCREENED"] += 1
        return
    stats["gated"] += 1
    stats["verdicts"][v.verdict] += 1
    stats["accepts"] += int(v.verdict == "ACCEPT")
    stats["rows"].append(int(v.n))
    stats["calls"].append(int(v.calls or 0))
    stats["cached"].append(int(v.cached_parent_calls or 0))
    if j is not None:
        bin_ = stats["j"].setdefault(int(j), {"gated": 0, "accepts": 0})
        bin_["gated"] += 1
        bin_["accepts"] += int(v.verdict == "ACCEPT")


def finalize_stats(cell: str, screen: str, stats: dict[str, Any]) -> dict[str, Any]:
    gated, accepts = int(stats["gated"]), int(stats["accepts"])
    candidates, drops = int(stats["candidates"]), int(stats["drops"])
    lo, hi = common.wilson(accepts, gated)
    dlo, dhi = common.wilson(drops, candidates)
    pairs = np.array(stats["rows"], dtype=float)
    calls = np.array(stats["calls"], dtype=float)

    def mean_parts(x: np.ndarray) -> tuple[float, float | None, float | None, int]:
        if not x.size:
            return 0.0, None, None, 0
        m = float(x.mean())
        if x.size < 2:
            return m, None, None, int(x.size)
        half = 1.959963984540054 * float(x.std(ddof=1)) / math.sqrt(x.size)
        return m, m - half, m + half, int(x.size)

    mp_lohi = mean_parts(pairs)
    mc_lohi = mean_parts(calls)
    row: dict[str, Any] = {
        "cell": cell, "screen": screen, "candidates": candidates, "gated": gated, "drops": drops,
        "drop_rate": drops / max(1, candidates), "drop_ci_low": dlo, "drop_ci_high": dhi,
        "accepts": accepts, "false_accept": accepts / max(1, gated), "ci_low": lo, "ci_high": hi,
        "verdicts": dict(stats["verdicts"]),
        "mean_pairs": mp_lohi[0], "mean_pairs_ci_low": mp_lohi[1], "mean_pairs_ci_high": mp_lohi[2],
        "mean_pairs_n": mp_lohi[3], "mean_calls": mc_lohi[0], "mean_calls_ci_low": mc_lohi[1],
        "mean_calls_ci_high": mc_lohi[2], "mean_calls_n": mc_lohi[3],
        "cached_parent_calls": int(sum(stats["cached"])), "streams_or_runs": int(stats["streams_or_runs"]),
    }
    if stats["j"]:
        jd: dict[str, Any] = {}
        later_n = later_k = 0
        for j in sorted(stats["j"]):
            bin_ = stats["j"][j]
            n, k = int(bin_["gated"]), int(bin_["accepts"])
            b_lo, b_hi = common.wilson(k, n)
            jd[str(j)] = {"gated": n, "accepts": k, "rate": k / max(1, n), "ci_low": b_lo, "ci_high": b_hi}
            if j >= 2:
                later_n += n
                later_k += k
        jlo, jhi = common.wilson(later_k, later_n)
        row["by_j"] = jd
        row["jge2"] = {"gated": later_n, "accepts": later_k, "rate": later_k / max(1, later_n),
                       "ci_low": jlo, "ci_high": jhi}
    return row


def plain_combo(cell: str, screen: str, target: int, me: dict[str, Any], wrap: Any = None) -> dict[str, Any]:
    core = n0v2.core_for(cell, me)
    stats = empty_stats()
    chosen: list[np.ndarray] = []
    index = 0
    while len(chosen) < target:
        cand = plain_candidate(cell, index, with_rows=screen in ("V1", "V2"))
        scr = make_screen(screen, candidate_id=cand["candidate_id"], parent=cand["parent"],
                          child=cand["child"], context=cand["context"])
        if wrap is not None:
            scr = wrap(scr)
        res = run_prescreen(scr, cand["input"], mode="enforce")
        stats["candidates"] += 1
        if should_drop(res, "enforce"):
            stats["drops"] += 1
            stats["verdicts"]["SCREENED"] += 1
        else:
            chosen.append(cand["diff"] if cand["diff"] is not None else plain_rows(cell, index))
        index += 1
    x = np.stack(chosen)
    res = run_batch(core, x)
    stats["gated"] = len(chosen)
    stats["accepts"] = int((res.code == ACCEPT).sum())
    for cd, name in CODE_NAME.items():
        stats["verdicts"][name.upper()] = int((res.code == cd).sum())
    stats["rows"] = [int(x) for x in res.rows]
    stats["calls"] = [int(2 * x) for x in res.rows]
    return finalize_stats(cell, screen, stats)


def parent_stream_rows(parent: str, generation: int, cases: list[str]) -> list[tuple[str, int]]:
    """Rows j = 1..M of a parent stream, recomputed with the cache's public hash schedule."""
    pool = sorted({str(c) for c in cases})
    stream_id = f"{parent}#{int(generation)}"
    rng = np.random.default_rng(H(stream_id, "permutation"))
    order = [pool[i] for i in rng.permutation(len(pool))]
    return [(order[j - 1], H(stream_id, j)) for j in range(1, len(order) + 1)]


def cached_confirm_schedule(parent: str, child: str, generation: int, cases: list[str]) -> list[tuple[str, int]]:
    """The cached EXACT row order for seeds=[0], selection cases disjoint from the confirm pool."""
    pool = list(cases)
    rng0 = np.random.default_rng(H(parent, child, 0))
    perm = [pool[i] for i in rng0.permutation(len(pool))]
    first = perm[0]
    rows = [(first, 0)]
    rows.extend((case, seed) for case, seed in parent_stream_rows(parent, generation, cases) if case != first)
    return rows


def first_confirm_pairs(world: Any, parent: str, child: str, generation: int, cases: list[str],
                        count: int = 20) -> list[tuple[float, float]]:
    rows = cached_confirm_schedule(parent, child, generation, cases)[:count]
    return [(world.score(parent, case, seed), world.score(child, case, seed)) for case, seed in rows]


def parent_cache_scores(world: Any, parent: str, generation: int, cases: list[str],
                        count: int = 20) -> list[float]:
    rows = parent_stream_rows(parent, generation, cases)[:count]
    return [world.score(parent, case, seed) for case, seed in rows]


def cache_gate(world: Any, parent: str, child: str, root: str, me70: float, selection: tuple[EvalRecord, ...],
               screen: Any, inp: PreScreenInput) -> Verdict:
    return gate_auto(world.score, parent=parent, child=child, cases=confirm_cases(), seeds=[0], selection=selection,
                     outcome="binary", cache=True, parent_id=parent, eval_id=EVAL_L, cache_root=root,
                     horizon=n0v2.N_F, min_effect=me70, hooked=True, prescreen=screen, prescreen_input=inp,
                     prescreen_mode="enforce")


def run_l_stream(cell: str, stream_index: int, screen_name: str, root: str, me70: float,
                 stats: dict[str, Any], wrap: Any = None, world: Any = None,
                 parent: str | None = None, ss: np.random.SeedSequence | None = None,
                 panel: list[tuple[str, float]] | None = None) -> None:
    if ss is None:
        ss = stream_parts(cell, stream_index)
    if world is None:
        world = n0v2.Law(np.random.default_rng(ss), hetero=cell == "L3")
    if parent is None:
        parent = f"PG1-{cell}-{stream_index}"
    children = ss.spawn(n0v2.L_SIBLINGS + 1)
    cases = confirm_cases()
    for j in range(1, n0v2.L_SIBLINGS + 1):
        child = f"CG1-{cell}-{stream_index}-{j}"
        selection = selection_records(cell, parent, child, np.random.default_rng(children[j]),
                                      f"{cell}-{stream_index}-{j}")
        inp = screen_input(parent, child, selection)
        context: dict[str, Any] = {}
        if screen_name == "V1":
            context["confirm_rows"] = first_confirm_pairs(world, parent, child, 0, cases)
        elif screen_name == "V2":
            context["parent_rows"] = parent_cache_scores(world, parent, 0, cases)
        elif screen_name in V3_PANELS:
            context["parent_panel"] = panel or []
        scr = make_screen(screen_name, candidate_id=f"{cell}-{stream_index}-{j}", parent=parent, child=child,
                          context=context)
        if wrap is not None:
            scr = wrap(scr)
        v = cache_gate(world, parent, child, root, me70, selection, scr, inp)
        record_verdict(stats, v, j)
        if v.verdict == "ACCEPT":
            break
    stats["streams_or_runs"] += 1


def cache_l13_combo(cell: str, screen_name: str, target: int, me: dict[str, Any], wrap: Any = None) -> dict[str, Any]:
    stats = empty_stats()
    root = tempfile.mkdtemp(prefix=f"g1-{cell}-{screen_name}-")
    try:
        if screen_name in V3_PANELS:
            size = V3_PANELS[screen_name]
            group = 0
            while stats["gated"] < target:
                entries = []
                for offset in range(size):
                    stream_index = size * group + offset
                    ss = stream_parts(cell, stream_index)
                    world = n0v2.Law(np.random.default_rng(ss), hetero=False)
                    parent = f"PG1-{cell}-{stream_index}"
                    score = float(sum(parent_cache_scores(world, parent, 0, confirm_cases())))
                    entries.append((stream_index, ss, world, parent, score))
                panel = [(parent, score) for _i, _ss, _w, parent, score in entries]
                for stream_index, ss, world, parent, _score in entries:
                    if stats["gated"] >= target:
                        break
                    run_l_stream(cell, stream_index, screen_name, root, me[cell], stats, wrap,
                                 world=world, parent=parent, ss=ss, panel=panel)
                group += 1
        else:
            stream_index = 0
            while stats["gated"] < target:
                run_l_stream(cell, stream_index, screen_name, root, me[cell], stats, wrap)
                stream_index += 1
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return finalize_stats(cell, screen_name, stats)


def cache_l2_combo(cell: str, screen_name: str, target: int, me: dict[str, Any], wrap: Any = None) -> dict[str, Any]:
    stats = empty_stats()
    root = tempfile.mkdtemp(prefix=f"g1-{cell}-{screen_name}-")
    cases = confirm_cases()
    try:
        run_index = 0
        while stats["gated"] < target:
            ss = stream_parts(cell, run_index)
            children = ss.spawn(n0v2.L2_PROPOSALS + 1)
            world = n0v2.Law(np.random.default_rng(ss), hetero=False)
            pick = np.random.default_rng(children[0])
            gen = [0] * n0v2.L2_PARENTS
            sib = [0] * n0v2.L2_PARENTS
            row_cache: dict[tuple[int, int], list[float]] = {}
            for t in range(n0v2.L2_PROPOSALS):
                k = int(pick.integers(n0v2.L2_PARENTS))
                sib[k] += 1
                j = sib[k]
                parent = f"PG1-L2-{run_index}-{k}"
                child = f"CG1-L2-{run_index}-{t}"
                selection = selection_records(cell, parent, child, np.random.default_rng(children[t + 1]),
                                              f"L2-{run_index}-{t}")
                inp = screen_input(parent, child, selection)
                context: dict[str, Any] = {}
                if screen_name == "V1":
                    context["confirm_rows"] = first_confirm_pairs(world, parent, child, gen[k], cases)
                elif screen_name == "V2":
                    key = (k, gen[k])
                    if key not in row_cache:
                        row_cache[key] = parent_cache_scores(world, parent, gen[k], cases)
                    context["parent_rows"] = row_cache[key]
                elif screen_name == "V3":
                    panel = []
                    for q in range(n0v2.L2_PARENTS):
                        key = (q, gen[q])
                        if key not in row_cache:
                            pq = f"PG1-L2-{run_index}-{q}"
                            row_cache[key] = parent_cache_scores(world, pq, gen[q], cases)
                        panel.append((f"PG1-L2-{run_index}-{q}", float(sum(row_cache[key]))))
                    context["parent_panel"] = panel
                scr = make_screen(screen_name, candidate_id=f"L2-{run_index}-{t}", parent=parent, child=child,
                                  context=context)
                if wrap is not None:
                    scr = wrap(scr)
                v = cache_gate(world, parent, child, root, me[cell], selection, scr, inp)
                record_verdict(stats, v, j)
                if v.verdict == "ACCEPT":
                    gen[k] += 1
                    sib[k] = 0
            stats["streams_or_runs"] += 1
            run_index += 1
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return finalize_stats(cell, screen_name, stats)


def m1_selection(stream_index: int, parent: str, children: list[str],
                 ss: np.random.SeedSequence) -> tuple[list[EvalRecord], dict[str, tuple[EvalRecord, ...]]]:
    parts = ss.spawn(len(children) + 1)
    base = np.random.default_rng(parts[0])
    cases = [(f"sel-M1-{stream_index}-{k}", SELECT_SEEDS[k]) for k in range(3)]
    parent_scores = [float(base.random() < 0.5) for _ in cases]
    all_records: list[EvalRecord] = [EvalRecord(parent, case, seed, "selection", p)
                                     for (case, seed), p in zip(cases, parent_scores, strict=True)]
    by_child: dict[str, tuple[EvalRecord, ...]] = {}
    for q, child in enumerate(children, start=1):
        rng = np.random.default_rng(parts[q])
        mine = [EvalRecord(child, case, seed, "selection", float(rng.random() < 0.5)) for case, seed in cases]
        all_records.extend(mine)
        pair: list[EvalRecord] = []
        for r, c in zip(all_records[:3], mine, strict=True):
            pair.extend([r, c])
        by_child[child] = tuple(pair)
    return all_records, by_child


def m1_audited(screen: Any, root: str, candidate_id: str) -> Any:
    """The kill switch live on M1 (I14): a tripped switch passes everything; otherwise a hash-chosen M1_AUDIT_RHO
    share of drops pass with audited=True, so gate_many parks their Stage-1 outcomes and folds them at rotations."""

    def audited(inp: PreScreenInput) -> PreScreenResult:
        if is_tripped(root):
            return replace(result(True, "kill_switch"), status="disabled:shadow_revert")
        out = screen(inp)
        digest = hashlib.sha256(f"G1-M1-audit|{candidate_id}".encode()).digest()
        if out.action == "DROP" and digest[0] < int(256 * M1_AUDIT_RHO):
            return replace(out, action="PASS", audited=True)
        return out

    return audited


def cache_m1_combo(cell: str, screen_name: str, target: int, me: dict[str, Any], wrap: Any = None) -> dict[str, Any]:
    stats = empty_stats()
    root = tempfile.mkdtemp(prefix=f"g1-M1-{screen_name}-")
    cases = confirm_cases()
    audits = 0
    family = {"gated": 0, "any_accept": 0}  # gate_many runs each child at alpha / k: its contract is per call
    try:
        ensure_state(root, M1_EPS_DROP)
        stream_index = 0
        while stats["gated"] < target:
            ss = stream_parts(cell, stream_index)
            world = n0v2.Law(np.random.default_rng(ss), hetero=False)
            parent = f"PG1-M1-{stream_index}"
            children = [f"CG1-M1-{stream_index}-{j}" for j in range(1, M1_K + 1)]
            all_selection, by_child = m1_selection(stream_index, parent, children, ss)
            inputs = {child: screen_input(parent, child, by_child[child]) for child in children}
            ids = {id(inputs[child]): child for child in children}

            def multiplex(inp: PreScreenInput, *, _ids=ids, _parent=parent, _stream=stream_index,
                          _children=tuple(children)) -> PreScreenResult:
                nonlocal audits
                child = _ids[id(inp)]
                j = _children.index(child) + 1
                cid = f"M1-{_stream}-{j}"
                scr = m1_audited(make_screen(screen_name, candidate_id=cid, parent=_parent, child=child), root, cid)
                out = scr(inp)
                audits += int(out.audited)
                return out

            scr = wrap(multiplex) if wrap is not None else multiplex
            _winner, verdicts = gate_many(world.score, parent=parent, children=children, cases=cases,
                                          selection=all_selection, state_dir=root, cache=True, prescreen=scr,
                                          prescreen_inputs=inputs, prescreen_mode="enforce", outcome="binary",
                                          horizon=n0v2.N_F, min_effect=me["L1"], seeds=[0], eval_id=EVAL_M1,
                                          hooked=True)
            for j, child in enumerate(children, start=1):
                record_verdict(stats, verdicts[child], j)
            if any(verdicts[c].verdict != "SCREENED" for c in children):
                family["gated"] += 1
                family["any_accept"] += int(any(verdicts[c].verdict == "ACCEPT" for c in children))
            stats["streams_or_runs"] += 1
            stream_index += 1
        ks = load_state(root) or {}
    finally:
        shutil.rmtree(root, ignore_errors=True)
    row = finalize_stats(cell, screen_name, stats)
    row["familywise"] = {**family, "rate": family["any_accept"] / family["gated"] if family["gated"] else 0.0}
    row["killswitch"] = {"eps_drop": M1_EPS_DROP, "audit_rho": M1_AUDIT_RHO, "audited": audits,
                         "folded": int(ks.get("n", 0)), "rotations": int(ks.get("rotations", 0)),
                         "e_value": float(ks.get("e_value", 1.0)), "tripped": bool(ks.get("tripped", False))}
    return row


def run_combo(task: tuple[str, str, int, dict[str, Any], Any]) -> dict[str, Any]:
    cell, screen, target, me, wrap = task
    if cell in PLAIN_CELLS:
        return plain_combo(cell, screen, target, me, wrap)
    if cell in ("L1", "L3"):
        return cache_l13_combo(cell, screen, target, me, wrap)
    if cell == "L2":
        return cache_l2_combo(cell, screen, target, me, wrap)
    if cell == "M1":
        return cache_m1_combo(cell, screen, target, me, wrap)
    raise ValueError(cell)


def heavy_workers() -> int:
    raw = os.environ.get("HEAVY_CORES")
    if raw:
        try:
            return max(1, int(raw))
        except ValueError:
            pass
    return max(1, min(8, (os.cpu_count() or 2) - 2))


def row_key(row: dict[str, Any]) -> str:
    return f"{row['cell']}.{row['screen']}"


def add_row_metrics(row: dict[str, Any], metrics: dict[str, dict], checks: dict[str, bool]) -> None:
    key = row_key(row)
    gated, candidates = int(row["gated"]), int(row["candidates"])
    metrics[f"{key}.false_accept_given_gated"] = common.rate_metric(int(row["accepts"]), gated)
    metrics[f"{key}.drop_rate"] = common.rate_metric(int(row["drops"]), candidates)
    metrics[f"{key}.gated"] = common.metric(float(gated), n=candidates)
    metrics[f"{key}.mean_pairs"] = common.metric(row["mean_pairs"], row["mean_pairs_ci_low"],
                                                  row["mean_pairs_ci_high"], row["mean_pairs_n"])
    metrics[f"{key}.mean_calls"] = common.metric(row["mean_calls"], row["mean_calls_ci_low"],
                                                  row["mean_calls_ci_high"], row["mean_calls_n"])
    if row["screen"] in CONTRACT_SCREENS:
        checks[f"{key}.false_accept_le_bar"] = bool(row["false_accept"] <= BAR)
    if "familywise" in row:
        # per child the M1 rate sits near alpha / k, far under the bar; the gate_many contract is per call, so the
        # call-level any-false-ACCEPT rate is held to the same bar
        fw = row["familywise"]
        metrics[f"{key}.familywise_false_accept_given_gated"] = common.rate_metric(int(fw["any_accept"]),
                                                                                    int(fw["gated"]))
        if row["screen"] in CONTRACT_SCREENS:
            checks[f"{key}.familywise_false_accept_le_bar"] = bool(fw["rate"] <= BAR)
    if "jge2" in row:
        j = row["jge2"]
        metrics[f"{key}.pr_accept_jge2_given_gated"] = common.rate_metric(int(j["accepts"]), int(j["gated"]))
        for sj, bin_ in row["by_j"].items():
            if int(sj) >= 2:
                metrics[f"{key}.pr_accept_j{sj}_given_gated"] = common.rate_metric(int(bin_["accepts"]),
                                                                                   int(bin_["gated"]))
        if row["screen"] in CONTRACT_SCREENS:
            checks[f"{key}.pr_accept_jge2_le_bar"] = bool(j["rate"] <= BAR)


def add_n0v2_comparisons(rows: list[dict[str, Any]], metrics: dict[str, dict]) -> None:
    path = common.ROOT / "results" / "N0v2.json"
    if not path.is_file():
        return
    doc = json.loads(path.read_text(encoding="utf-8"))
    ref_metrics = doc.get("metrics", {})
    for row in rows:
        if row["screen"] != "P0" or row["cell"] == "M1":
            continue
        ref_key = (f"{row['cell']}.false_accept_per_gated" if row["cell"] in CACHE_CELLS
                   else f"{row['cell']}.false_accept_rate")
        ref = ref_metrics.get(ref_key)
        if not ref:
            continue
        p0, p_ref = float(row["false_accept"]), float(ref["value"])
        n0, n_ref = int(row["gated"]), int(ref.get("n") or row["gated"])
        se = math.sqrt(p0 * (1 - p0) / max(1, n0) + p_ref * (1 - p_ref) / max(1, n_ref))
        diff = p0 - p_ref
        metrics[f"{row['cell']}.P0.minus_n0v2"] = common.metric(diff, diff - 1.96 * se, diff + 1.96 * se, n0)
        metrics[f"{row['cell']}.P0.n0v2"] = ref
        row["n0v2"] = {"rate": p_ref, "n": n_ref, "diff": diff, "mc_se": se}


def negative_control_checks(rows: list[dict[str, Any]], checks: dict[str, bool]) -> None:
    by = {row_key(row): row for row in rows}
    for screen in ("V1", "V2"):
        row = by.get(f"B1.{screen}")
        if row is not None:
            checks[f"negative_control.{screen.lower()}_b1_exceeds_bar"] = bool(row["false_accept"] > BAR)
    v3 = [by[f"{cell}.V3"]["false_accept"] for cell in ("L1", "L2") if f"{cell}.V3" in by]
    if v3:
        checks["negative_control.v3_l1_or_l2_exceeds_bar"] = bool(max(v3) > BAR)
    ks = [row["killswitch"] for row in rows if row["cell"] == "M1" and row["screen"] != "P0" and "killswitch" in row]
    if ks:
        # the M1 cell is the statement's "gate_many cell with the kill switch live": vacuous unless audited drops
        # reached Stage 1 and were folded at a rotation
        checks["m1.killswitch_exercised"] = bool(any(k["audited"] > 0 and k["folded"] > 0 for k in ks))


def run(n: int, cells: tuple[str, ...] = CELLS, screens: tuple[str, ...] | None = None,
        n_workers: int | None = None, screen_wrapper: Any = None) -> dict[str, Any]:
    me = planner_mdes()
    tasks = [(cell, screen, n, me, screen_wrapper) for cell, screen in combos(cells, screens)]
    workers = 1 if screen_wrapper is not None else (heavy_workers() if n_workers is None else n_workers)
    rows = pmap(run_combo, tasks, workers)
    rows.sort(key=lambda r: (CELLS.index(r["cell"]), SCREEN_ORDER.index(r["screen"])))
    metrics: dict[str, dict] = {}
    checks: dict[str, bool] = {}
    for row in rows:
        add_row_metrics(row, metrics, checks)
    add_n0v2_comparisons(rows, metrics)
    negative_control_checks(rows, checks)
    return {"metrics": metrics, "checks": checks, "rows": rows, "mde": me, "workers": workers}


def format_table(rows: list[dict[str, Any]]) -> str:
    head = ("cell  screen  candidates  gated  drop    false-accept  Wilson95           "
            "A_j>=2  n_j>=2")
    lines = [head, "-" * len(head)]
    for r in rows:
        ci = f"[{r['ci_low']:.4f},{r['ci_high']:.4f}]" if r["ci_low"] is not None else "[none]"
        if "jge2" in r:
            j = r["jge2"]
            ja = f"{j['rate']:.4f}"
            jn = str(j["gated"])
        else:
            ja, jn = "-", "-"
        lines.append(f"{r['cell']:<5} {r['screen']:<7} {r['candidates']:>10} {r['gated']:>6} "
                     f"{r['drop_rate']:.4f}  {r['false_accept']:.4f}        {ci:<18} {ja:>6} {jn:>7}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m bench.g1", description="G1: screens and invariant I10 null calibration.")
    ap.add_argument("--smoke", type=int, default=None, help="gated candidates per cell and screen, to a temp dir")
    ap.add_argument("--out", help="directory for S0G1.json (default results/, or a temp dir with --smoke)")
    ap.add_argument("--workers", type=int, default=None, help="worker processes (default: HEAVY_CORES, then local cores)")
    argv = list(sys.argv[1:] if argv is None else argv)
    args = ap.parse_args(argv)
    if args.smoke is None:
        common.require_clean()
    n = args.smoke or GATED
    t0 = time.perf_counter()
    r = run(n, n_workers=args.workers)
    elapsed = time.perf_counter() - t0
    passed = all(r["checks"].values())
    config = {
        "gated_target_per_cell_screen": n, "cells": list(CELLS), "screens_by_cell": {c: list(screens_for_cell(c)) for c in CELLS},
        "contract_screens": list(CONTRACT_SCREENS), "bar": BAR, "selection_draws": 3,
        "rng": "numpy SeedSequence([401, cell_index, gate_index]); selection draws use spawned children",
        "cell_order": list(CELLS), "mde": r["mde"], "mde_source": "bench.n0v2.mdes(), imported",
        "l": {"siblings": n0v2.L_SIBLINGS, "horizon": n0v2.N_F, "pool": n0v2.L_POOL,
              "l2_parents": n0v2.L2_PARENTS, "l2_proposals": n0v2.L2_PROPOSALS},
        "m1": {"children": M1_K, "horizon": n0v2.N_F, "bonferroni": "alpha / 4 over all four children",
               "min_effect": "n0v2 L1 planner MDE", "killswitch": {"eps_drop": M1_EPS_DROP, "audit_rho": M1_AUDIT_RHO}},
        "v3_panels": V3_PANELS,
        "rows": r["rows"], "checks": r["checks"], "smoke": args.smoke is not None,
        "elapsed_seconds": elapsed, "workers": r["workers"],
    }
    out = Path(args.out) if args.out else (Path(tempfile.mkdtemp(prefix="g1-smoke-")) if args.smoke else common.RESULTS)
    saved, common.RESULTS = common.RESULTS, out
    try:
        path = common.write_result("S0G1", config=config, seeds=[SEED, n0v2.PLAN_SEED],
                                   n=sum(int(row["gated"]) for row in r["rows"]), metrics=r["metrics"],
                                   pass_bar=PASS_BAR, passed=passed,
                                   statement=common.ROOT / "bench" / "STATEMENT-V03.md",
                                   command=COMMAND if args.smoke is None else shlex.join(["python", "-m", "bench.g1", *argv]),
                                   allow_dirty=args.smoke is not None)
    finally:
        common.RESULTS = saved
    print(format_table(r["rows"]))
    failed = [k for k, v in r["checks"].items() if not v]
    print(f"G1 {'PASS' if passed else 'FAIL'}: {len(r['checks']) - len(failed)} of {len(r['checks'])} checks"
          + (f"; failed {failed}" if failed else "") + f"; {elapsed:.1f}s; wrote {path}", file=sys.stderr)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
