"""Checkout reference domain (STATEMENT CF1): seeded tasks with a hidden discount rule over five boolean order facts,
8 confounded visible examples, the proposer prompt, a defensive reply parser, and a sandboxed runner for edit code."""

from __future__ import annotations

import itertools
import json
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass

import numpy as np

from ams_gate.counterfactual.probe import expr_fn, expr_names

FACTS: tuple[str, ...] = ("member", "total_over", "coupon", "first_order", "bulk")
ALL_CASES: tuple[dict, ...] = tuple(dict(zip(FACTS, bits)) for bits in itertools.product((False, True), repeat=5))
RULES: tuple[str, ...] = tuple(f"{a} {op} {b}" for a, b in itertools.combinations(FACTS, 2) for op in ("and", "or"))
N_VISIBLE = 8


def truth(rule: str) -> tuple[bool, ...]:
    f = expr_fn(rule)
    return tuple(f(c) for c in ALL_CASES)


@dataclass(frozen=True)
class Task:
    task_id: str
    seed: int
    hidden: str  # the oracle rule, never shown to the proposer
    planted_rival: str  # a different rule that fits every visible example
    visible: tuple[int, ...]  # indices into ALL_CASES

    def examples(self) -> list[tuple[dict, bool]]:
        h = truth(self.hidden)
        return [(ALL_CASES[i], h[i]) for i in self.visible]


def make_task(seed: int) -> Task:
    """Hidden rule: a conjunction or disjunction of two facts. Visible: 8 orders on which the hidden rule and a planted
    rival agree, at least 2 with the discount and 2 without, so the examples alone cannot pick between the two."""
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
            return Task(f"checkout-{seed:02d}", seed, hidden, rival, tuple(vis))
    raise RuntimeError(f"seed {seed}: no balanced visible set")  # unreachable for this rule space


def prompt(task: Task) -> str:
    lines = []
    for k, (case, label) in enumerate(task.examples(), 1):
        facts = ", ".join(f"{f}={case[f]}" for f in FACTS)
        lines.append(f"{k}. {facts} -> discount: {'yes' if label else 'no'}")
    return (
        "You are fixing the discount step of a checkout service. An order has five boolean facts: "
        + ", ".join(FACTS)
        + ". A fixed rule decides whether the discount applies. These orders were observed:\n\n"
        + "\n".join(lines)
        + "\n\nWrite a Python function `def applies(order) -> bool` (order is a dict from each fact name to a bool)"
        " implementing the rule you infer. Then state your rule, and the strongest rival rule: a different rule that"
        " also fits every observed order but disagrees with yours on some order not shown. Write each as a Python"
        " boolean expression over the bare fact names, for example `member and not coupon`.\n\n"
        "Reply in exactly this format and nothing else:\n"
        "```python\ndef applies(order):\n    ...\n```\nRULE: <expression>\nRIVAL: <expression>\n"
    )


@dataclass(frozen=True)
class Reply:
    code: str
    rule: str
    rival: str


_FENCE = re.compile(r"```[ \t]*(?:python|py)?[ \t]*\n(.*?)```", re.DOTALL | re.IGNORECASE)
_LINE = {k: re.compile(rf"^[ \t*_>-]*{k}[ \t*_]*:[ \t*_]*(.+?)[ \t*_]*$", re.MULTILINE | re.IGNORECASE) for k in ("RULE", "RIVAL")}


def parse_reply(text: str, facts: tuple[str, ...] = FACTS) -> Reply:
    """Code from the first fenced block defining `applies` (else from `def applies` to the RULE line); RULE and RIVAL
    lines, each a boolean expression over `facts` (default: this domain's five). Raises ValueError naming what is
    missing."""
    code = next((b for b in _FENCE.findall(text) if "def applies" in b), None)
    if code is None:
        m = re.search(r"^def applies.*?(?=^\s*\**RULE|\Z)", text, re.DOTALL | re.MULTILINE)
        code = m.group(0) if m else None
    if not code:
        raise ValueError("no `def applies` in the reply")
    stated = {}
    for key, pat in _LINE.items():
        m = pat.search(_FENCE.sub("", text))
        if not m:
            raise ValueError(f"no {key}: line")
        expr = m.group(1).strip().strip("`").strip()
        names = expr_names(expr)
        if not names <= set(facts):
            raise ValueError(f"{key} reads unknown facts {sorted(names - set(facts))}")
        stated[key] = expr
    return Reply(code, stated["RULE"], stated["RIVAL"])


_RUNNER = r"""
import json, resource, sys
for lim, val in ((resource.RLIMIT_AS, 1 << 30), (resource.RLIMIT_CPU, 5), (resource.RLIMIT_FSIZE, 0),
                 (resource.RLIMIT_NPROC, 0)):
    resource.setrlimit(lim, (val, val))
out, sys.stdout = sys.stdout, sys.stderr
d = json.load(sys.stdin)
ns = {"__name__": "edit"}
try:
    exec(compile(d["code"], "<edit>", "exec"), ns)
    f = ns["applies"]
except BaseException as e:
    out.write(json.dumps({"error": repr(e)[:300]}) + "\n")
    sys.exit(0)
res = []
for c in d["cases"]:
    try:
        r = f(dict(c))
        res.append(r if isinstance(r, bool) else (bool(r) if type(r) is int and r in (0, 1) else None))
    except BaseException:
        res.append(None)
out.write(json.dumps({"outputs": res}) + "\n")
"""


def run_applies(code: str, cases=ALL_CASES, timeout: float = 10.0) -> tuple[list[bool | None] | None, str | None]:
    """Run edit code in a separate, resource-capped interpreter (isolated mode, empty env, temp cwd, no writes, no
    forks, 5 s CPU, 1 GiB). Returns (one output per case, None if it raised there) or (None, error)."""
    with tempfile.TemporaryDirectory(prefix="ams-gate-edit-") as cwd:
        try:
            proc = subprocess.run([sys.executable, "-I", "-c", _RUNNER], input=json.dumps({"code": code,
                                  "cases": list(cases)}), capture_output=True, text=True, timeout=timeout, cwd=cwd,
                                  env={}, check=False)
        except subprocess.TimeoutExpired:
            return None, f"timeout after {timeout:g} s"
    lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    if not lines:
        return None, f"sandbox exited {proc.returncode} with no result: {proc.stderr.strip()[-300:]}"
    d = json.loads(lines[-1])
    return (d["outputs"], None) if "outputs" in d else (None, d["error"])
