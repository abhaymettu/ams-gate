"""Pilot, GEPA runs for both R2 arms, held-out scoring, and the R1 re-score (STATEMENT R1, R2).

Every LLM call goes through one Executor (8 in flight) and is logged under results/logs/R1/ or results/logs/R2/.
Seed labels are per run, so runs are independent replicates: run r scores held-out pairs at labels 100r+1..100r+3
(both arms, and the R1 re-score of run r's candidates). The GEPA hook gives each gate of a run seeds no earlier gate
used (from the run seed + 1); seed s of run r is confirm label 1,000,000 r + s, so no score is reused across gates or
runs: a child's winning confirm draw never becomes its baseline as a parent, and a parent is drawn afresh per child. Scores are cached per (candidate, case, seed label, split),
so within a gate, and between R2 held-out and the R1 re-score of the same run, each is scored once.
"""

from __future__ import annotations

import json
import sys
import threading
from collections.abc import Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from bench.common import RESULTS, statement_sha256
from bench.r1r2 import data
from bench.r1r2.data import Example
from bench.r1r2.executor import CallLog, Executor, QuotaWatch, read_jsonl, sha12

LOGS = RESULTS / "logs"
R1_LOGS = LOGS / "R1"
R2_LOGS = LOGS / "R2"
TASK_FILE = R1_LOGS / "task.json"
MAX_METRIC_CALLS = 300
CONFIRM_MAX_PAIRS = 70
ARMS = ("naive", "ams-gate")
R2_RUNS = (1, 2, 3)  # STATEMENT run seeds; naive runs 4 to 6 exist only to feed the R1 re-score
GEPA_DIR_ENV = "AMS_GATE_GEPA_DIR"  # GEPA run_dir state lives outside the repo

_ctx = threading.local()  # the GEPA run a thread is serving: arm, run


def heldout_seeds(run: int) -> tuple[int, ...]:
    """Replicate labels for run r's held-out pairs (R2) and the re-score of its candidates (R1)."""
    return tuple(100 * run + k for k in (1, 2, 3))


def confirm_seed(run: int, seed: int) -> int:
    """Confirm label of the hook's gate seed s in run r (the ams-gate arm's confirm pairs)."""
    if not 0 <= seed < 1_000_000:
        raise ValueError("hook seed out of range")
    return 1_000_000 * run + seed


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


class Scorer:
    """Scores (instruction, example, seed label) with Haiku and logs each call; test and confirm scores cached."""

    def __init__(self, executor: Executor) -> None:
        self.ex = executor
        self.logs: dict[Path, CallLog] = {}
        self.cache: dict[tuple[str, str, int, str], float] = {}
        self.candidates: dict[str, str] = {}
        self._inflight: dict[tuple[str, str, int, str], Future] = {}
        self._lock = threading.Lock()
        for path in (R2_LOGS / "test.jsonl", R1_LOGS / "rescore.jsonl", R2_LOGS / "confirm.jsonl"):
            for row in read_jsonl(path):
                self.cache[(row["candidate"], row["case"], row["seed"], row["split"])] = row["score"]
        for row in read_jsonl(R2_LOGS / "candidates.jsonl"):
            self.candidates[row["candidate"]] = row["text"]

    def _log(self, path: Path) -> CallLog:
        with self._lock:
            if path not in self.logs:
                self.logs[path] = CallLog(path)
            return self.logs[path]

    def remember(self, instruction: str) -> str:
        cid = sha12(instruction)
        with self._lock:
            new = cid not in self.candidates
            self.candidates[cid] = instruction
        if new:
            self._log(R2_LOGS / "candidates.jsonl").write(candidate=cid, text=instruction)
        return cid

    def score(self, instruction: str, example: Example, seed: int, *, kind: str, split: str, path: Path,
              cached: bool = False) -> float:
        cid = self.remember(instruction)
        if not cached:
            return self._call(instruction, cid, example, seed, kind=kind, split=split, path=path)
        key = (cid, example.id, seed, split)
        with self._lock:
            if key in self.cache:
                return self.cache[key]
            fut = self._inflight.get(key)
            owner = fut is None
            if owner:
                fut = self._inflight[key] = Future()
        assert fut is not None
        if not owner:
            return fut.result()  # single flight: a cached key is scored once even when asked for concurrently
        try:
            s = self._call(instruction, cid, example, seed, kind=kind, split=split, path=path)
        except BaseException as e:
            fut.set_exception(e)
            raise
        finally:
            with self._lock:
                self._inflight.pop(key, None)
        with self._lock:
            self.cache[key] = s
        fut.set_result(s)
        return s

    def _call(self, instruction: str, cid: str, example: Example, seed: int, *, kind: str, split: str,
              path: Path) -> float:
        text = data.prompt(instruction, example.input)
        out, secs, attempts = self.ex.complete(text)
        s = data.exact_match(out, example.target)
        self._log(path).write(arm=getattr(_ctx, "arm", None), run=getattr(_ctx, "run", None), kind=kind,
                              split=split, candidate=cid, prompt_sha=sha12(text), case=example.id, seed=seed,
                              output=out, target=example.target, score=s, secs=round(secs, 2), attempts=attempts)
        return s

    def score_many(self, jobs: Sequence[tuple[str, Example, int]], **kw: Any) -> list[float]:
        arm, run = getattr(_ctx, "arm", None), getattr(_ctx, "run", None)

        def one(job: tuple[str, Example, int]) -> float:
            _ctx.arm, _ctx.run = arm, run
            return self.score(*job, **kw)

        if len(jobs) <= 1:
            return [one(j) for j in jobs]
        with ThreadPoolExecutor(max_workers=min(len(jobs), 8)) as pool:
            return list(pool.map(one, jobs))

    def reflect(self, prompt: str | list[dict[str, Any]]) -> str:
        text = prompt if isinstance(prompt, str) else "\n\n".join(str(m.get("content", "")) for m in prompt)
        out, secs, attempts = self.ex.complete(text)
        self._log(R2_LOGS / "reflection.jsonl").write(arm=getattr(_ctx, "arm", None), run=getattr(_ctx, "run", None),
                                                      kind="reflection", prompt_sha=sha12(text), case=None,
                                                      seed=None, output=out, score=None, secs=round(secs, 2),
                                                      attempts=attempts)
        return out


# ---------------------------------------------------------------- pilot


def pilot(scorer: Scorer) -> dict:
    """STATEMENT R1 pilot: tasks in order, 30 examples each at seed label 0; the first in [0.30, 0.70] is chosen."""
    if TASK_FILE.is_file():
        return json.loads(TASK_FILE.read_text(encoding="utf-8"))
    path = R1_LOGS / "pilot.jsonl"
    tried: dict[str, float] = {}
    chosen = None
    for task in data.TASKS:
        examples = data.pilot_examples(data.load_task(task))
        _ctx.arm, _ctx.run = "pilot", None
        scores = scorer.score_many([(data.SEED_INSTRUCTION, e, data.PILOT_SEED_LABEL) for e in examples],
                                   kind="pilot", split="pilot", path=path)
        tried[task] = float(np.mean(scores))
        log(f"pilot {task}: accuracy {tried[task]:.3f} on {len(scores)}")
        if data.PILOT_BAND[0] <= tried[task] <= data.PILOT_BAND[1]:
            chosen = task
            break
    if chosen is None:
        raise SystemExit(f"no task's pilot accuracy is in {data.PILOT_BAND}: {tried}")
    sp = data.splits(data.load_task(chosen))
    doc = {"task": chosen, "pilot_accuracy": tried, "pilot_n": data.PILOT_N, "pilot_seed_label": data.PILOT_SEED_LABEL,
           "split_seed": data.SPLIT_SEED, "splits": {k: [e.id for e in v] for k, v in sp.items()},
           "split_sizes": {k: len(v) for k, v in sp.items()}}
    TASK_FILE.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    return doc


def task_splits() -> tuple[str, dict[str, list[Example]]]:
    doc = json.loads(TASK_FILE.read_text(encoding="utf-8"))
    sp = data.splits(data.load_task(doc["task"]))
    if {k: [e.id for e in v] for k, v in sp.items()} != doc["splits"]:
        raise SystemExit("splits differ from the pilot's record: data or code changed")
    return doc["task"], sp


# ---------------------------------------------------------------- GEPA


def _gepa_adapter(scorer: Scorer):
    from gepa.adapters.default_adapter.default_adapter import DefaultAdapter, EvaluationResult
    from gepa.core.adapter import EvaluationBatch

    by_id: dict[str, Example] = {}
    split_of: dict[str, str] = {}
    reps: dict[tuple, int] = {}
    reps_lock = threading.Lock()

    def evaluator(inst: dict, response: str) -> EvaluationResult:
        ok = data.exact_match(response, inst["answer"]) == 1.0
        fb = ("The response is correct." if ok else
              f"The response is incorrect. The correct answer is '{inst['answer']}'. Exact match after whitespace and"
              " case normalisation is required: reply with the answer alone, in the same format.")
        return EvaluationResult(score=1.0 if ok else 0.0, feedback=fb)

    class BBHAdapter(DefaultAdapter):
        """DefaultAdapter with the instruction and question in one user turn, scored in parallel and logged."""

        def evaluate(self, batch, candidate, capture_traces=False):
            instruction = next(iter(candidate.values()))
            arm, run = getattr(_ctx, "arm", None), getattr(_ctx, "run", 0)
            jobs = [(instruction, by_id[inst["id"]], run) for inst in batch]
            outs: dict[int, str] = {}

            def one(i: int) -> float:
                _ctx.arm, _ctx.run = arm, run
                text = data.prompt(instruction, jobs[i][1].input)
                out, secs, attempts = scorer.ex.complete(text)
                outs[i] = out
                s = data.exact_match(out, jobs[i][1].target)
                cid, case = scorer.remember(instruction), jobs[i][1].id
                with reps_lock:  # GEPA re-evaluates; rep numbers each (candidate, case) call within the run
                    rep = reps[(run, cid, case)] = reps.get((run, cid, case), -1) + 1
                scorer._log(R2_LOGS / "gepa.jsonl").write(
                    arm=arm, run=run, kind="task", split=split_of[case], candidate=cid, prompt_sha=sha12(text),
                    case=case, seed=run, rep=rep, output=out, target=jobs[i][1].target, score=s,
                    secs=round(secs, 2), attempts=attempts)
                return s

            with ThreadPoolExecutor(max_workers=max(1, min(len(jobs), 8))) as pool:
                scores = list(pool.map(one, range(len(jobs))))
            trajectories = None
            if capture_traces:
                trajectories = [{"data": inst, "full_assistant_response": outs[i],
                                 "feedback": evaluator(inst, outs[i]).feedback} for i, inst in enumerate(batch)]
            return EvaluationBatch(outputs=[{"full_assistant_response": outs[i]} for i in range(len(batch))],
                                   scores=scores, trajectories=trajectories, objective_scores=None)

    def as_inst(e: Example, split: str) -> dict:
        by_id[e.id] = e
        split_of[e.id] = split
        return {"input": e.input, "additional_context": {}, "answer": e.target, "id": e.id}

    return BBHAdapter(model=lambda messages: "", evaluator=evaluator), as_inst


def _gepa_dir() -> Path:
    import os

    path = os.environ.get(GEPA_DIR_ENV)
    if not path:
        raise SystemExit(f"set {GEPA_DIR_ENV} to a folder outside the repo for GEPA run state")
    return Path(path)


def _claim_run_dir(run_dir: Path) -> None:
    """GEPA resumes whatever state its run_dir holds, so a run dir is used only by the R2 log folder that made it."""
    owner, me = run_dir / "owner.txt", str(R2_LOGS.resolve())
    if run_dir.exists() and (not owner.is_file() or owner.read_text(encoding="utf-8").strip() != me):
        held = owner.read_text(encoding="utf-8").strip() if owner.is_file() else "unknown"
        raise SystemExit(f"{run_dir} holds GEPA state of another run (logs {held}): move it aside")
    run_dir.mkdir(parents=True, exist_ok=True)
    owner.write_text(me + "\n", encoding="utf-8")


def _label_offsets() -> dict[int, int]:
    """Hook seed offset per run. A resumed ams-gate run's hook counts its seeds from the run seed again, so its labels
    start past the highest label the run already scored (0 for a fresh run): no confirm score is reused."""
    out: dict[int, int] = {}
    for r in read_jsonl(R2_LOGS / "confirm.jsonl"):
        if r.get("arm") == "ams-gate":
            out[r["run"]] = max(out.get(r["run"], 0), r["seed"] - 1_000_000 * r["run"])
    return out


def _patch_ams_gate(scorer: Scorer, confirm: list[Example]):
    """P3's hook on GEPA's accept step: minibatch pre-filter, then the gate on the confirm split at fresh seed labels
    (max_pairs 70, other gate defaults). Confirm scores are cached per (candidate, case, seed label); every verdict is
    logged to results/logs/R2/gate_verdicts.jsonl.

    The gate asks for one score at a time. On the first ask inside a look's block of pairs (the gate's case-major
    schedule, looks at 20, 30, ..., 70 pairs), the whole block is scored for parent and child at once, 8 in flight;
    the gate's own asks then read the cache. A gate stops only at a look, so nothing it did not ask for is scored."""
    from ams_gate.integrations import gepa as hook  # packet P3

    verdict_log = CallLog(R2_LOGS / "gate_verdicts.jsonl")
    index = {e.id: i for i, e in enumerate(confirm)}
    first_look = 20  # gate default min_pairs; later looks every batch=10 pairs

    def block(pos: int) -> range:
        if pos < first_look:
            return range(first_look)
        lo = first_look + (pos - first_look) // 10 * 10
        return range(lo, lo + 10)

    done: set[tuple[str, str, int, int]] = set()  # (parent, child, run, block start) already scored
    first: dict[tuple[str, str, int], int] = {}  # (parent, child, run) -> the gate's first seed
    lock = threading.Lock()
    offset = _label_offsets()

    def label(run: int, seed: int) -> int:
        return confirm_seed(run, seed + offset.get(run, 0))

    def evaluate(candidate: dict[str, str], example: Example, seed: int) -> float:
        run = getattr(_ctx, "run", 0)
        text = next(iter(candidate.values()))
        prev = getattr(_ctx, "prev", None)
        _ctx.prev = (text, example.id, seed)
        if prev is not None and prev[1:] == (example.id, seed) and prev[0] != text:  # the child of a pair
            parent = prev[0]
            with lock:
                s0 = first.setdefault((parent, text, run), seed)
            b = block((seed - s0) * len(confirm) + index[example.id])
            with lock:
                new = (parent, text, run, b.start) not in done
                done.add((parent, text, run, b.start))
            if new:
                jobs = []
                for q in b:
                    e, lab = confirm[q % len(confirm)], label(run, s0 + q // len(confirm))
                    jobs += [(parent, e, lab), (text, e, lab)]
                scorer.score_many(jobs, kind="gate", split="confirm", path=R2_LOGS / "confirm.jsonl", cached=True)
        return scorer.score(text, example, label(run, seed), kind="gate", split="confirm",
                            path=R2_LOGS / "confirm.jsonl", cached=True)

    def on_verdict(text: str, v) -> None:
        arm, run = getattr(_ctx, "arm", None), getattr(_ctx, "run", None)
        verdict_log.write(arm=arm, run=run, label=text, label_offset=offset.get(run or 0, 0), verdict=v.to_dict())
        log(f"R2 {arm} run {run} {text}: {v.summary()}")

    hook.patch(evaluate=evaluate, confirm=confirm, on_verdict=on_verdict, max_pairs=CONFIRM_MAX_PAIRS, mode="sequential")
    return hook


class RunLogger:
    """GEPA logger writing to <run_dir>/run_log.txt. GEPA's own file logger swaps the global sys.stdout, which breaks
    when runs share a process; this one only appends to its file."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.Lock()

    def log(self, message: str) -> None:
        with self._lock, self.path.open("a", encoding="utf-8") as f:
            f.write(f"{message}\n")


def gepa_run(scorer: Scorer, arm: str, run: int) -> dict:
    """One GEPA optimize run; writes results/logs/R2/<arm>-run<run>.json and returns it."""
    from gepa import optimize

    out_path = R2_LOGS / f"{arm}-run{run}.json"
    if out_path.is_file():
        doc = json.loads(out_path.read_text(encoding="utf-8"))
        if doc.get("statement_sha256") != statement_sha256():
            raise SystemExit(f"{out_path} was made under another STATEMENT: move it aside and rerun")
        return doc
    _ctx.arm, _ctx.run = arm, run
    task, sp = task_splits()
    run_dir = _gepa_dir() / f"{arm}-run{run}"
    _claim_run_dir(run_dir)
    adapter, as_inst = _gepa_adapter(scorer)
    result = optimize(
        seed_candidate={"instruction": data.SEED_INSTRUCTION},
        trainset=[as_inst(e, "train") for e in sp["train"]],
        valset=[as_inst(e, "val") for e in sp["val"]],
        adapter=adapter,
        reflection_lm=scorer.reflect,
        max_metric_calls=MAX_METRIC_CALLS,
        use_merge=False,
        seed=run,
        run_dir=str(run_dir),
        logger=RunLogger(run_dir / "run_log.txt"),
        display_progress_bar=False,
    )
    texts = [c["instruction"] for c in result.candidates]
    doc = {
        "arm": arm, "run": run, "task": task, "statement_sha256": statement_sha256(),
        "candidates": [scorer.remember(t) for t in texts],
        "parents": [list(p) for p in result.parents],
        "val_aggregate_scores": list(result.val_aggregate_scores),
        "best_idx": result.best_idx,
        "edits_kept": len(texts) - 1,
        "gepa_metric_calls": result.total_metric_calls,
        "calls": _count_calls(arm, run),  # executor calls logged for this run, by log file
        "gate_verdicts": [r["verdict"]["verdict"] for r in read_jsonl(R2_LOGS / "gate_verdicts.jsonl")
                          if r["arm"] == arm and r["run"] == run],
    }
    out_path.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    log(f"R2 {arm} run {run}: {doc['edits_kept']} edits kept, best {doc['best_idx']}, "
        f"metric calls {doc['gepa_metric_calls']}, executor calls {doc['calls']}")
    return doc


def _count_calls(arm: str, run: int) -> dict:
    out = {}
    for name in ("gepa", "reflection", "confirm"):
        out[name] = sum(1 for r in read_jsonl(R2_LOGS / f"{name}.jsonl") if r.get("arm") == arm and r.get("run") == run)
    return out


def heldout(scorer: Scorer, doc: dict, test: list[Example]) -> dict:
    """GEPA's best minus the seed instruction on test x the run's held-out labels (210 pairs)."""
    best = scorer.candidates[doc["candidates"][doc["best_idx"]]]
    seed_text = data.SEED_INSTRUCTION
    jobs = [(t, e, s) for s in heldout_seeds(doc["run"]) for e in test for t in (seed_text, best)]
    _ctx.arm, _ctx.run = doc["arm"], doc["run"]
    scores = scorer.score_many(jobs, kind="test", split="test", path=R2_LOGS / "test.jsonl", cached=True)
    parent = np.array(scores[0::2])
    child = np.array(scores[1::2])
    return {"gain": float((child - parent).mean()), "best_score": float(child.mean()), "seed_score": float(parent.mean()),
            "pairs": int(child.size)}


def r2_arm(scorer: Scorer, arm: str, runs: Sequence[int]) -> list[dict]:
    """GEPA runs of one arm, concurrently, then held-out scoring of each R2 run (not of naive runs 4 to 6)."""
    _, sp = task_splits()
    watch = QuotaWatch(CallLog(R2_LOGS / "quota.jsonl")).start(scorer.ex)
    hook = _patch_ams_gate(scorer, sp["confirm"]) if arm == "ams-gate" else None
    try:
        def one(run: int) -> dict:
            doc = gepa_run(scorer, arm, run)
            if "heldout" not in doc and run in R2_RUNS:
                doc["heldout"] = heldout(scorer, doc, sp["test"])
                (R2_LOGS / f"{arm}-run{run}.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
            return doc

        with ThreadPoolExecutor(max_workers=len(runs)) as pool:
            docs = list(pool.map(one, runs))
    finally:
        if hook is not None:
            hook.unpatch()
        watch.stop()
    log(f"R2 {arm}: {scorer.ex.calls} calls, {scorer.ex.throughput():.1f} calls/min")
    return docs


# ---------------------------------------------------------------- R1 re-score


def accepted(runs: Sequence[int]) -> list[tuple[int, int, str, str]]:
    """(run, index, child sha, parent sha) for every candidate GEPA accepted in the naive runs, acceptance order."""
    out = []
    for run in runs:
        path = R2_LOGS / f"naive-run{run}.json"
        if not path.is_file():
            continue
        doc = json.loads(path.read_text(encoding="utf-8"))
        for i in range(1, len(doc["candidates"])):
            parent = doc["parents"][i][0]
            out.append((run, i, doc["candidates"][i], doc["candidates"][parent]))
    return out


def rescore_one(scorer: Scorer, run: int, child: str, parent: str,
                test: list[Example]) -> list[tuple[str, int, float, float]]:
    """(case, seed, parent score, child score) over test x the run's held-out labels, seed-major (the gate's live
    schedule)."""
    order = [(s, e) for s in heldout_seeds(run) for e in test]
    jobs = [(scorer.candidates[c], e, s) for s, e in order for c in (parent, child)]
    scores = scorer.score_many(jobs, kind="rescore", split="test", path=R1_LOGS / "rescore.jsonl", cached=True)
    return [(e.id, s, scores[2 * i], scores[2 * i + 1]) for i, (s, e) in enumerate(order)]


def rescore(scorer: Scorer, runs: Sequence[int], *, limit: int | None = None, floor: Any = None) -> list[dict]:
    """Score accepted naive candidates against their parents in acceptance order; one json line per candidate in
    rescore_pairs.jsonl. `floor.stop(low)` (bench.r1r2.floors.RescoreFloor) is asked before each candidate."""
    _, sp = task_splits()
    out_path = R1_LOGS / "rescore_pairs.jsonl"
    done = {(r["run"], r["index"]) for r in read_jsonl(out_path)}
    todo = [a for a in accepted(runs) if (a[0], a[1]) not in done]
    if limit is not None:
        todo = todo[: max(0, limit - len(done))]
    watch = QuotaWatch(CallLog(R1_LOGS / "quota.jsonl")).start(scorer.ex)
    writer = CallLog(out_path)
    try:
        _ctx.arm = "rescore"
        for run, i, child, parent in todo:
            if floor is not None and floor.stop(watch.low):
                break
            _ctx.run = run
            pairs = rescore_one(scorer, run, child, parent, sp["test"])
            writer.write(run=run, index=i, child=child, parent=parent,
                         pairs=[[c, s, p, ch] for c, s, p, ch in pairs])
            if floor is not None:
                floor.done += 1
            log(f"R1 re-score run {run} candidate {i}: gain {np.mean([ch - p for _, _, p, ch in pairs]):+.3f}")
    finally:
        watch.stop()
    return read_jsonl(out_path)
