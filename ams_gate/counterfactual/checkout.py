"""Checkout reference domain (STATEMENT CF1): seeded tasks with a hidden discount rule over five boolean order facts,
8 confounded visible examples, the proposer prompt, a defensive reply parser, and an interpreter for edit code."""

from __future__ import annotations

import ast
import itertools
import re
from dataclasses import dataclass
from typing import Any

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
    lines, each a boolean expression over `facts` (default: this domain's five), disagreeing on at least one order.
    Raises ValueError naming what is missing."""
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
    rule, rival = expr_fn(stated["RULE"]), expr_fn(stated["RIVAL"])
    if all(rule(c) == rival(c) for c in (dict(zip(facts, b)) for b in itertools.product((False, True),
                                                                                         repeat=len(facts)))):
        raise ValueError("RIVAL agrees with RULE on every order: no flip can discriminate them")
    return Reply(code, stated["RULE"], stated["RIVAL"])


# Edit code is model output: it is never exec'd. `run_applies` reads it as an AST and interprets only this grammar,
# a total boolean language with no imports, attribute access, loops or calls beyond the ones named here, so it has
# no way to reach the filesystem, the network, the process or fd 1, and every evaluation ends in O(size of the code).
_MAX_CODE = 20_000
_STMTS = (ast.Return, ast.If, ast.Assign, ast.Pass, ast.Expr)
_CMP = {ast.Eq: lambda a, b: a == b, ast.NotEq: lambda a, b: a != b, ast.Is: lambda a, b: a is b,
        ast.IsNot: lambda a, b: a is not b}
_CALLS = {"bool": bool, "all": all, "any": any}
_CONST = (bool, int, str, type(None))


class Refused(ValueError):
    """Edit code outside the interpreted grammar."""


def _applies_def(code: str) -> ast.FunctionDef:
    """The one `def applies(<arg>)` the code may define, checked against the grammar before any case runs."""
    if len(code) > _MAX_CODE:
        raise Refused(f"edit code is {len(code)} characters, over {_MAX_CODE}")
    tree = ast.parse(code, "<edit>")  # SyntaxError propagates: it is the edit's own error
    body = [n for n in tree.body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))]
    if len(body) != 1 or not isinstance(body[0], ast.FunctionDef) or body[0].name != "applies":
        raise Refused("edit code must be exactly one `def applies(order)` (no imports or other top-level code)")
    fn = body[0]
    _check_signature(fn)
    for st in ast.walk(ast.Module(fn.body, [])):
        _check_stmt(st)
    return fn


def _check_signature(fn: ast.FunctionDef) -> None:
    a = fn.args
    if (fn.decorator_list or len(a.args) != 1 or a.posonlyargs or a.kwonlyargs or a.vararg or a.kwarg
            or a.defaults):
        raise Refused("`applies` takes exactly one plain argument, no decorators or defaults")


def _check_stmt(st: ast.AST) -> None:
    if isinstance(st, ast.stmt) and not isinstance(st, _STMTS):
        raise Refused(f"statement {type(st).__name__} is outside the edit grammar")
    if isinstance(st, ast.Assign) and not (len(st.targets) == 1 and isinstance(st.targets[0], ast.Name)):
        raise Refused("assignments bind one plain name")


def _name(n: ast.Name, env: dict[str, Any]) -> Any:
    if n.id in env:
        return env[n.id]
    if n.id in ("True", "False", "None"):
        return {"True": True, "False": False, "None": None}[n.id]
    raise NameError(n.id)


def _boolop(n: ast.BoolOp, env: dict[str, Any]) -> Any:
    v: Any = None
    for x in n.values:
        v = _expr(x, env)
        if bool(v) is isinstance(n.op, ast.Or):
            return v
    return v


def _compare(n: ast.Compare, env: dict[str, Any]) -> Any:
    if not all(type(op) in _CMP for op in n.ops):
        raise Refused(f"comparison {ast.unparse(n)[:80]!r} is outside the edit grammar")
    left = _expr(n.left, env)
    for op, comp in zip(n.ops, n.comparators):
        right = _expr(comp, env)
        if not _CMP[type(op)](left, right):
            return False
        left = right
    return True


def _call(n: ast.Call, env: dict[str, Any]) -> Any:
    f, plain = n.func, not n.keywords
    if plain and isinstance(f, ast.Attribute):
        return _get(n, f, env)
    if plain and isinstance(f, ast.Name) and f.id in _CALLS and f.id not in env and len(n.args) == 1:
        arg = n.args[0]
        if f.id == "bool":
            return bool(_expr(arg, env))
        if isinstance(arg, (ast.List, ast.Tuple)):
            return _CALLS[f.id](_expr(x, env) for x in arg.elts)
    raise Refused(f"call {ast.unparse(n)[:80]!r} is outside the edit grammar")


def _get(n: ast.Call, f: ast.Attribute, env: dict[str, Any]) -> Any:
    """`order.get(key[, default])` on a plain name: the one method call the grammar admits."""
    if f.attr != "get" or not 1 <= len(n.args) <= 2 or not isinstance(f.value, ast.Name):
        raise Refused(f"call {ast.unparse(n)[:80]!r} is outside the edit grammar")
    args = [_expr(x, env) for x in n.args]
    return _fact(_expr(f.value, env), args[0], args[1] if len(args) == 2 else None, False)


def _constant(n: ast.Constant, env: dict[str, Any]) -> Any:
    if not isinstance(n.value, _CONST):
        raise Refused(f"constant {n.value!r:.80} is outside the edit grammar")
    return n.value


def _unary(n: ast.UnaryOp, env: dict[str, Any]) -> Any:
    if not isinstance(n.op, ast.Not):
        raise Refused(f"operator {ast.unparse(n)[:80]!r} is outside the edit grammar")
    return not _expr(n.operand, env)


# one handler per node type the grammar admits; any other node is refused
_EXPRS: dict[type, Any] = {
    ast.Constant: _constant,
    ast.Name: _name,
    ast.BoolOp: _boolop,
    ast.UnaryOp: _unary,
    ast.IfExp: lambda n, env: _expr(n.body if _expr(n.test, env) else n.orelse, env),
    ast.Compare: _compare,
    ast.Subscript: lambda n, env: _fact(_expr(n.value, env), _expr(n.slice, env), None, True),
    ast.Call: _call,
}


def _expr(n: ast.expr, env: dict[str, Any]) -> Any:
    h = _EXPRS.get(type(n))
    if h is None:
        raise Refused(f"expression {ast.unparse(n)[:80]!r} is outside the edit grammar")
    return h(n, env)


def _fact(order: Any, key: Any, default: Any, strict: bool) -> Any:
    """`order[key]` or `order.get(key, default)`: only the order dict, only string keys, only constant values."""
    if not isinstance(order, dict) or not isinstance(key, str):
        raise TypeError("only the order's facts are subscripted, by name")
    if strict:
        return order[key]
    return order.get(key, default)


def _block(stmts: list[ast.stmt], env: dict[str, Any]) -> tuple[bool, Any]:
    for st in stmts:
        if isinstance(st, ast.Return):
            return True, None if st.value is None else _expr(st.value, env)
        if isinstance(st, ast.If):
            done, v = _block(st.body if _expr(st.test, env) else st.orelse, env)
            if done:
                return True, v
        elif isinstance(st, ast.Assign):
            target = st.targets[0]
            if not isinstance(target, ast.Name):  # unreachable after _applies_def; kept as the narrowing check
                raise Refused("assignments bind one plain name")
            env[target.id] = _expr(st.value, env)
        elif isinstance(st, ast.Expr) and not isinstance(st.value, ast.Constant):
            _expr(st.value, env)
    return False, None


def run_applies(code: str, cases=ALL_CASES) -> tuple[list[bool | None] | None, str | None]:
    """Interpret edit code over `cases` without executing it (grammar above). Returns (one output per case, None if
    it raised there or returned a non-bool) or (None, error) when the code does not parse or leaves the grammar.
    A Refused expression found only while evaluating (an unreached branch is not walked first) fails the whole
    edit, never a single case."""
    try:
        fn = _applies_def(code)
    except (SyntaxError, Refused, RecursionError) as e:
        return None, repr(e)[:300]
    arg = fn.args.args[0].arg
    res: list[bool | None] = []
    for c in cases:
        try:
            _, r = _block(fn.body, {arg: dict(c)})
        except Refused as e:
            return None, repr(e)[:300]
        except (KeyError, TypeError, NameError, RecursionError):
            r = None
        res.append(r if isinstance(r, bool) else (bool(r) if type(r) is int and r in (0, 1) else None))
    return res, None
