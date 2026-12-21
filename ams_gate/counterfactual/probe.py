"""Flip-one-fact probe, discriminate and placebo gate (DESIGN 4, CONTRACTS S5)."""

from __future__ import annotations

import ast
import json
import shlex
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import Any

from ams_gate.contracts import CounterfactualResult, CounterfactualSpec, Verdict
from ams_gate.gate import gate

__all__ = ["cmd_fn", "discriminate", "expr_fn", "expr_names", "flip_test", "flipped", "placebo_gate", "probe_keeps"]

Fn = Callable[[dict], Any]

_BOOL_OPS: dict[type, Callable[..., bool]] = {ast.And: all, ast.Or: any}
_CMP_OPS: dict[type, Callable[[Any, Any], bool]] = {ast.Eq: lambda a, b: a == b, ast.NotEq: lambda a, b: a != b, ast.Is: lambda a, b: a is b,
            ast.IsNot: lambda a, b: a is not b}


def _fact_name(node: ast.AST) -> str | None:
    """`member`, `order["member"]` and `order.get("member")` all name the fact `member`."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
        return node.slice.value
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get"
            and len(node.args) == 1 and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)):
        return node.args[0].value
    return None


def _check(node: ast.AST) -> None:
    """Accept only boolean structure over facts: and, or, not, ==, !=, is, True, False."""
    if _fact_name(node) is not None:
        return
    if isinstance(node, ast.BoolOp) and type(node.op) in _BOOL_OPS:
        for v in node.values:
            _check(v)
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        _check(node.operand)
    elif isinstance(node, ast.Compare) and all(type(op) in _CMP_OPS for op in node.ops):
        for v in (node.left, *node.comparators):
            _check(v)
    elif isinstance(node, ast.Constant) and isinstance(node.value, bool):
        return
    else:
        raise ValueError(f"not a boolean expression over facts: {ast.unparse(node)!r}")


def _eval(node: ast.AST, case: dict) -> Any:
    name = _fact_name(node)
    if name is not None:
        if name not in case:
            raise ValueError(f"expression names {name!r}, not a fact of the case")
        return case[name]
    if isinstance(node, ast.BoolOp):
        return _BOOL_OPS[type(node.op)](bool(_eval(v, case)) for v in node.values)
    if isinstance(node, ast.UnaryOp):
        return not _eval(node.operand, case)
    if isinstance(node, ast.Compare):
        left = _eval(node.left, case)
        for op, comp in zip(node.ops, node.comparators):
            right = _eval(comp, case)
            if not _CMP_OPS[type(op)](left, right):
                return False
            left = right
        return True
    assert isinstance(node, ast.Constant)  # a bool, the only other node _check lets through
    return node.value


def _parse(text: str) -> ast.AST:
    src = text.strip().strip("`").strip()
    try:
        tree = ast.parse(src, mode="eval").body
    except SyntaxError as e:
        raise ValueError(f"cannot parse expression {text!r}: {e.msg}") from None
    _check(tree)
    return tree


def expr_names(text: str) -> set[str]:
    """The facts a rule expression reads: `order["member"]` names `member`, never the container `order`."""
    names: set[str] = set()
    stack = [_parse(text)]
    while stack:
        node = stack.pop()
        name = _fact_name(node)
        if name is not None:
            names.add(name)  # a fact reference: its children (the container, the key) are not facts
        else:
            stack.extend(ast.iter_child_nodes(node))
    return names


def expr_fn(text: str) -> Fn:
    """A rule written as a Python boolean expression over facts, evaluated by walking its AST (no eval/exec)."""
    tree = _parse(text)
    return lambda case: bool(_eval(tree, case))


def cmd_fn(command: str, timeout: float = 60.0) -> Fn:
    """A command that reads a case as JSON on stdin and prints its output; the last non-empty stdout line counts.
    Split like a shell and run without one."""
    argv = shlex.split(command)
    if not argv:
        raise ValueError("empty command")

    def run(case: dict) -> str:
        proc = subprocess.run(argv, input=json.dumps(case, sort_keys=True), capture_output=True, text=True,
                              timeout=timeout, check=False)
        if proc.returncode != 0:
            raise ValueError(f"{argv[0]} exited {proc.returncode}: {proc.stderr.strip()[-500:]}")
        lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
        if not lines:
            raise ValueError(f"{argv[0]} printed nothing")
        return lines[-1].strip()

    return run


def _norm(x: Any) -> Any:
    """Compare outputs across callables and commands: a command's `true`/`True`/`1` equals a callable's True."""
    if isinstance(x, str):
        s = x.strip()
        if s.lower() in ("true", "false"):
            return s.lower() == "true"
        try:
            return json.loads(s)
        except ValueError:
            return s
    return x


def _same(a: Any, b: Any) -> bool:
    return _norm(a) == _norm(b)


def flipped(case: dict, fact: str) -> dict:
    """The case with one boolean fact negated."""
    if fact not in case:
        raise ValueError(f"fact {fact!r} is not in the case")
    if not isinstance(case[fact], bool):
        raise TypeError(f"fact {fact!r} is {type(case[fact]).__name__}, only boolean facts flip")
    return {**case, fact: not case[fact]}


def flip_test(spec: CounterfactualSpec, agent: Fn, oracle: Fn | None = None, rule_fn: Fn | None = None,
              rival_fn: Fn | None = None) -> CounterfactualResult:
    """DESIGN 4.1 and 4.2(b). Flip `spec.flip_fact` in `spec.base_case`; the probe discriminates when rule and rival
    predict different outputs there, and passes when the agent's output matches the oracle's. Oracle falls back to
    `spec.oracle_cmd`; rule and rival fall back to `spec.rule` and `spec.rival` read as boolean expressions."""
    if oracle is None:
        if not spec.oracle_cmd:
            raise ValueError(f"{spec.task_id}: no oracle and no spec.oracle_cmd")
        oracle = cmd_fn(spec.oracle_cmd)
    rule_fn = rule_fn or expr_fn(spec.rule)
    rival_fn = rival_fn or expr_fn(spec.rival)

    base = dict(spec.base_case)
    flip = flipped(base, spec.flip_fact)
    out_base, out_flip = agent(base), agent(flip)
    placebo_passed = None
    if spec.placebo_fact is not None:
        if spec.placebo_fact == spec.flip_fact:
            raise ValueError(f"{spec.task_id}: placebo_fact equals flip_fact")
        out_placebo = agent(flipped(base, spec.placebo_fact))
        # The output moved under a fact neither rule reads: the agent reacts to surface, so the probe cannot tell
        # mechanism from surface.
        placebo_passed = not _same(out_placebo, out_base)
    return CounterfactualResult(
        task_id=spec.task_id,
        discriminates=not _same(rule_fn(flip), rival_fn(flip)),
        flip_passed=_same(out_flip, oracle(flip)),
        placebo_passed=placebo_passed,
    )


def probe_keeps(cf: CounterfactualResult) -> bool:
    """False when this probe alone would turn an ACCEPT into UNDISCRIMINATED (DESIGN 4.3): a probe that cannot
    discriminate keeps nothing."""
    return cf.discriminates and cf.flip_passed and cf.placebo_passed is not True


def discriminate(verdict: Verdict, cf: CounterfactualResult | Sequence[CounterfactualResult]) -> Verdict:
    """DESIGN 4.3: ACCEPT becomes UNDISCRIMINATED when no probe discriminates (`no_discriminating_probe`: the flip
    could not tell the claimed rule from its rival, so it vouches for nothing), when a discriminating probe fails its
    flip (`flip_failed`, checked first among discriminating probes) or has `placebo_passed` True
    (`placebo_matched`). Non-discriminating probes beside a discriminating one are ignored. Any other verdict, and
    every numeric field, is kept."""
    if verdict.verdict != "ACCEPT":
        return verdict
    probes = [p for p in ([cf] if isinstance(cf, CounterfactualResult) else list(cf)) if p.discriminates]
    if not probes:
        return replace(verdict, verdict="UNDISCRIMINATED", stop_reason="no_discriminating_probe")
    if any(not p.flip_passed for p in probes):
        return replace(verdict, verdict="UNDISCRIMINATED", stop_reason="flip_failed")
    if any(p.placebo_passed is True for p in probes):
        return replace(verdict, verdict="UNDISCRIMINATED", stop_reason="placebo_matched")
    return verdict


def placebo_gate(evaluate_edit: Callable[[str, int], float], evaluate_placebo: Callable[[str, int], float],
                 **gate_kwargs: Any) -> Verdict:
    """DESIGN 4.2(a): the gate with child = edit and parent = placebo, on the same fresh pairs. `evaluate_*` take
    (case, seed); every other keyword goes to `gate` (`parent` and `child` name the two in selection records)."""
    parent = gate_kwargs.pop("parent", "placebo")
    child = gate_kwargs.pop("child", "edit")

    def evaluate(candidate: str, case: str, seed: int) -> float:
        return evaluate_edit(case, seed) if candidate == child else evaluate_placebo(case, seed)

    return gate(evaluate, parent=parent, child=child, **gate_kwargs)
