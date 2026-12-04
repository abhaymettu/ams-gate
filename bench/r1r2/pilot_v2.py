"""R2-v2b task pilots (STATEMENT R2-v2b): walk the 27 BBH tasks in the pre-registered order and keep the first 3
whose 30-example pilot accuracy at seed label 0 lies in [0.30, 0.70] for that model.

    python -m bench.r1r2 pilot-v2                                     # Haiku 5.5; reuses R1's six from v0.1.0
    python -m bench.r1r2 pilot-v2 --model local --url http://HOST:PORT --gguf-sha256 HEX

Same prompt and seed instruction as R1. Haiku reuses `results/logs/R1/pilot.jsonl` for R1's six tasks; every other
task, and every task of the local model, is piloted and logged to `results/logs/R2v2/pilot.jsonl` (one line per call,
R1's fields plus `model`). A rerun resumes: a task with 30 logged calls for the model is not called again. The task
table goes to `results/logs/R2v2/pilot_tasks.json`. Quota floor as v0.1.0: no Haiku call when a Claude account shows
under 15% of its week left.
"""

from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from ams_gate import parity
from bench.common import RESULTS, ROOT
from bench.r1r2 import data
from bench.r1r2.executor import CallLog, LocalExecutor, quota_left, read_jsonl, sha12

OTHER_TASKS = (
    "boolean_expressions", "causal_judgement", "disambiguation_qa", "formal_fallacies", "geometric_shapes",
    "hyperbaton", "logical_deduction_five_objects", "logical_deduction_three_objects", "movie_recommendation",
    "multistep_arithmetic_two", "navigate", "object_counting", "penguins_in_a_table",
    "reasoning_about_colored_objects", "ruin_names", "salient_translation_error_detection", "snarks",
    "sports_understanding", "tracking_shuffled_objects_five_objects", "tracking_shuffled_objects_three_objects",
    "web_of_lies",
)
TASK_ORDER = (*data.TASKS, *OTHER_TASKS)
NEED = 3
HAIKU = "claude-haiku-5-5"
R1_PILOT = RESULTS / "logs" / "R1" / "pilot.jsonl"
LOG_DIR = RESULTS / "logs" / "R2v2"


def accuracy(rows: list[dict], task: str, model: str | None = None) -> list[float]:
    """Scores of the pilot calls for one task (and model, when the log records one), in log order."""
    return [r["score"] for r in rows if r.get("kind") == "pilot" and r["case"].split("/")[0] == task
            and (model is None or r.get("model") == model)]


def qualifies(acc: float) -> bool:
    return data.PILOT_BAND[0] <= acc <= data.PILOT_BAND[1]


def pilot_v2(executor: Any, model: str, *, log_dir: Path = LOG_DIR, reuse_r1: bool | None = None,
             need: int = NEED, extra: dict | None = None) -> dict:
    """Walk TASK_ORDER until `need` tasks qualify. `executor.complete(text)` (Haiku) or `complete(text, seed)`
    (local) returns (output, seconds, attempts)."""
    reuse_r1 = model == HAIKU if reuse_r1 is None else reuse_r1
    log_path = log_dir / "pilot.jsonl"
    log = CallLog(log_path)
    tree = parity.code_tree(ROOT)
    log.write(kind="code", model=model, code_tree=tree, dirty=bool(parity.dirty_paths(ROOT)), **(extra or {}))
    r1_rows = read_jsonl(R1_PILOT) if reuse_r1 else []
    table: list[dict] = []
    chosen: list[str] = []
    for task in TASK_ORDER:
        if len(chosen) >= need:
            break
        if reuse_r1 and task in data.TASKS:
            scores, source = accuracy(r1_rows, task), "results/logs/R1/pilot.jsonl"
        else:
            scores = accuracy(read_jsonl(log_path), task, model)
            if len(scores) < data.PILOT_N:
                scores = run_task(executor, model, task, log)
            source = "results/logs/R2v2/pilot.jsonl"
        if len(scores) != data.PILOT_N:
            raise RuntimeError(f"{task}: {len(scores)} pilot scores, expected {data.PILOT_N}")
        acc = sum(scores) / len(scores)
        ok = qualifies(acc)
        table.append({"task": task, "accuracy": acc, "n": len(scores), "qualifies": ok, "source": source})
        if ok:
            chosen.append(task)
        print(f"pilot-v2 {model} {task}: accuracy {acc:.3f} on {len(scores)}{' qualifies' if ok else ''}",
              file=sys.stderr, flush=True)
    doc = {"model": model, "band": list(data.PILOT_BAND), "pilot_n": data.PILOT_N,
           "pilot_seed_label": data.PILOT_SEED_LABEL, "instruction": data.SEED_INSTRUCTION, "order": list(TASK_ORDER),
           "need": need, "tasks": chosen, "table": table, "code_tree": tree, **(extra or {})}
    out = log_dir / "pilot_tasks.json"
    prior = json.loads(out.read_text(encoding="utf-8")) if out.is_file() else {}
    prior[model] = doc
    out.write_text(json.dumps(prior, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return doc


def run_task(executor: Any, model: str, task: str, log: CallLog) -> list[float]:
    examples = data.pilot_examples(data.load_task(task))
    cid = sha12(data.SEED_INSTRUCTION)

    def one(ex: data.Example) -> float:
        text = data.prompt(data.SEED_INSTRUCTION, ex.input)
        if isinstance(executor, LocalExecutor):
            out, secs, attempts = executor.complete(text, data.PILOT_SEED_LABEL)
        else:
            out, secs, attempts = executor.complete(text)
        s = data.exact_match(out, ex.target)
        log.write(arm="pilot", run=None, kind="pilot", split="pilot", model=model, candidate=cid,
                  prompt_sha=sha12(text), case=ex.id, seed=data.PILOT_SEED_LABEL, output=out, target=ex.target,
                  score=s, secs=round(secs, 2), attempts=attempts)
        return s

    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(one, examples))


def main(args: Any) -> int:
    if args.model == "haiku":
        left = quota_left()  # recorded only: STATEMENT Common cuts R2-v2 run counts under the floor, never pilots
        from bench.r1r2.executor import Executor

        ex: Any = Executor()
        doc = pilot_v2(ex, HAIKU, extra={"quota_at_start": left})
    else:
        if not args.url:
            print("pilot-v2: --model local needs --url", file=sys.stderr)
            return 2
        ex = LocalExecutor(args.url, gguf=Path(args.gguf) if args.gguf else None, gguf_sha256=args.gguf_sha256)
        doc = pilot_v2(ex, args.name or "local", extra={"gguf_sha256": ex.gguf_sha256, "url": args.url,
                                                        "temperature": LocalExecutor.TEMPERATURE})
    print(json.dumps({"model": doc["model"], "tasks": doc["tasks"], "calls": ex.calls,
                      "calls_per_min": round(ex.throughput(), 2)}))
    return 0
