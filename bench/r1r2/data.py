"""BIG-Bench Hard loader, exact-match scoring and the pre-registered splits (STATEMENT R1)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np

TASKS = (
    "logical_deduction_seven_objects",
    "tracking_shuffled_objects_seven_objects",
    "temporal_sequences",
    "date_understanding",
    "word_sorting",
    "dyck_languages",
)
SEED_INSTRUCTION = "Answer the question. Reply with only the final answer."
PILOT_N = 30
PILOT_SEED_LABEL = 0
PILOT_BAND = (0.30, 0.70)
SPLIT_SEED = 20261202
SPLIT_SIZES = (("train", 50), ("val", 30), ("confirm", 70), ("test", 70))
BBH_ENV = "AMS_GATE_BBH_DIR"  # the `bbh/` folder of a clone of suzgunmirac/BIG-Bench-Hard


@dataclass(frozen=True)
class Example:
    id: str  # "<task>/<index in the task file>"
    input: str
    target: str


def bbh_dir() -> Path:
    path = os.environ.get(BBH_ENV)
    if not path:
        raise SystemExit(f"set {BBH_ENV} to the bbh/ folder of a BIG-Bench-Hard clone")
    return Path(path)


def load_task(task: str, root: Path | None = None) -> list[Example]:
    doc = json.loads(((root or bbh_dir()) / f"{task}.json").read_text(encoding="utf-8"))
    return [Example(f"{task}/{i}", ex["input"], ex["target"]) for i, ex in enumerate(doc["examples"])]


def normalise(text: str) -> str:
    return " ".join(text.split()).lower()


def exact_match(output: str, target: str) -> float:
    return 1.0 if normalise(output) == normalise(target) else 0.0


def prompt(instruction: str, question: str) -> str:
    """One user turn: the candidate instruction, a blank line, the question."""
    return f"{instruction}\n\n{question}"


def pilot_examples(examples: list[Example]) -> list[Example]:
    """The first PILOT_N examples in file order."""
    return examples[:PILOT_N]


def splits(examples: list[Example]) -> dict[str, list[Example]]:
    """Pilot examples removed; the rest shuffled with SPLIT_SEED (numpy permutation) and cut in STATEMENT order.
    A split gets fewer examples only when the task runs out."""
    rest = examples[PILOT_N:]
    order = np.random.default_rng(SPLIT_SEED).permutation(len(rest))
    shuffled = [rest[i] for i in order]
    out: dict[str, list[Example]] = {}
    at = 0
    for name, size in SPLIT_SIZES:
        out[name] = shuffled[at : at + size]
        at += size
    return out
