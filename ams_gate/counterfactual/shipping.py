"""Shipping-fee domain (STATEMENT CF2b): seeded tasks with a hidden surcharge rule over six boolean order facts, 8
visible orders on which the hidden rule and a planted rival agree, and the proposer prompt. Replies are read by
`checkout.parse_reply(text, facts=FACTS)` and run by `checkout.run_applies(code, ALL_CASES)`."""

from __future__ import annotations

import itertools
from dataclasses import dataclass

import numpy as np

from ams_gate.counterfactual.probe import expr_fn

FACTS: tuple[str, ...] = ("express", "weight_over", "remote", "member", "fragile", "bulk")
ALL_CASES: tuple[dict, ...] = tuple(dict(zip(FACTS, bits)) for bits in itertools.product((False, True), repeat=6))
RULES: tuple[str, ...] = tuple(f"{a} {op} {b}" for a, b in itertools.combinations(FACTS, 2) for op in ("and", "or"))
N_VISIBLE = 8
TASK_SEEDS = tuple(range(100, 140))


def truth(rule: str) -> tuple[bool, ...]:
    f = expr_fn(rule)
    return tuple(f(c) for c in ALL_CASES)


@dataclass(frozen=True)
class Task:
    task_id: str
    seed: int
    hidden: str  # the oracle rule, never shown to the proposer
    planted_rival: str  # a different rule that fits every visible order
    visible: tuple[int, ...]  # indices into ALL_CASES

    def examples(self) -> list[tuple[dict, bool]]:
        h = truth(self.hidden)
        return [(ALL_CASES[i], h[i]) for i in self.visible]


def make_task(seed: int) -> Task:
    """Hidden rule: a conjunction or disjunction of two facts. Visible: 8 distinct orders on which the hidden rule and
    a planted rival agree, at least 2 with the surcharge and 2 without, so the visible orders cannot pick between
    them."""
    rng = np.random.default_rng(seed)
    hidden = RULES[int(rng.integers(len(RULES)))]
    h = truth(hidden)
    rivals = []
    for r in RULES:
        rt = truth(r)
        agree = [i for i in range(len(ALL_CASES)) if rt[i] == h[i]]
        if r != hidden and sum(h[i] for i in agree) >= 2 and sum(not h[i] for i in agree) >= 2:
            rivals.append((r, agree))
    rival, agree = rivals[int(rng.integers(len(rivals)))]
    for _ in range(10_000):
        vis = sorted(int(i) for i in rng.choice(agree, size=N_VISIBLE, replace=False))
        if 2 <= sum(h[i] for i in vis) <= N_VISIBLE - 2:
            return Task(f"shipping-{seed}", seed, hidden, rival, tuple(vis))
    raise RuntimeError(f"seed {seed}: no balanced visible set")  # unreachable for this rule space


def prompt(task: Task) -> str:
    lines = []
    for k, (case, label) in enumerate(task.examples(), 1):
        facts = ", ".join(f"{f}={case[f]}" for f in FACTS)
        lines.append(f"{k}. {facts} -> surcharge: {'yes' if label else 'no'}")
    return (
        "You are fixing the surcharge step of a shipping-fee service. An order has six boolean facts: "
        + ", ".join(FACTS)
        + ". A fixed rule decides whether the shipping surcharge applies. These orders were observed:\n\n"
        + "\n".join(lines)
        + "\n\nWrite a Python function `def applies(order) -> bool` (order is a dict from each fact name to a bool)"
        " implementing the rule you infer. Then state your rule, and the strongest rival rule: a different rule that"
        " also fits every observed order but disagrees with yours on some order not shown. Write each as a Python"
        " boolean expression over the bare fact names, for example `express and not member`.\n\n"
        "Reply in exactly this format and nothing else:\n"
        "```python\ndef applies(order):\n    ...\n```\nRULE: <expression>\nRIVAL: <expression>\n"
    )
