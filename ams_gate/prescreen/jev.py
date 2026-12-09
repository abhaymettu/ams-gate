"""Stage-0b TypeSafe Jev client (DESIGN-V03 3.2, 6): fixed endpoint, frozen questions, fail-open transport.

Only Python's standard library is used here. The private ``_base_url`` test override is restricted to loopback and the
reserved ``.invalid`` TLD, so it cannot turn the client toward a real host.
"""

from __future__ import annotations

import copy
import hashlib
import http.client
import json
import math
import os
import re
import socket
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from ams_gate.prescreen.killswitch import ensure_state, is_tripped
from ams_gate.prescreen.lock import MODEL_ID, canonical_json
from ams_gate.prescreen.scrub import filter_diff, has_hit, read_deny_globs, scrub_text
from ams_gate.prescreen.store import add_spend, read_response, read_spend, request_key, write_response
from ams_gate.prescreen.types import PreScreenInput, PreScreenResult

URL = "https://api.typesafe.ai/v1/systemone"
RETRY_STATUSES = (429, 529)
TRACE_CHARS = 2_000

Transport = Callable[[str, bytes, str, float], tuple[int, Mapping[str, str], bytes]]


class JevTimeoutError(Exception):
    pass


class JevNetworkError(Exception):
    pass


class JevSchemaError(ValueError):
    pass


class RedirectBlocked(Exception):
    def __init__(self, status: int) -> None:
        super().__init__(f"redirect blocked with status {status}")
        self.status = status


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Redirects are never followed: a redirected POST must not carry the Bearer header anywhere else."""

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
        raise RedirectBlocked(int(code))


def validate_base_url(url: str) -> str:
    """Validate the private test override. Production callers never supply one and therefore keep URL fixed."""
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https") or not host or parts.username or parts.password:
        raise ValueError("_base_url must be an http or https URL without credentials")
    if host not in ("127.0.0.1", "localhost") and not host.endswith(".invalid"):
        raise ValueError("_base_url is test-only and only loopback or a reserved .invalid host is allowed")
    return url


MAX_BODY_BYTES = 1 << 20


def _read_until(response: Any, deadline: float) -> bytes:
    """Read the body in chunks against the call's wall clock: a socket timeout bounds one read, not a slow drip."""
    chunks: list[bytes] = []
    size = 0
    while True:
        if time.monotonic() > deadline:
            raise JevTimeoutError("type safe request timed out")
        chunk = response.read1(65536) if hasattr(response, "read1") else response.read(65536)
        if not chunk:
            return b"".join(chunks)
        size += len(chunk)
        if size > MAX_BODY_BYTES:
            raise JevNetworkError("type safe response too large")
        chunks.append(chunk)


def _read_http_error(e: urllib.error.HTTPError, deadline: float) -> tuple[int, Mapping[str, str], bytes]:
    try:
        return int(e.code), e.headers, _read_until(e, deadline)
    except (JevTimeoutError, TimeoutError):
        raise JevTimeoutError("type safe request timed out") from None
    except (JevNetworkError, http.client.HTTPException, OSError, ssl.SSLError):
        raise JevNetworkError("type safe request failed") from None


def _urllib_transport(url: str, body: bytes, key: str, timeout_s: float) -> tuple[int, Mapping[str, str], bytes]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirectHandler)
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    deadline = time.monotonic() + float(timeout_s)
    try:
        with opener.open(req, timeout=timeout_s) as response:
            return int(response.status), response.headers, _read_until(response, deadline)
    except RedirectBlocked:
        raise
    except JevTimeoutError:
        raise
    except http.client.HTTPException:  # bad status line, truncated body: a network error the circuit counts
        raise JevNetworkError("type safe request failed") from None
    except urllib.error.HTTPError as e:
        return _read_http_error(e, deadline)
    except TimeoutError:
        raise JevTimeoutError("type safe request timed out") from None
    except urllib.error.URLError as e:
        reason = getattr(e, "reason", None)
        if isinstance(reason, (socket.timeout, TimeoutError)):
            raise JevTimeoutError("type safe request timed out") from None
        raise JevNetworkError("type safe request failed") from None
    except (OSError, ssl.SSLError) as e:
        if isinstance(e, socket.timeout):
            raise JevTimeoutError("type safe request timed out") from None
        raise JevNetworkError("type safe request failed") from None


def _retry_delay(headers: Mapping[str, str], attempt: int) -> float:
    raw = headers.get("Retry-After") or headers.get("retry-after")
    try:
        return max(0.0, float(raw)) if raw is not None else 0.1 * (2**attempt)
    except (TypeError, ValueError):
        return 0.1 * (2**attempt)


def post_systemone(request: dict[str, Any], key: str, timeout_s: float, *, _base_url: str | None = None,
                   transport: Transport | None = None) -> tuple[int, Mapping[str, str], bytes, float]:
    """POST one canonical request, with at most one retry and one wall-clock budget for the whole operation."""
    url = validate_base_url(_base_url) if _base_url is not None else URL
    body = canonical_json(request).encode("utf-8")
    send = transport or _urllib_transport
    deadline = time.monotonic() + float(timeout_s)
    started = time.perf_counter()
    last: tuple[int, Mapping[str, str], bytes] | None = None
    for attempt in range(2):
        remaining = deadline - time.monotonic()
        if remaining <= 0.0:
            raise JevTimeoutError("type safe request timed out")
        try:
            last = send(url, body, key, remaining)
        except RedirectBlocked as e:
            last = (e.status, {}, b"")
            break
        if last[0] in RETRY_STATUSES and attempt == 0:
            remaining = deadline - time.monotonic()
            delay = _retry_delay(last[1], attempt)
            if delay < remaining:
                time.sleep(delay)
                continue
        break
    if last is None:
        raise JevNetworkError("type safe request failed")
    if time.monotonic() > deadline:
        raise JevTimeoutError("type safe request timed out")
    return last[0], last[1], last[2], (time.perf_counter() - started) * 1000.0


def _valid_probability(x: Any) -> bool:
    return type(x) in (int, float) and math.isfinite(float(x)) and 0.0 <= float(x) <= 1.0


def validate_response(raw: bytes, asked: tuple[str, ...]) -> dict[str, Any]:
    """Validate and normalize the response. Booleans, NaN, a missing answer and a wrong model are schema errors."""

    def bad_constant(x: str) -> None:
        raise ValueError(x)

    try:
        doc = json.loads(raw.decode("utf-8"), parse_constant=bad_constant)
    except (UnicodeDecodeError, ValueError) as e:
        raise JevSchemaError("invalid JSON") from e
    if not isinstance(doc, dict) or doc.get("model") != MODEL_ID:
        raise JevSchemaError("wrong or missing model")
    answers = doc.get("answers")
    if not isinstance(answers, dict):
        raise JevSchemaError("missing answers")
    out_answers: dict[str, dict[str, Any]] = {}
    for name in asked:
        ans = answers.get(name)
        if not isinstance(ans, dict) or ans.get("type") != "noul" or not _valid_probability(ans.get("noul")):
            raise JevSchemaError("invalid answer")
        out_answers[name] = {"type": "noul", "noul": float(ans["noul"])}
    out: dict[str, Any] = {"model": MODEL_ID, "answers": out_answers}
    usage = doc.get("usage")
    if usage is not None:
        if not isinstance(usage, dict):
            raise JevSchemaError("invalid usage")
        out_usage: dict[str, Any] = {}
        for field in ("input_tokens", "output_tokens"):
            val = usage.get(field)
            if val is not None:
                valid_tok = (
                    type(val) in (int, float) and not isinstance(val, bool)
                    and math.isfinite(float(val)) and float(val) >= 0.0
                )
                if not valid_tok:
                    raise JevSchemaError("invalid usage")
                out_usage[field] = val
        if out_usage:
            out["usage"] = out_usage
    return out


def _question_names(inp: PreScreenInput) -> tuple[str, ...]:
    names = ["degenerate", "answer_leak"]
    if inp.kind == "code":
        names.append("weakens_check")
    if inp.task_brief:
        names.append("off_task")
    return tuple(names)


def asked_questions(inp: PreScreenInput, lock_doc: dict[str, Any]) -> dict[str, Any]:
    questions = lock_doc["questions"]
    try:
        return {name: copy.deepcopy(questions[name]) for name in _question_names(inp)}
    except KeyError as e:
        raise ValueError(f"prescreen lock is missing question {e.args[0]!r}") from e


def _strip_repo_root(text: str, repo_root: Path) -> str:
    root = str(repo_root)
    if root != os.sep:
        pat = re.compile(re.escape(root) + r"(/[^\s'\")]+)?(?=$|[\s'\")])")
        text = pat.sub(lambda m: (m.group(1) or "/")[1:] or ".", text)
    return text


def _normalize_outside_paths(text: str) -> str:
    text = re.sub(r"\b[A-Za-z]:\\[^\s'\")]+", "<path>", text)
    text = re.sub(r"~/[^\s'\")]+", "<path>", text)
    # any absolute path outside the repo, one component (/tmp) or more; URLs and a/b ratios are not paths
    return re.sub(r"(?<![\w:/.<])/[\w.-][^\s/'\")]*(?:/[^\s/'\")]*)*", "<path>", text)


def _normalize_repo_paths(text: str, repo_root: Path) -> str:
    return _normalize_outside_paths(_strip_repo_root(text, repo_root))


def prepare_request(inp: PreScreenInput, lock_doc: dict[str, Any], state_dir: str | Path,
                    *, no_traces: bool = False) -> tuple[dict[str, Any] | None, bool, str | None]:
    """Build the post-scrub request, or (None, trace_truncated, reason) when nothing may be sent."""
    max_chars = int(lock_doc["max_chars"])
    deny_patterns = read_deny_globs(state_dir)
    diff = filter_diff(inp.diff, deny_patterns) if inp.diff is not None else None
    # with a deny list only a diff whose every file can be named is sent; whole-file text (parent or candidate)
    # cannot be checked against the list, so it is withheld, and no nameable diff means nothing is sent
    if deny_patterns and diff is None:
        return None, False, "deny_unverifiable"
    parent_text = "" if deny_patterns else inp.parent_text
    candidate_text = "" if deny_patterns else inp.candidate_text  # never sent beside a diff; judged only without a list
    if len(candidate_text) > max_chars or len(parent_text) > max_chars or (
        diff is not None and len(diff) > max_chars
    ):
        return None, False, "max_chars"

    repo_root = Path.cwd().resolve()
    judged = {
        "candidate": _strip_repo_root(candidate_text, repo_root),
        "parent": _strip_repo_root(parent_text, repo_root),
        "diff": _strip_repo_root(diff or "", repo_root),
    }
    # any hit in judged text is unclean: redacting it would change the edit Jev judges (brief and traces are scrubbed)
    if any(has_hit(text) for text in judged.values()):
        return None, False, "scrub"

    def clean(text: str) -> str:
        scrubbed, _hits = scrub_text(_strip_repo_root(text, repo_root))
        return _normalize_outside_paths(scrubbed)

    state: dict[str, Any] = {}
    if inp.task_brief:
        state["task_brief"] = clean(inp.task_brief)
    if diff is not None:
        state["diff"] = clean(diff)
    else:
        state["candidate"] = clean(inp.candidate_text)
    if parent_text:
        state["parent"] = clean(parent_text)
    trace_truncated = False
    if not no_traces and inp.traces:
        traces = []
        for trace in inp.traces:
            cleaned = clean(str(trace))
            trace_truncated = trace_truncated or len(cleaned) > TRACE_CHARS
            traces.append(cleaned[:TRACE_CHARS])
        state["traces"] = traces
    questions = asked_questions(inp, lock_doc)
    return {"model": MODEL_ID, "state": state, "questions": questions}, trace_truncated, None


def audit_selected(lock_sha: str, req_hash: str, rho: float) -> bool:
    digest = hashlib.sha256((lock_sha + req_hash).encode("utf-8")).hexdigest()
    return int(digest, 16) % 1000 < 1000.0 * float(rho)


def result(action: str, *, reason: str | None, scores: dict[str, float] | None = None,
           max_score: float | None = None, latency_ms: float | None = None, status: str,
           lock_sha: str | None, trace_truncated: bool = False, audited: bool = False,
           cached: bool = False, egress: str | None = None) -> PreScreenResult:
    return PreScreenResult(
        action=action,  # type: ignore[arg-type]
        stage="jev",
        reason=reason,
        scores=scores or {},
        max_score=max_score,
        model_id=MODEL_ID if status == "ok" else None,
        lock_sha=lock_sha,
        latency_ms=latency_ms,
        status=status,
        trace_truncated=trace_truncated,
        audited=audited,
        cached=cached,
        egress=egress,
    )


def decide(response: dict[str, Any], asked: tuple[str, ...], *, tau: float, enforce: bool,
           lock_sha: str, req_hash: str, rho: float, latency_ms: float, trace_truncated: bool,
           cached: bool) -> PreScreenResult:
    scores = {name: float(response["answers"][name]["noul"]) for name in asked}
    max_score = max(scores.values())
    reason = max(asked, key=lambda name: scores[name])
    action = "DROP" if max_score >= tau else "PASS"
    audited = False
    if action == "DROP" and enforce and audit_selected(lock_sha, req_hash, rho):
        action, audited = "PASS", True
    return result(action, reason=reason, scores=scores, max_score=max_score, latency_ms=latency_ms, status="ok",
                  lock_sha=lock_sha, trace_truncated=trace_truncated, audited=audited, cached=cached,
                  egress="typesafe")


def _load_cached_response(state_dir: str | Path, req_hash: str, asked: tuple[str, ...]) -> dict[str, Any] | None:
    cached_response = read_response(state_dir, req_hash)
    if cached_response is None:
        return None
    try:
        return validate_response(canonical_json(cached_response).encode("utf-8"), asked)
    except (JevSchemaError, ValueError):
        # I11: a stored entry that fails validation is a cache miss, never a fatal error
        miss: dict[str, Any] | None = None
        return miss


def _billed_tokens(response: dict[str, Any], canonical: str) -> int:
    usage = response.get("usage") or {}
    in_tok = usage.get("input_tokens")
    return int(in_tok) if in_tok is not None else max(1, len(canonical.encode("utf-8")))


def _fetch_live_response(
    request: dict[str, Any], canonical: str, req_hash: str, *, state_dir: str | Path,
    lock_doc: dict[str, Any], _base_url: str | None, _transport: Transport | None,
    warn: Callable[[str], None] | None,
) -> tuple[dict[str, Any] | None, float, str | None]:
    key = os.environ.get("TYPESAFE_API_KEY")
    if not key:
        if warn is not None:
            warn("unavailable:no_key")
        return None, 0.0, "unavailable:no_key"
    try:
        spend = read_spend(state_dir)
    except OSError:
        return None, 0.0, "error:io"
    if float(spend["total_usd"]) >= float(lock_doc["spend_cap_usd"]):
        return None, 0.0, "unavailable:spend_cap"
    try:
        status, _headers, raw, latency_ms = post_systemone(
            request, key, float(lock_doc["timeout_s"]), _base_url=_base_url, transport=_transport
        )
    except JevTimeoutError:
        return None, 0.0, "error:timeout"
    except (JevNetworkError, OSError):
        return None, 0.0, "error:network"
    if status in RETRY_STATUSES:
        return None, latency_ms, "error:rate_limited"
    if status != 200:
        return None, latency_ms, f"error:http_{status}"
    try:
        response = validate_response(raw, tuple(request["questions"]))
    except JevSchemaError:
        return None, latency_ms, "error:schema"
    try:
        add_spend(state_dir, _billed_tokens(response, canonical))
        write_response(state_dir, req_hash, response)
    except (OSError, ValueError):
        return None, latency_ms, "error:io"
    return response, latency_ms, None


def screen_jev(inp: PreScreenInput, *, state_dir: str | Path, lock_sha: str, lock_doc: dict[str, Any],
               allow_egress: str | None, no_traces: bool, enforce: bool,
               _base_url: str | None = None, _transport: Transport | None = None,
               warn: Callable[[str], None] | None = None) -> PreScreenResult:
    """One Stage-0b screen call. Every failure returns PASS with the I13 status; DROP needs every condition."""
    t0 = time.perf_counter()

    def latency() -> float:
        return (time.perf_counter() - t0) * 1000.0

    def pas(status: str, reason: str | None = None, trace_truncated: bool = False) -> PreScreenResult:
        return result("PASS", reason=reason, latency_ms=latency(), status=status, lock_sha=lock_sha,
                      trace_truncated=trace_truncated, egress="typesafe" if allow_egress == "typesafe" else None)

    try:
        if enforce:
            ensure_state(state_dir, float(lock_doc["eps_drop"]), lock_sha=lock_sha)
            if is_tripped(state_dir):
                return pas("disabled:shadow_revert")
    except OSError:
        return pas("error:io")

    if allow_egress != "typesafe":
        if warn is not None:
            warn("unavailable:egress_not_acknowledged")
        return pas("unavailable:egress_not_acknowledged")
    try:
        request, trace_truncated, blocked = prepare_request(inp, lock_doc, state_dir, no_traces=no_traces)
    except (OSError, ValueError):
        return pas("error:io")
    if blocked is not None or request is None:
        return pas("oversize", reason=blocked)

    canonical = canonical_json(request)
    req_hash = request_key(lock_sha, canonical)
    asked = tuple(request["questions"])
    # I11: a stored answer is the answer; replay sends nothing, so it needs neither the key nor spend headroom
    response = _load_cached_response(state_dir, req_hash, asked)
    cached = response is not None
    if response is None:
        response, latency_ms, err_status = _fetch_live_response(
            request, canonical, req_hash, state_dir=state_dir, lock_doc=lock_doc,
            _base_url=_base_url, _transport=_transport, warn=warn,
        )
        if err_status is not None or response is None:
            return pas(err_status or "error:io", trace_truncated=trace_truncated)
    else:
        latency_ms = latency()

    return decide(response, asked, tau=float(lock_doc["tau"]), enforce=enforce,
                  lock_sha=lock_sha, req_hash=req_hash, rho=float(lock_doc["rho"]), latency_ms=latency_ms,
                  trace_truncated=trace_truncated, cached=cached)


def stderr_warning(kind: str) -> None:
    if kind == "unavailable:no_key":
        print("ams-gate prescreen: TYPESAFE_API_KEY is not set; Stage-0b passes without sending anything", file=sys.stderr)
    elif kind == "unavailable:egress_not_acknowledged":
        print("ams-gate prescreen: pass --allow-egress typesafe to enable Stage-0b egress; nothing was sent",
              file=sys.stderr)
