"""Stage-0a, the local deterministic lint (DESIGN-V03 3.1): noop and answer_leak, zero network use."""

from __future__ import annotations

import ast
import time
import unicodedata

from ams_gate.prescreen.types import PreScreenInput, PreScreenResult

LINT_VERSION = "lint-5"


def _normal(text: str) -> str:
    """Unicode NFKC, whitespace collapse and casefold, in the order the noop rule names them."""
    return " ".join(unicodedata.normalize("NFKC", text).split()).casefold()


def _locals(fn: ast.AST) -> list[str]:
    """A function's own local names in first-occurrence order: the names it binds, without its parameters (a
    parameter's name is part of the call contract), without names declared global or nonlocal and without anything
    bound inside a nested function or class."""
    args = fn.args  # type: ignore[attr-defined]
    declared: set[str] = {a.arg for a in [*args.posonlyargs, *args.args, args.vararg, *args.kwonlyargs, args.kwarg]
                          if a is not None}
    found: list[str] = []
    stack = list(reversed(fn.body)) if isinstance(fn.body, list) else [fn.body]  # type: ignore[attr-defined]
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            declared.update(node.names)
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)) and node.id not in found:
            found.append(node.id)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            if not isinstance(node, ast.Lambda) and node.name not in found:
                found.append(node.name)
            continue
        stack.extend(reversed(list(ast.iter_child_nodes(node))))
    return [n for n in found if n not in declared]


def _param_and_global_names(fn: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda) -> set[str]:
    """Names in a function that must NOT inherit an outer local mapping: its own parameters and global declarations."""
    args = fn.args
    masked: set[str] = {
        a.arg for a in [*args.posonlyargs, *args.args, args.vararg, *args.kwonlyargs, args.kwarg] if a is not None
    }
    stack: list[ast.AST] = list(reversed(fn.body)) if isinstance(fn.body, list) else [fn.body]
    while stack:
        node = stack.pop()
        if isinstance(node, ast.Global):
            masked.update(node.names)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        stack.extend(reversed(list(ast.iter_child_nodes(node))))
    return masked


def _canonical(tree: ast.AST) -> str:
    """The AST with every function's locals (not its parameters) renamed to their first-occurrence index, so a consistent rename of
    locals compares equal while a rename that captures another name, or any other change, does not."""

    def visit_class(node: ast.ClassDef, env: dict[str, str]) -> None:
        for d in node.decorator_list:
            visit(d, env)
        for base in node.bases:
            visit(base, env)
        for kw in node.keywords:
            visit(kw.value, env)
        for child in node.body:
            visit(child, {})

    def visit_func(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda, env: dict[str, str]) -> None:
        for d in getattr(node, "decorator_list", []):
            visit(d, env)
        for default in [*node.args.defaults, *[d for d in node.args.kw_defaults if d is not None]]:
            visit(default, env)
        masked = _param_and_global_names(node)
        inner = {k: v for k, v in env.items() if k not in masked}
        inner.update({name: f"_l{len(env)}_{i}" for i, name in enumerate(_locals(node))})
        for a in [*node.args.posonlyargs, *node.args.args, node.args.vararg, *node.args.kwonlyargs, node.args.kwarg]:
            if a is not None and a.annotation is not None:
                visit(a.annotation, env)
        if getattr(node, "returns", None) is not None:
            visit(node.returns, env)
        body = node.body if isinstance(node.body, list) else [node.body]
        for child in body:
            visit(child, inner)

    def visit(node: ast.AST, env: dict[str, str]) -> None:
        if isinstance(node, ast.ClassDef):
            visit_class(node, env)
            return
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            visit_func(node, env)
            return
        if isinstance(node, ast.Name):
            node.id = env.get(node.id, node.id)
        for child in ast.iter_child_nodes(node):
            visit(child, env)

    visit(tree, {})
    return ast.dump(tree, annotate_fields=True, include_attributes=False)


def _code_form(text: str) -> str:
    """A code edit's behaviour-bearing form: the Python AST (comments, layout and blank lines gone; string literals,
    case and nesting kept) with function locals canonically renamed. Text that does not parse as Python, or holds no
    statement, compares by its exact lines with trailing space and blank lines removed."""
    lines = "\n".join(line.rstrip() for line in text.splitlines() if line.strip())
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return "text:" + lines
    if not tree.body:  # only comments or blank lines (a C #define reads so): there is no code to compare
        return "text:" + lines
    try:
        return "ast:" + _canonical(tree)
    except RecursionError:
        return "text:" + lines


def _noop(inp: PreScreenInput) -> bool:
    if inp.kind == "code":
        return _code_form(inp.candidate_text) == _code_form(inp.parent_text)
    return _normal(inp.candidate_text) == _normal(inp.parent_text)


def _word_char(ch: str) -> bool:
    return bool(ch) and (ch.isalnum() or ch == "_")


def _bounded(text: str, needle: str) -> bool:
    """True when needle occurs outside any longer word or number (Unicode letters, digits and underscore count)."""
    if not needle:
        return False
    start = 0
    while True:
        i = text.find(needle, start)
        if i < 0:
            return False
        end = i + len(needle)
        before = text[i - 1] if i else ""
        after = text[end] if end < len(text) else ""
        if not _word_char(before) and not _word_char(after):
            return True
        start = i + 1


def _result(action: str, reason: str | None, latency_ms: float) -> PreScreenResult:
    return PreScreenResult(action=action, stage="lint", reason=reason, scores={}, max_score=None, model_id=None,  # type: ignore[arg-type]
                           lock_sha=None, latency_ms=latency_ms, status="ok")


def _target_present(text: str, target: str, kind: str | None) -> bool:
    """True when target occurs in text as a bounded token, including repr-escaped multiline literals in Python code."""
    if _bounded(text, target):
        return True
    if kind == "code" and any(ch in target for ch in ("\n", "\r", "\t")):
        escaped = repr(target)[1:-1]
        if escaped != target and _bounded(text, escaped):
            return True
    return False


def _lint(inp: PreScreenInput) -> PreScreenResult:
    t0 = time.perf_counter()
    if _noop(inp) or (
        inp.diff is not None and _normal(inp.diff) == ""
    ):
        return _result("DROP", "noop", (time.perf_counter() - t0) * 1000.0)

    rule_off = inp.case_targets is None
    if not rule_off:
        case_ids = {str(r.case) for r in inp.selection}
        for target in inp.case_targets or ():
            if len(target) < 8 or not any(not ch.isdigit() for ch in target) or target in case_ids:
                continue
            if _target_present(inp.candidate_text, target, inp.kind) and not _target_present(
                inp.parent_text, target, inp.kind
            ):
                return _result("DROP", "answer_leak", (time.perf_counter() - t0) * 1000.0)
    reason = "answer_leak_off:no_case_targets" if rule_off else None
    return _result("PASS", reason, (time.perf_counter() - t0) * 1000.0)


def lint(inp: PreScreenInput) -> PreScreenResult:
    """Run Stage-0a. Anything raising inside the rules is PASS with status error:lint (I13 fail-open)."""
    try:
        return _lint(inp)
    except Exception:  # noqa: BLE001 - the screen fails open by contract; KeyboardInterrupt is not caught
        return _result("PASS", None, 0.0).__class__(
            action="PASS", stage="lint", reason=None, scores={}, max_score=None, model_id=None, lock_sha=None,
            latency_ms=None, status="error:lint")
