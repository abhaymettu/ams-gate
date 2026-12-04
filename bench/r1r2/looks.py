"""Look-level audit of every R1 and R2 gate, and the code the runs ran on.

A verdict logs only its stopping look. The audit replays each gate from its logged scores with the gate's clustered
SE wrapped, so every look is seen: its pairs, distinct cases, mean and SE. A look with SE 0 has a zero-width interval;
it decides (ACCEPT or REJECT) whenever its mean is not 0. R2 replays are checked against the logged verdicts.
"""

from __future__ import annotations

import contextlib
import importlib
import json
import math
import subprocess
from collections.abc import Callable, Generator, Iterator

import numpy as np

from ams_gate import EvalRecord
from ams_gate.stats.core import n_clusters
from bench import common
from bench.common import ROOT
from bench.r1r2.data import SPLIT_SIZES
from bench.r1r2.executor import CallLog, read_jsonl
from bench.r1r2.run import CONFIRM_MAX_PAIRS, R1_LOGS, R2_LOGS, confirm_seed, task_splits

FEW_CASES = 10
CONFIRM_CASES = dict(SPLIT_SIZES)["confirm"]
gate_module = importlib.import_module("ams_gate.gate")  # the module: the package re-exports `gate`, the function


@contextlib.contextmanager
def recording(looks: list[dict]) -> Generator[None]:
    original = gate_module.clustered_se

    def wrapped(d: np.ndarray, case_idx: np.ndarray) -> float:
        se = original(d, case_idx)
        looks.append({"n": len(d), "cases": n_clusters(case_idx), "mean": float(d.mean()), "se": float(se)})
        return se

    setattr(gate_module, "clustered_se", wrapped)  # noqa: B010 (a module attribute typed as its def)
    try:
        yield
    finally:
        setattr(gate_module, "clustered_se", original)  # noqa: B010


def _git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=False).stdout.strip()


def log_code(step: str) -> None:
    """One row per runner invocation: the commit, the last commit touching ams_gate/, and uncommitted changes."""
    CallLog(R2_LOGS / "code.jsonl").write(
        step=step,
        git_commit=_git("rev-parse", "HEAD"),
        ams_gate_commit=_git("log", "-1", "--format=%H", "--", "ams_gate"),
        dirty=bool(_git("status", "--porcelain", "--untracked-files=no")),
    )


def ran_on() -> list[dict]:
    return [
        {k: r[k] for k in ("step", "git_commit", "ams_gate_commit", "dirty", "ts", "note") if k in r}
        for r in read_jsonl(R2_LOGS / "code.jsonl")
    ]


def _summary(gates: list[list[dict]]) -> dict:
    looks = [lk for g in gates for lk in g]
    zero = [lk for lk in looks if lk["se"] == 0.0]
    return {
        "gates": len(gates),
        "looks": len(looks),
        "looks_se_zero": len(zero),
        "looks_se_zero_mean_nonzero": sum(1 for lk in zero if lk["mean"] != 0.0),
        "gates_with_a_se_zero_look": sum(1 for g in gates if any(lk["se"] == 0.0 for lk in g)),
        "stopping_looks_se_zero": sum(1 for g in gates if g and g[-1]["se"] == 0.0),
        f"looks_under_{FEW_CASES}_cases": sum(1 for lk in looks if lk["cases"] < FEW_CASES),
        "min_cases_at_a_look": min((lk["cases"] for lk in looks), default=None),
    }


def audit_r1() -> dict:
    """The offline gate of each re-scored candidate, as report.candidate_stats calls it."""
    gates = []
    for row in read_jsonl(R1_LOGS / "rescore_pairs.jsonl"):
        records = [
            EvalRecord(cand, c, s, "confirm", score)
            for c, s, p, ch in row["pairs"]
            for cand, score in (("parent", p), ("child", ch))
        ]
        looks: list[dict] = []
        with recording(looks):
            gate_module.gate(records=records, mode="sequential")
        gates.append(looks)
    return _summary(gates)


def _r2_gates() -> Iterator[tuple[dict, Callable[[str, str, int], float] | None, range]]:
    """Each logged ams-gate verdict with an evaluate over its cached confirm scores (None if they cannot be paired).

    A gate's pairs sit at its own seed labels and only its scored blocks are cached (blocks end at looks), so the
    cache holds exactly the pairs it used: parent and child are the orientation whose mean gain is the logged one."""
    _, sp = task_splits()
    confirm = sp["confirm"]
    if len(confirm) != CONFIRM_CASES:
        raise SystemExit(f"confirm split has {len(confirm)} cases, STATEMENT says {CONFIRM_CASES}")
    n_seeds = -(-CONFIRM_MAX_PAIRS // len(confirm))
    scores: dict[tuple[int, int], dict[tuple[str, str], float]] = {}
    for r in read_jsonl(R2_LOGS / "confirm.jsonl"):
        scores.setdefault((r["run"], r["seed"]), {})[(r["candidate"], r["case"])] = r["score"]
    for row in read_jsonl(R2_LOGS / "gate_verdicts.jsonl"):
        v, run = row["verdict"], row["run"]
        first = min(v["fresh_seeds"])
        seeds = range(first, first + n_seeds)
        off = row.get("label_offset", 0)  # resumed run: labels moved past those already scored
        table = {
            (c, case, s): x for s in seeds for (c, case), x in scores.get((run, confirm_seed(run, s + off)), {}).items()
        }
        found = None
        for parent, child in _orientations({c for c, _, _ in table}):
            d = [table[(child, case, s)] - x for (c, case, s), x in table.items() if c == parent]
            if len(d) == v["n"] and math.isclose(sum(d) / len(d), v["paired_gain"], abs_tol=1e-12):
                found = (parent, child)
                break
        if found is None:
            yield row, None, seeds
            continue

        def evaluate(candidate: str, case: str, seed: int, pc: tuple[str, str] = found, table: dict = table) -> float:
            text = pc[1] if candidate == "child" else pc[0]
            return table[(text, confirm[int(case.removeprefix("confirm:"))].id, seed)]

        yield row, evaluate, seeds


def _replay(evaluate: Callable[[str, str, int], float], seeds: range, looks: list[dict]):
    cases = [f"confirm:{i}" for i in range(CONFIRM_CASES)]
    with recording(looks):
        return gate_module.gate(evaluate, cases=cases, seeds=seeds, max_pairs=CONFIRM_MAX_PAIRS, mode="sequential")


def audit_r2() -> dict:
    """Each logged ams-gate verdict replayed from its cached confirm scores; a replay must give the logged verdict."""
    gates, mismatched = [], []
    for row, evaluate, seeds in _r2_gates():
        looks: list[dict] = []
        w = None
        if evaluate is not None:
            with contextlib.suppress(KeyError):
                w = _replay(evaluate, seeds, looks)
        v = row["verdict"]
        if w is None or (w.verdict, w.n, w.paired_gain) != (v["verdict"], v["n"], v["paired_gain"]):
            mismatched.append({"run": row["run"], "label": row["label"]})
            continue
        gates.append(looks)
    return {**_summary(gates), "replayed_to_logged_verdict": len(gates), "not_replayed": mismatched}


def fixed_gate_replay(r1_candidates: list[dict]) -> tuple[dict, dict]:
    """Every R2 ams-gate verdict and every R1 offline verdict replayed with the gate code now checked out, from the
    logged scores. An R2 replay that asks for pairs the run never scored (it would look past where the run stopped)
    is undetermined: nothing is rerun."""
    code = {"ams_gate_commit": _git("log", "-1", "--format=%H", "--", "ams_gate"), "git_commit": _git("rev-parse", "HEAD")}
    r2: dict = {**code, "replayed": 0, "changed": [], "undetermined": [], "unpaired": []}
    for row, evaluate, seeds in _r2_gates():
        v = row["verdict"]
        where = {"run": row["run"], "label": row["label"], "logged": v["verdict"], "logged_n": v["n"]}
        if evaluate is None:
            r2["unpaired"].append(where)
            continue
        try:
            w = _replay(evaluate, seeds, [])
        except KeyError:
            r2["undetermined"].append(where)
            continue
        r2["replayed"] += 1
        if w.verdict != v["verdict"]:
            r2["changed"].append({**where, "fixed": w.verdict, "fixed_n": w.n, "fixed_ci": [w.ci_low, w.ci_high]})
    r1: dict = {**code, "replayed": 0, "changed": []}
    rows = {(r["run"], r["index"]): r for r in read_jsonl(R1_LOGS / "rescore_pairs.jsonl")}
    for cand in r1_candidates:
        row = rows[(cand["run"], cand["index"])]
        records = [EvalRecord(c_, c, s, "confirm", score)
                   for c, s, p, ch in row["pairs"] for c_, score in (("parent", p), ("child", ch))]
        w = gate_module.gate(records=records, mode="sequential")
        r1["replayed"] += 1
        if w.verdict != cand["verdict"]:
            r1["changed"].append({"run": cand["run"], "index": cand["index"], "logged": cand["verdict"],
                                  "fixed": w.verdict, "fixed_n": w.n})
    for block in (r1, r2):
        block["changed_count"] = len(block["changed"])
    return r1, r2


def _orientations(cands: set[str]) -> list[tuple[str, str]]:
    if len(cands) == 1:
        (c,) = cands
        return [(c, c)]
    if len(cands) == 2:
        a, b = sorted(cands)
        return [(a, b), (b, a)]
    return []


def add_fixed_gate_replay() -> dict:
    """Adds config.fixed_gate_replay to results/R1.json and results/R2.json; every other field stays as the run wrote
    it (headline numbers on the code in config.ran_on)."""
    docs = {arm: json.loads((common.RESULTS / f"{arm}.json").read_text(encoding="utf-8")) for arm in ("R1", "R2")}
    blocks = dict(zip(("R1", "R2"), fixed_gate_replay(docs["R1"]["config"]["candidates"]), strict=True))
    for arm, doc in docs.items():
        doc["config"]["fixed_gate_replay"] = blocks[arm]
        (common.RESULTS / f"{arm}.json").write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return blocks
