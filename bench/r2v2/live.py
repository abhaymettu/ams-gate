"""R2-v2b live: GEPA 0.1.4 naive vs the v0.2 hook, per (model, task, arm, run seed), resumable per unit.

Unit dir results/logs/R2v2/<model>/<task>/<arm>-run<r>/: calls.jsonl (every executor call: kind gepa | reflection |
confirm | test | classify, candidate sha12, case, seed label, output, score), verdicts.jsonl (v0.2: each gate's
verdict, its schedule with the known cached parent scores at gate start, and the rows it used, in order, for
`replay.replay_units`), unit.json (written last; a unit with unit.json never reruns). A unit dir without unit.json
is a crashed attempt: it is renamed `<dir>.partial-<n>` and the unit restarts.

The v0.2 arm is `ams_gate.integrations.gepa.AmsGateAcceptance` (max_pairs 70, outcome declared binary by this
adapter, cache on in the unit's own state dir), with the zero-config history plan `planner.frozen_plan` fitted from
the run's earlier parents (cold until then: futility off). Held-out: best minus the seed instruction on 70 test cases
x labels 100r + 1..3; kept edits classified against their parents on test x labels 100r + 4..6 (case-clustered SE).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from ams_gate.auto import cache as cache_mod
from ams_gate.auto import planner
from ams_gate.integrations import auto_extras
from ams_gate.integrations.gepa import AmsGateAcceptance
from ams_gate.stats.core import clustered_se
from bench import common
from bench.r1r2 import data
from bench.r1r2.executor import CallLog, read_jsonl, sha12

LOG_ROOT = common.RESULTS / "logs" / "R2v2"
ARMS = ("naive", "v0.2")
RUNS = (1, 2, 3)
MAX_METRIC_CALLS = 300
MAX_PAIRS = 70
GEPA_DIR_ENV = "AMS_GATE_GEPA_DIR"
_ctx = threading.local()


def _many_unique(u: Any, jobs: list[tuple[Any, Any, int]], kind: str) -> list[float]:
    """Score each distinct (text, example, seed) job once and map back: a pair whose two texts are equal (best ==
    seed instruction, or an edit equal to its parent) shares one call, so its difference is exactly 0."""
    keys: dict[tuple[str, str, int], int] = {}
    uniq: list[tuple[Any, Any, int]] = []
    idx = []
    for t, e, sd in jobs:
        k = (t, getattr(e, "id", repr(e)), sd)
        if k not in keys:
            keys[k] = len(uniq)
            uniq.append((t, e, sd))
        idx.append(keys[k])
    sc = u.many(uniq, kind)
    return [sc[i] for i in idx]


def unit_dir(log_root: Path, model: str, task: str, arm: str, run: int) -> Path:
    return log_root / model / task / f"{arm}-run{run}"


class Unit:
    """One GEPA run's scorer: executor calls, logged, with test/classify scores cached per (cand, case, seed)."""

    def __init__(self, ex: Any, d: Path, local: bool):
        self.ex, self.d, self.local = ex, d, local
        self.log = CallLog(d / "calls.jsonl")
        self.texts: dict[str, str] = {}
        self.cache: dict[tuple[str, str, int], float] = {}
        self.lock = threading.Lock()

    def call(self, text: str, seed: int) -> tuple[str, float, int]:
        return self.ex.complete(text, seed % (2 ** 31)) if self.local else self.ex.complete(text)

    def score(self, instruction: str, ex: data.Example, seed: int, kind: str, cached: bool = False) -> float:
        cid = sha12(instruction)
        self.texts[cid] = instruction
        key = (cid, ex.id, seed)
        if cached and key in self.cache:
            return self.cache[key]
        text = data.prompt(instruction, ex.input)
        out, secs, attempts = self.call(text, seed)
        s = data.exact_match(out, ex.target)
        self.log.write(kind=kind, candidate=cid, case=ex.id, seed=seed, output=out, target=ex.target, score=s,
                       secs=round(secs, 2), attempts=attempts)
        with self.lock:
            self.cache[key] = s
        return s

    def many(self, jobs: list[tuple[str, data.Example, int]], kind: str, cached: bool = True) -> list[float]:
        with ThreadPoolExecutor(max_workers=max(1, min(8, len(jobs)))) as pool:
            return list(pool.map(lambda j: self.score(*j, kind=kind, cached=cached), jobs))

    def reflect(self, prompt: Any) -> str:
        text = prompt if isinstance(prompt, str) else "\n\n".join(str(m.get("content", "")) for m in prompt)
        out, secs, attempts = self.call(text, 0)
        self.log.write(kind="reflection", candidate=None, case=None, seed=None, prompt_sha=sha12(text), output=out,
                       score=None, secs=round(secs, 2), attempts=attempts)
        return out


def adapter(u: Unit, run: int, by_id: dict[str, data.Example]):
    from gepa.adapters.default_adapter.default_adapter import DefaultAdapter, EvaluationResult
    from gepa.core.adapter import EvaluationBatch

    def evaluator(inst: dict, response: str) -> EvaluationResult:
        ok = data.exact_match(response, inst["answer"]) == 1.0
        fb = ("The response is correct." if ok else
              f"The response is incorrect. The correct answer is '{inst['answer']}'. Exact match after whitespace and"
              " case normalisation is required: reply with the answer alone, in the same format.")
        return EvaluationResult(score=1.0 if ok else 0.0, feedback=fb)

    class BBH(DefaultAdapter):
        def evaluate(self, batch, candidate, capture_traces=False):
            instruction = next(iter(candidate.values()))
            outs: dict[int, str] = {}

            def one(i: int) -> float:
                e = by_id[batch[i]["id"]]
                text = data.prompt(instruction, e.input)
                out, secs, attempts = u.call(text, run)
                outs[i] = out
                s = data.exact_match(out, e.target)
                u.log.write(kind="gepa", candidate=sha12(instruction), case=e.id, seed=run, output=out,
                            target=e.target, score=s, secs=round(secs, 2), attempts=attempts)
                return s

            with ThreadPoolExecutor(max_workers=max(1, min(8, len(batch)))) as pool:
                scores = list(pool.map(one, range(len(batch))))
            traj = None
            if capture_traces:
                traj = [{"data": inst, "full_assistant_response": outs[i],
                         "feedback": evaluator(inst, outs[i]).feedback} for i, inst in enumerate(batch)]
            return EvaluationBatch(outputs=[{"full_assistant_response": outs[i]} for i in range(len(batch))],
                                   scores=scores, trajectories=traj, objective_scores=None)

    return BBH(model=lambda messages: "", evaluator=evaluator)


class UnitLogger:
    """GEPA's log lines for one unit, appended to <run_dir>/run_log.txt. GEPA's own `Logger` swaps the process-wide
    sys.stdout and sys.stderr for file tees and closes them when its run ends, so units running in parallel threads
    write into each other's closed files (the 2026-12-03 14:33 crash). This logger never touches sys.stdout."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def log(self, message: Any = "", *args: Any, **kw: Any) -> None:
        text = " ".join(str(x) for x in (message, *args))
        with self._lock, open(self.path, "a", encoding="utf-8") as f:
            f.write(text + "\n")


class LoggedAcceptance(AmsGateAcceptance):
    """The v0.2 hook, plus the zero-config history plan per parent and a replay record per gate."""

    def __init__(self, evaluate: Any, confirm: list, *, seed: int, root: Path, vlog: CallLog, **kw: Any):
        super().__init__(evaluate, confirm, seed=seed, cache_root=str(root), state_dir=str(root),
                         outcome="binary", max_pairs=MAX_PAIRS, on_verdict=lambda label, v: None, **kw)
        self.root, self.vlog = root, vlog

    def _eval_id(self, pid: str) -> str:
        """The same eval identity the hook's gate uses (confirm-split content included, DESIGN-V02 6)."""
        named = {"eval_id": self.gate_kwargs["eval_id"]} if self.gate_kwargs.get("eval_id") else {}
        eid = auto_extras(named, parent_id=pid, eval_fn=self.evaluate, stream_seed=0,
                          eval_tag=self._confirm_tag).get("eval_id")
        if eid is None:
            raise ValueError("the live logger needs an eval identity: pass eval_id= for a closure eval (I7 c)")
        return eid

    def should_accept(self, proposal: Any, state: Any) -> bool:
        if not self.inner.should_accept(proposal, state):
            return super().should_accept(proposal, state)
        parent = state.program_candidates[proposal.parent_program_ids[0]]
        pid = "gepa:" + hashlib.sha256(json.dumps(parent, sort_keys=True, default=str).encode()).hexdigest()[:16]
        cases = [f"confirm:{i}" for i in range(len(self.confirm))]
        self.gate_kwargs["plan"] = planner.frozen_plan(str(self.root), pid, "EXACT", max_pairs=MAX_PAIRS,
                                                       pool=len(cases))
        eval_id = self._eval_id(pid)
        stream = cache_mod.ParentStream(pid, cases, cache_mod.eval_config_sha(eval_id, cases), self.root)
        full = [(*stream.row(j), stream.cached(j)) for j in stream.eligible(set(), set())]
        _ctx.rows = []
        ok = super().should_accept(proposal, state)
        v = self.verdicts[-1]
        # the gate's schedule: its type-sniff row (live parent, never cached) opens it, then the stream's rows over
        # the other cases (DESIGN-V02 4.1, 6)
        if _ctx.rows and v.cached_parent_calls is not None and v.route == "EXACT":
            c0, s0 = _ctx.rows[0][1], _ctx.rows[0][2]
            full = [(c0, s0, None)] + [x for x in full if x[0] != c0]
        sched = full[:MAX_PAIRS]
        rows, pend = [], {}
        for role, case, seed, s in _ctx.rows:  # parent then child per uncached row; child only on a cached row
            if role == "parent":
                pend[(case, seed)] = s
            else:
                p = pend.pop((case, seed), None)
                known = next((k for c, sd, k in sched if (c, sd) == (case, seed)), None)
                rows.append([case, seed, p if p is not None else known, s])
        self.vlog.write(parent=pid, verdict=json.loads(json.dumps(v.to_dict(), default=lambda x: None)),
                        schedule=[list(x) for x in sched], rows=rows)
        return ok


def run_unit(ex: Any, *, local: bool, model: str, task: str, arm: str, run: int, log_root: Path,
             max_metric_calls: int = MAX_METRIC_CALLS, test_limit: int | None = None) -> dict:
    from gepa import optimize

    d = unit_dir(log_root, model, task, arm, run)
    if (d / "unit.json").is_file():
        return json.loads((d / "unit.json").read_text(encoding="utf-8"))
    if d.exists():
        k = 1
        while d.with_name(f"{d.name}.partial-{k}").exists():
            k += 1
        d.rename(d.with_name(f"{d.name}.partial-{k}"))
    d.mkdir(parents=True)
    u = Unit(ex, d, local)
    sp = data.splits(data.load_task(task))
    by_id = {e.id: e for s in sp.values() for e in s}
    gepa_root = os.environ.get(GEPA_DIR_ENV)
    if not gepa_root:
        raise SystemExit(f"set {GEPA_DIR_ENV} to a folder outside the repo for GEPA run state")
    run_dir = Path(gepa_root) / "R2v2" / model / task / f"{arm}-run{run}"
    if run_dir.exists():
        shutil.rmtree(run_dir)  # GEPA resumes whatever state a run_dir holds; a restarted unit starts clean
    run_dir.mkdir(parents=True)
    crit = None
    if arm == "v0.2":
        def evaluate(candidate: dict, example: data.Example, seed: int) -> float:
            s = u.score(next(iter(candidate.values())), example, int(seed), kind="confirm")
            # identity, not equality: a child whose text equals its parent's is still the child object
            role = "child" if getattr(_ctx, "child", None) is candidate else "parent"
            _ctx.rows.append((role, f"confirm:{sp['confirm'].index(example)}", int(seed), s))
            return s

        crit = LoggedAcceptance(evaluate, sp["confirm"], seed=run, root=d / "ams-gate",
                                vlog=CallLog(d / "verdicts.jsonl"))
        orig = crit.should_accept

        def tagged(proposal: Any, state: Any) -> bool:
            _ctx.child = proposal.candidate
            return orig(proposal, state)

        crit.should_accept = tagged  # type: ignore[method-assign]
    as_inst = [{"input": e.input, "additional_context": {}, "answer": e.target, "id": e.id} for e in sp["train"]]
    val = [{"input": e.input, "additional_context": {}, "answer": e.target, "id": e.id} for e in sp["val"]]
    t0 = time.time()
    kw: dict[str, Any] = {"acceptance_criterion": crit} if crit is not None else {}
    res = optimize(seed_candidate={"instruction": data.SEED_INSTRUCTION}, trainset=as_inst, valset=val,
                   adapter=adapter(u, run, by_id), reflection_lm=u.reflect, max_metric_calls=max_metric_calls,
                   use_merge=False, seed=run, run_dir=str(run_dir), display_progress_bar=False,
                   logger=UnitLogger(run_dir / "run_log.txt"), **kw)
    texts = [c["instruction"] for c in res.candidates]
    test = sp["test"][:test_limit] if test_limit else sp["test"]
    best = texts[res.best_idx]
    jobs = [(t, e, 100 * run + k) for k in (1, 2, 3) for e in test for t in (data.SEED_INSTRUCTION, best)]
    sc = _many_unique(u, jobs, "test")
    gain = float(np.mean(np.array(sc[1::2]) - np.array(sc[0::2])))
    classes = []
    for i in range(1, len(texts)):
        parent = texts[res.parents[i][0]]
        jobs = [(t, e, 100 * run + k) for k in (4, 5, 6) for e in test for t in (parent, texts[i])]
        s = _many_unique(u, jobs, "classify")
        dd = np.array(s[1::2]) - np.array(s[0::2])
        case_idx = np.array([j % len(test) for j in range(dd.size)])
        g, se = float(dd.mean()), clustered_se(dd, case_idx)
        classes.append({"edit": i, "gain": g, "se": se,
                        "class": "replicate" if g >= se > 0 else ("worse" if g <= -se and se > 0 else "noise")})
    calls = read_jsonl(d / "calls.jsonl")
    verdicts = read_jsonl(d / "verdicts.jsonl")
    doc = {"model": model, "task": task, "arm": arm, "run": run, "heldout_gain": gain, "edits_kept": len(texts) - 1,
           "gepa_metric_calls": res.total_metric_calls, "executor_calls": len(calls),
           "gate_calls": sum(v["verdict"].get("calls") or 0 for v in verdicts),
           "cached_parent_calls": sum(v["verdict"].get("cached_parent_calls") or 0 for v in verdicts),
           "verdicts": [v["verdict"]["verdict"] for v in verdicts], "classes": classes,
           "candidates": [sha12(t) for t in texts], "parents": [list(p) for p in res.parents],
           "wall_s": round(time.time() - t0, 1), "max_metric_calls": max_metric_calls, "test_cases": len(test),
           "statement_sha256": common.statement_sha256()}
    (d / "unit.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    return doc


def _r2_checks(got: dict, cells: list, metrics: dict[str, dict]) -> dict[str, bool]:
    checks: dict[str, bool] = {}
    dyck = got.get(("claude-haiku-5-5", "dyck_languages", "v0.2"))
    if dyck and len(dyck) >= 3:
        mc = float(np.mean([u["gate_calls"] for u in dyck.values()]))
        checks["R2-P1"] = mc <= 0.60 * 1353.3
    diffs = [got[(m, t, "v0.2")][r]["heldout_gain"] - got[(m, t, "naive")][r]["heldout_gain"]
             for m, t in cells if (m, t, "v0.2") in got and (m, t, "naive") in got
             for r in got[(m, t, "v0.2")] if r in got[(m, t, "naive")]]
    if len(diffs) >= 2:
        from ams_gate.stats.core import t_ppf

        x = np.array(diffs)
        lb = float(x.mean() - t_ppf(0.95, x.size - 1) * x.std(ddof=1) / math.sqrt(x.size))
        metrics["P2.heldout_gain_v02_minus_naive"] = common.metric(float(x.mean()), lb, None, x.size)
        checks["R2-P2"] = lb > -0.03
    return checks


def summarize(units: list[dict]) -> tuple[dict[str, dict], dict[str, bool], dict]:
    """Per (model, task, arm) metrics, R2-P1 and R2-P2."""
    from bench.n0 import mean_metric

    metrics: dict[str, dict] = {}
    cells = sorted({(u["model"], u["task"]) for u in units})
    got = {}
    for model, task in cells:
        for arm in ARMS:
            us = sorted((u for u in units if (u["model"], u["task"], u["arm"]) == (model, task, arm)),
                        key=lambda u: u["run"])
            if not us:
                continue
            got[(model, task, arm)] = {u["run"]: u for u in us}
            key = f"{model}.{task}.{arm}"
            for f in ("heldout_gain", "edits_kept", "gepa_metric_calls", "gate_calls", "cached_parent_calls"):
                metrics[f"{key}.{f}"] = mean_metric(np.array([u[f] for u in us], dtype=float))
            cl = [c["class"] for u in us for c in u["classes"]]
            if cl:  # a cell that kept no edit has no classified edits: no rate (results hold finite numbers only)
                metrics[f"{key}.replicate_share"] = common.rate_metric(cl.count("replicate"), len(cl))
            vs = [v for u in us for v in u["verdicts"]]
            for name in ("ACCEPT", "REJECT", "FUTILE", "NOISE"):
                if vs:
                    metrics[f"{key}.verdict_{name.lower()}"] = common.rate_metric(vs.count(name), len(vs))
            gc = sum(u["gate_calls"] for u in us)
            if arm == "v0.2" and gc:
                cached = sum(u["cached_parent_calls"] for u in us)  # share of all gate calls: cached / (made + cached)
                metrics[f"{key}.cache_share"] = common.metric(cached / (gc + cached), n=len(us))
    checks = _r2_checks(got, cells, metrics)
    n_runs = {f"{m}.{t}.{a}": len(v) for (m, t, a), v in got.items()}
    return metrics, checks, n_runs
