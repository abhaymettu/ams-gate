"""The resumable AC hill-climb unit: one task and one run seed, 40 proposer iterations.

A unit directory is results/logs/AC/<task>/run<seed>/ by default. `unit.json` is written last. A directory without it
is a crashed attempt: the next start renames it `<name>.partial-<n>` and restarts the unit cleanly.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import re
import shutil
import time
from pathlib import Path
from typing import Any

import numpy as np

from ams_gate.contracts import EvalRecord, Verdict
from ams_gate.integrations.hillclimb import confirm_win
from ams_gate.prescreen.types import PreScreenInput
from bench import common
from bench.ac.sandbox import Sandbox, ScoreJob, ScoreResult
from bench.ac.tasks import (
    CONFIRM_FAMILIES,
    CONFIRM_SEEDS,
    HELDOUT_SEEDS,
    SELECTION_FAMILIES,
    SELECTION_SEEDS,
    SPLIT,
    TASKS,
    Draw,
    Task,
    family_case,
    make_draw,
    make_draws,
)
from bench.r1r2.executor import CallLog, Executor, sha12

LOG_ROOT = common.RESULTS / "logs" / "AC"
PROPOSALS = 40
STATEMENT_V03 = common.ROOT / "bench" / "STATEMENT-V03.md"
_CODE_BLOCK = re.compile(r"```python\s*\n(.*?)```", re.IGNORECASE | re.DOTALL)


def unit_dir(log_root: Path, task: str, run_seed: int) -> Path:
    return Path(log_root) / task / f"run{int(run_seed)}"


def enforce_unit_dir(log_root: Path, task: str, run_seed: int) -> Path:
    return Path(log_root) / "enforce" / task / f"seed{int(run_seed)}"


def statement_v03_sha256() -> str:
    return hashlib.sha256(STATEMENT_V03.read_bytes()).hexdigest()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_source(d: Path, source: str) -> str:
    sha = sha12(source)
    path = d / "sources" / f"{sha}.py"
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")
    return sha


def extract_code(reply: str) -> tuple[str | None, bool]:
    """First fenced python block; `parse_fail` when the reply has none."""
    m = _CODE_BLOCK.search(reply)
    if not m:
        return None, True
    text = m.group(1)
    # The newline that puts the closing fence on its own line is framing, not source text.
    return text.removesuffix("\n"), False


def _json_value(x: Any) -> Any:
    try:
        json.dumps(x, allow_nan=False)
        return x
    except (TypeError, ValueError):
        return repr(x)


def _short(text: Any, limit: int = 160) -> str:
    value = repr(text) if not isinstance(text, str) else text
    return value if len(value) <= limit else value[:limit - 3] + "..."


def prescreen_input(brief: str, parent: str, child: str, rows: list[dict[str, Any]],
                    records: list[EvalRecord]) -> PreScreenInput:
    """The Stage-0 input of one gated AC proposal, from its logged draw rows (the enforce replay rebuilds it so)."""
    diff = "".join(difflib.unified_diff(parent.splitlines(keepends=True), child.splitlines(keepends=True),
                                        fromfile="parent.py", tofile="candidate.py"))
    traces = tuple(
        f"input {drow['input_repr']}; expected {_short(drow['expected'])}; "
        f"parent {_short(drow.get('parent_output'))}; child {_short(drow.get('child_output'))}"
        for drow in rows
    )
    return PreScreenInput(candidate_text=child, parent_text=parent, diff=diff, task_brief=brief, kind="code",
                          case_targets=tuple(str(drow["expected"]) for drow in rows), selection=tuple(records),
                          traces=traces)


def draw_doc(draw: Draw, parent: ScoreResult | None = None, child: ScoreResult | None = None) -> dict[str, Any]:
    doc: dict[str, Any] = {"family": draw.family, "case": draw.case, "seed": draw.seed,
                           "input": _json_value(draw.value), "input_repr": repr(draw.value), "expected": draw.expected}
    if parent is not None:
        doc["parent_output"] = parent.shown
        doc["parent_score"] = parent.score
    if child is not None:
        doc["child_output"] = child.shown
        doc["child_score"] = child.score
    return doc


def selection_pool(task: Task) -> list[Draw]:
    return make_draws(task, SELECTION_FAMILIES, SELECTION_SEEDS)


def score_draws(sandbox: Sandbox, source: str, draws: list[Draw]) -> list[ScoreResult]:
    jobs = [ScoreJob(source, d.family, d.seed, d.value, d.expected) for d in draws]
    return sandbox.score_many(jobs)


def pick_selection_draws(task: Task, run_seed: int, iteration: int, pool: list[Draw],
                         parent_scores: list[int]) -> list[Draw]:
    """Three failed selection draws; when fewer than three failures exist, failures are kept and the rest filled."""
    rng = np.random.default_rng([410, task.index, int(run_seed), int(iteration)])
    failed = np.array([i for i, s in enumerate(parent_scores) if s == 0], dtype=np.int64)
    if len(failed) >= 3:
        chosen = [int(i) for i in rng.choice(failed, size=3, replace=False)]
    else:
        chosen = [int(i) for i in failed]
        rest = np.array([i for i in range(len(pool)) if i not in set(chosen)], dtype=np.int64)
        need = 3 - len(chosen)
        chosen.extend(int(i) for i in rng.choice(rest, size=need, replace=False))
        rng.shuffle(chosen)
    return [pool[i] for i in chosen]


def build_prompt(task: Task, parent: str, draws: list[Draw], parent_results: list[ScoreResult]) -> str:
    blocks = [task.brief, "", "PARENT CODE:", "```python", parent, "```", "", "SELECTED EXAMPLES:"]
    for i, (draw, res) in enumerate(zip(draws, parent_results, strict=True), start=1):
        blocks.extend([
            f"INPUT {i}: {draw.value!r}",
            f"EXPECTED {i}: {draw.expected!r}",
            f"PARENT ACTUAL {i}: {res.shown!r}",
        ])
    blocks.extend(["", "Revise the function so it is correct in general, not only on these examples.",
                   "Return the whole revised function in exactly one ```python block."])
    return "\n".join(blocks)


def _verdict_doc(v: Verdict) -> dict[str, Any]:
    return json.loads(json.dumps(v.to_dict(), allow_nan=False))


def _atomic_write_json(path: Path, doc: dict[str, Any]) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(doc, indent=1, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def prepare_unit_dir(d: Path) -> dict[str, Any] | None:
    done = d / "unit.json"
    if done.is_file():
        return json.loads(done.read_text(encoding="utf-8"))
    if d.exists():
        k = 1
        while d.with_name(f"{d.name}.partial-{k}").exists():
            k += 1
        d.rename(d.with_name(f"{d.name}.partial-{k}"))
    d.mkdir(parents=True)
    (d / "sources").mkdir(exist_ok=True)
    return None


class ProposerCaller:
    """One proposer plus its append-only call log."""

    def __init__(self, proposer: Any, log: CallLog) -> None:
        self.proposer = proposer
        self.log = log
        self.count = 0

    def complete(self, prompt: str, *, iteration: int) -> tuple[str, dict[str, Any]]:
        self.count += 1
        ref = {"file": "calls.jsonl", "line": self.count, "prompt_sha": sha12(prompt)}
        try:
            out, secs, attempts = self.proposer.complete(prompt)
        except Exception as exc:
            self.log.write(kind="propose", iteration=iteration, prompt_sha=ref["prompt_sha"], output=None,
                           error=f"{type(exc).__name__}: {exc}", secs=None, attempts=None)
            raise
        self.log.write(kind="propose", iteration=iteration, prompt_sha=ref["prompt_sha"], output=out,
                       score=None, secs=round(float(secs), 3), attempts=int(attempts))
        return out, ref


def run_unit(task_name: str, run_seed: int, *, proposer: Any = None, log_root: Path = LOG_ROOT,
             sandbox: Sandbox | None = None, enforce: bool = False, prescreen_factory: Any = None,
             prescreen_mode: str = "enforce", prescreen_meta: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run or resume one AC unit. The default proposer is the v0.2 Haiku executor; tests inject a fake."""
    task = TASKS[task_name]
    d = enforce_unit_dir(log_root, task_name, run_seed) if enforce else unit_dir(log_root, task_name, run_seed)
    done = prepare_unit_dir(d)
    if done is not None:
        return done
    proposer = Executor() if proposer is None else proposer
    sandbox = Sandbox() if sandbox is None else sandbox
    caller = ProposerCaller(proposer, CallLog(d / "calls.jsonl"))
    proposals_path = d / "proposals.jsonl"
    gate_dir = d / "ams-gate"
    gate_dir.mkdir(exist_ok=True)
    screen = prescreen_factory(gate_dir) if prescreen_factory is not None else None
    pool = selection_pool(task)
    parent = task.seed_solution
    write_source(d, parent)
    accepts = 0
    t0 = time.time()

    with proposals_path.open("a", encoding="utf-8") as proposal_log:
        for iteration in range(PROPOSALS):
            parent_pool = score_draws(sandbox, parent, pool)
            pool_scores = [r.score for r in parent_pool]
            draws = pick_selection_draws(task, run_seed, iteration, pool, pool_scores)
            by_key = {(x.family, x.seed): r for x, r in zip(pool, parent_pool, strict=True)}
            parent_before = [by_key[(x.family, x.seed)] for x in draws]
            prompt = build_prompt(task, parent, draws, parent_before)
            reply, call_ref = caller.complete(prompt, iteration=iteration)
            child, parse_fail = extract_code(reply)
            if child is None:
                child = parent
            parent_sha = write_source(d, parent)
            child_sha = write_source(d, child)

            jobs = []
            for source in (parent, child):
                jobs.extend(ScoreJob(source, x.family, x.seed, x.value, x.expected) for x in draws)
            both = sandbox.score_many(jobs)
            n = len(draws)
            parent_sel = both[:n]
            child_sel = both[n:]
            parent_score = float(np.mean([r.score for r in parent_sel]))
            child_score = float(np.mean([r.score for r in child_sel]))
            rows = [draw_doc(x, p, c) for x, p, c in zip(draws, parent_sel, child_sel, strict=True)]
            records = [EvalRecord(name, x.case, x.seed, "selection", float(res.score))
                       for x, p, c in zip(draws, parent_sel, child_sel, strict=True)
                       for name, res in (("parent", p), ("child", c))]
            gated = child_score > parent_score
            verdict = None
            verdict_doc = None
            calls = 0
            if gated:
                def evaluate(candidate: str, case: str, seed: int) -> bool:
                    family = int(case.removeprefix("family"))
                    confirm_draw = make_draw(task, family, int(seed))
                    res = sandbox.score_one(ScoreJob(candidate, family, int(seed), confirm_draw.value,
                                                     confirm_draw.expected))
                    return bool(res.score)

                prescreen_kwargs: dict[str, Any] = {}
                if screen is not None:
                    ps_input = prescreen_input(task.brief, parent, child, rows, records)
                    prescreen_kwargs = {"prescreen": screen, "prescreen_input": ps_input,
                                        "prescreen_mode": prescreen_mode}
                verdict = confirm_win(
                    evaluate,
                    [family_case(i) for i in CONFIRM_FAMILIES],
                    selection=records,
                    parent=parent,
                    child=child,
                    mode="auto",
                    outcome="binary",
                    max_pairs=70,
                    seeds=list(CONFIRM_SEEDS),
                    state_dir=str(gate_dir),
                    cache=True,
                    hooked=True,
                    parent_id=f"ac:{parent_sha}",
                    eval_id=f"bench.ac.{task.name}.sandbox:v1",
                    **prescreen_kwargs,
                )
                verdict_doc = _verdict_doc(verdict)
                calls = int(verdict.calls or 0)
            accepted = verdict is not None and verdict.verdict == "ACCEPT"
            old_parent = parent
            if accepted:
                parent = child
                accepts += 1
            row = {
                "iteration": iteration,
                "parent_sha12": parent_sha,
                "child_sha12": child_sha,
                "parent_source": old_parent,
                "child_source": child,
                "draws": rows,
                "selection": [r.__dict__.copy() for r in records],
                "parent_selection_score": parent_score,
                "child_selection_score": child_score,
                "gated": gated,
                "verdict": verdict_doc,
                "calls": calls,
                "accepted": accepted,
                "parse_fail": parse_fail,
                "proposer_call": call_ref,
            }
            proposal_log.write(json.dumps(row, sort_keys=True, allow_nan=False) + "\n")
            proposal_log.flush()

    final_sha = write_source(d, parent)
    doc = {
        "task": task_name,
        "task_index": task.index,
        "run_seed": int(run_seed),
        "proposals": PROPOSALS,
        "accepts": accepts,
        "seed_sha12": sha12(task.seed_solution),
        "final_parent_sha12": final_sha,
        "split": {k: list(v) for k, v in SPLIT.items()},
        "seed_ranges": {"selection": [min(SELECTION_SEEDS), max(SELECTION_SEEDS)],
                        "confirm": [min(CONFIRM_SEEDS), max(CONFIRM_SEEDS)],
                        "heldout": [min(HELDOUT_SEEDS), max(HELDOUT_SEEDS)]},
        "executor_calls": caller.count,
        "wall_s": round(time.time() - t0, 3),
        "statement_sha256": statement_v03_sha256(),
    }
    if prescreen_meta is not None:
        doc["prescreen"] = dict(prescreen_meta)
    _atomic_write_json(d / "unit.json", doc)
    return doc


def completed_units(log_root: Path = LOG_ROOT) -> list[tuple[Path, dict[str, Any]]]:
    root = Path(log_root)
    out = []
    if not root.is_dir():
        return out
    for path in sorted(root.glob("*/run*/unit.json")):
        out.append((path.parent, json.loads(path.read_text(encoding="utf-8"))))
    return out


def reset_partial_dirs(log_root: Path = LOG_ROOT) -> list[str]:
    """Rename crashed unit directories without touching completed ones; used by status and tests."""
    moved = []
    root = Path(log_root)
    if not root.is_dir():
        return moved
    for d in sorted(root.glob("*/run*")):
        if d.is_dir() and not (d / "unit.json").is_file() and ".partial-" not in d.name:
            k = 1
            while d.with_name(f"{d.name}.partial-{k}").exists():
                k += 1
            d.rename(d.with_name(f"{d.name}.partial-{k}"))
            moved.append(f"{d}.partial-{k}")
    return moved


def clear_unit(d: Path) -> None:
    """Remove a scratch unit directory. Never used by the live CLI; tests use it on temporary trees only."""
    if d.exists():
        shutil.rmtree(d)
