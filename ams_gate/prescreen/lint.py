"""Stage-0a, the local deterministic lint (DESIGN-V03 3.1): noop and answer_leak, zero network use."""

from __future__ import annotations

import time
import unicodedata

from ams_gate.prescreen.types import PreScreenInput, PreScreenResult

LINT_VERSION = "lint-2"


def _normal(text: str) -> str:
    """Unicode NFKC, whitespace collapse and casefold, in the order the noop rule names them."""
    return " ".join(unicodedata.normalize("NFKC", text).split()).casefold()


def _code_tokens(text: str) -> tuple[tuple[int, str], ...] | str:
    """A code edit's behaviour-bearing form: the Python token stream without comments and blank-line tokens, case and
    indentation kept (whitespace and case can change what code does). Text that does not tokenize compares by its
    lines with trailing space and blank lines removed."""
    import io
    import tokenize

    text = unicodedata.normalize("NFKC", text)
    try:
        toks = tokenize.generate_tokens(io.StringIO(text).readline)
        return tuple((t.type, t.string) for t in toks
                     if t.type not in (tokenize.COMMENT, tokenize.NL, tokenize.ENCODING, tokenize.ENDMARKER))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return "\n".join(line.rstrip() for line in text.splitlines() if line.strip())


def _noop(inp: PreScreenInput) -> bool:
    if inp.kind == "code":
        return _code_tokens(inp.candidate_text) == _code_tokens(inp.parent_text)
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
            if _bounded(inp.candidate_text, target) and not _bounded(inp.parent_text, target):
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
