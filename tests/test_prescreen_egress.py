"""G6 egress: no bytes without opt-in, golden request shape, scrubbing, redirects and key hygiene."""

from __future__ import annotations

import json
import socket
from pathlib import Path

import pytest
from jev_test_support import CaptureServer, fixed_input, fixture_lock_sha, response_bytes

from ams_gate.prescreen import PreScreenInput, make_screen
from ams_gate.prescreen.jev import prepare_request
from ams_gate.prescreen.lock import lock_document
from ams_gate.prescreen.scrub import scrub_text

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "tests" / "golden" / "jev_request_v030.json"
EVIDENCE = {"n_good": 29, "ship_rule": "passed"}


def fixed_request(tmp_path):
    doc = lock_document("jev", "enforce", shadow_evidence=EVIDENCE)
    request, truncated, blocked = prepare_request(fixed_input(), doc, tmp_path)
    assert blocked is None and not truncated and request is not None
    return request


def test_none_lint_and_jev_without_egress_make_zero_connections(monkeypatch, tmp_path):
    """C208, C209, C172: none, lint and jev without the per-invocation opt-in open no connection."""
    calls = []

    def connect(self, address):
        calls.append(address)
        raise OSError("network forbidden")

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
    assert make_screen("none", state_dir=tmp_path) is None
    lint_screen = make_screen("lint", state_dir=tmp_path)
    jev_screen = make_screen("jev", state_dir=tmp_path)
    assert lint_screen is not None and jev_screen is not None
    inp = fixed_input()
    lint_screen(inp)
    r = jev_screen(inp)
    assert (r.action, r.status) == ("PASS", "unavailable:egress_not_acknowledged")
    assert calls == []


def test_golden_request_body_byte_for_byte(monkeypatch, tmp_path):
    """C173, C210, C228: the request is one golden JSON body with the frozen questions and whole parent and diff."""
    request = fixed_request(tmp_path)
    payload = response_bytes(request, 0.01)
    with CaptureServer([(200, payload)]) as server:
        monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
        screen = make_screen("jev", state_dir=tmp_path, allow_egress="typesafe", _base_url=server.url)
        assert screen is not None
        r = screen(fixed_input())
        assert r.status == "ok" and r.egress == "typesafe"
    assert server.bodies == [GOLDEN.read_bytes()]


def test_canary_in_rows_cache_env_eval_and_outside_path_never_captured(monkeypatch, tmp_path):
    """C211, C228: canaries in rows, cache files, env and outside paths never reach the request."""
    canary = "CANARY_ZQ8X2"
    state = tmp_path / "state"
    (state / "cache").mkdir(parents=True)
    (state / "cache" / "rows.jsonl").write_text(canary, encoding="utf-8")
    monkeypatch.setenv("UNRELATED_CANARY", canary)
    inp = fixed_input()
    inp = PreScreenInput(**{**inp.__dict__, "traces": (f"trace through /tmp/outside/{canary}/file.txt",)})
    doc = lock_document("jev", "enforce", shadow_evidence=EVIDENCE)
    request, _, _ = prepare_request(inp, doc, tmp_path)
    assert request is not None
    payload = response_bytes(request, 0.01)
    with CaptureServer([(200, payload)]) as server:
        monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
        screen = make_screen("jev", mode="enforce", state_dir=state, allow_egress="typesafe",
                             shadow_evidence=EVIDENCE, _base_url=server.url)
        assert screen is not None
        screen(inp)
    assert server.bodies and canary.encode() not in server.bodies[0]


def secret_corpus() -> dict[str, str]:
    long = "Abcdef1234567890"
    return {
        "key assignment": f"api_token = '{long}TOKEN'",
        "json field": '{"token": "abc123456789"}',
        "sk": "sk-" + long,
        "ghp": "ghp_" + long,
        "gho": "gho_" + long,
        "ghu": "ghu_" + long,
        "ghs": "ghs_" + long,
        "ghr": "ghr_" + long,
        "github pat": "github_pat_" + long,
        "akia": "AKIA" + "ABCDEFGH12345678",
        "asia": "ASIA" + "ABCDEFGH12345678",
        "aiza": "AIza" + long,
        "xoxb": "xoxb-" + long,
        "xoxp": "xoxp-" + long,
        "hf": "hf_" + long,
        "npm": "npm_" + long,
        "pypi": "pypi-" + long,
        "jwt": "aaaaaaaabbbbbbbb.ccccccccdddddddd.eeeeeeeeffffffff",
        "pem": "-----BEGIN PRIVATE KEY-----\nabc123\n-----END PRIVATE KEY-----",
        "auth": "Authorization: Bearer abcdef123456789",
        "uri": "https://user:pass12345@example.test/path",
        "home": "/home/tester/private/file.txt",
    }


def test_every_scrubber_pattern_is_redacted_in_traces_and_never_captured(monkeypatch, tmp_path):
    """C212, C228: every scrubber pattern family is removed before sending."""
    secrets = secret_corpus()
    for secret in secrets.values():
        scrubbed, hits = scrub_text(secret)
        assert hits, secret
        assert secret not in scrubbed
    trace = "\n".join(secrets.values())
    base = fixed_input()
    inp = PreScreenInput(base.candidate_text, base.parent_text, base.diff, base.task_brief, base.kind,
                         traces=(trace,))
    doc = lock_document("jev", "enforce", shadow_evidence=EVIDENCE)
    request, _, _ = prepare_request(inp, doc, tmp_path)
    assert request is not None
    payload = response_bytes(request, 0.01)
    with CaptureServer([(200, payload)]) as server:
        monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
        screen = make_screen("jev", mode="enforce", state_dir=tmp_path, allow_egress="typesafe",
                             shadow_evidence=EVIDENCE, _base_url=server.url)
        assert screen is not None
        r = screen(inp)
    assert r.status == "ok"
    body = server.bodies[0].decode("utf-8")
    for secret in secrets.values():
        assert secret not in body
    assert "<redacted:" in body


@pytest.mark.parametrize("field", ["candidate_text", "parent_text", "diff"])
def test_secret_in_judged_text_passes_with_nothing_sent(monkeypatch, tmp_path, field):
    """C212, C193: an unclean scrub hit in judged text is PASS with nothing sent."""
    secret = secret_corpus()["sk"]
    kw = fixed_input().__dict__ | {field: f"text {secret}"}
    inp = PreScreenInput(**kw)
    with CaptureServer([(200, b"{}")]) as server:
        monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
        screen = make_screen("jev", mode="enforce", state_dir=tmp_path, allow_egress="typesafe",
                             shadow_evidence=EVIDENCE, _base_url=server.url)
        assert screen is not None
        r = screen(inp)
    assert (r.action, r.status, r.reason) == ("PASS", "oversize", "scrub")
    assert server.bodies == []


@pytest.mark.parametrize("status", [301, 302, 307])
def test_redirect_is_not_followed_and_authorization_is_not_resent(monkeypatch, tmp_path, status):
    """C213, C228: a redirect is not followed and the Bearer header is not resent."""
    with CaptureServer([(status, b"redirect")]) as server:
        monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
        screen = make_screen("jev", state_dir=tmp_path, allow_egress="typesafe", _base_url=server.url)
        assert screen is not None
        r = screen(fixed_input())
    assert (r.action, r.status) == ("PASS", f"error:http_{status}")
    assert len(server.bodies) == 1


def test_environment_reads_and_key_hygiene(monkeypatch, tmp_path, capsys):
    """C208, C213, C228: only TYPESAFE_API_KEY is read from the environment and it is never written or printed."""
    key = "ts_secret_never_written_9x"
    request = fixed_request(tmp_path)
    payload = response_bytes(request, 0.01)
    with CaptureServer([(200, payload)]) as server:
        monkeypatch.setenv("TYPESAFE_API_KEY", key)
        screen = make_screen("jev", state_dir=tmp_path, allow_egress="typesafe", _base_url=server.url)
        assert screen is not None
        r = screen(fixed_input())
    captured = capsys.readouterr()
    assert key not in captured.err + captured.out + repr(r)
    for path in tmp_path.rglob("*"):
        if path.is_file():
            assert key not in path.read_text(encoding="utf-8", errors="ignore")
    offenders = []
    for path in (ROOT / "ams_gate" / "prescreen").glob("*.py"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if "os.environ" in line and "TYPESAFE_API_KEY" not in line:
                offenders.append((path, line))
    assert offenders == []


def test_fixture_transport_exercises_full_drop_path_offline(monkeypatch, tmp_path):
    from jev_test_support import FixtureTransport

    sha = fixture_lock_sha("enforce")
    transport = FixtureTransport(sha)
    monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
    screen = make_screen("jev", mode="enforce", state_dir=tmp_path, allow_egress="typesafe",
                         shadow_evidence=EVIDENCE, _transport=transport)
    assert screen is not None
    r = screen(fixed_input())
    assert (r.action, r.status, r.max_score) == ("DROP", "ok", 0.95)
    assert transport.calls == 1


def test_base_url_refuses_non_loopback(monkeypatch, tmp_path):
    """C237: the endpoint is fixed; the test override accepts only loopback hosts."""
    monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
    with pytest.raises(ValueError):
        make_screen("jev", state_dir=tmp_path, allow_egress="typesafe", _base_url="https://example.com/v1/systemone")


def test_threshold_is_exact_and_trace_truncation(monkeypatch, tmp_path):
    """C174, C186, C187: DROP at s >= tau exactly, and traces are cut to 2,000 characters and recorded."""
    request = fixed_request(tmp_path)
    for score, want in ((0.89, "PASS"), (0.90, "DROP")):
        with CaptureServer([(200, response_bytes(request, score))]) as server:
            monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
            state = tmp_path / f"s{score}"
            screen = make_screen("jev", mode="enforce", state_dir=state, allow_egress="typesafe",
                                 shadow_evidence=EVIDENCE, _base_url=server.url)
            assert screen is not None
            assert screen(fixed_input()).action == want

    base = fixed_input()
    inp = PreScreenInput(base.candidate_text, base.parent_text, base.diff, base.task_brief, base.kind,
                         traces=("x" * 2001,))
    with CaptureServer([(200, response_bytes(request, 0.01))]) as server:
        monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
        screen = make_screen("jev", mode="enforce", state_dir=tmp_path / "tr", allow_egress="typesafe",
                             shadow_evidence=EVIDENCE, _base_url=server.url)
        assert screen is not None
        r = screen(inp)
    assert r.trace_truncated is True
    body = json.loads(server.bodies[0].decode("utf-8"))
    assert len(body["state"]["traces"][0]) == 2000


def counting_transport(calls, score=0.01):
    def transport(url, body, key, timeout_s):
        calls.append(body)
        return 200, {}, response_bytes(json.loads(body.decode("utf-8")), score)

    return transport


def test_stage_zero_b_runs_only_after_a_passing_lint_and_with_the_opt_in(monkeypatch, tmp_path):
    """C168, C172: Stage-0a runs first; a lint DROP sends nothing, and Stage-0b needs the egress opt-in."""
    monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
    calls = []
    screen = make_screen("jev", mode="enforce", state_dir=tmp_path / "a", allow_egress="typesafe",
                         shadow_evidence=EVIDENCE, _transport=counting_transport(calls))
    assert screen is not None
    base = fixed_input()
    noop = screen(PreScreenInput(base.parent_text, base.parent_text, kind="code", traces=base.traces))
    assert (noop.action, noop.stage, noop.reason) == ("DROP", "lint", "noop") and calls == []
    passed = screen(base)
    assert (passed.stage, passed.status) == ("jev", "ok") and len(calls) == 1
    no_opt_in = make_screen("jev", mode="enforce", state_dir=tmp_path / "b", shadow_evidence=EVIDENCE,
                            _transport=counting_transport(calls))
    assert no_opt_in is not None and no_opt_in(base).status == "unavailable:egress_not_acknowledged"
    assert len(calls) == 1


def test_one_request_asks_only_the_frozen_questions_the_state_calls_for(tmp_path):
    """C173: degenerate and answer_leak always, weakens_check for code, off_task with a brief; wording is the lock's."""
    from ams_gate.prescreen.lock import QUESTIONS_V030

    doc = lock_document("jev", "enforce", shadow_evidence=EVIDENCE)
    base = PreScreenInput(candidate_text="child text", parent_text="parent text")
    cases = {
        (None, None): ["degenerate", "answer_leak"],
        ("code", None): ["degenerate", "answer_leak", "weakens_check"],
        ("prompt", "do the task"): ["degenerate", "answer_leak", "off_task"],
        ("code", "do the task"): ["degenerate", "answer_leak", "weakens_check", "off_task"],
    }
    for (kind, brief), want in cases.items():
        inp = PreScreenInput(**{**base.__dict__, "kind": kind, "task_brief": brief})
        request, _, blocked = prepare_request(inp, doc, tmp_path)
        assert blocked is None and request is not None
        assert list(request["questions"]) == want
        assert all(request["questions"][name] == QUESTIONS_V030[name] for name in want)


def test_statistic_is_the_single_max_never_a_combination():
    """C174, C233: DROP iff the max Noul probability reaches tau; a high sum or mean does not drop."""
    from ams_gate.prescreen.jev import decide

    asked = ("degenerate", "answer_leak", "weakens_check", "off_task")

    def run_decide(values):
        response = {"answers": {n: {"type": "noul", "noul": v} for n, v in zip(asked, values)}}
        return decide(response, asked, tau=0.90, enforce=False, lock_sha="0" * 64, req_hash="1" * 64, rho=0.10,
                      latency_ms=1.0, trace_truncated=False, cached=False)

    spread = run_decide((0.89, 0.89, 0.89, 0.89))
    assert (spread.action, spread.max_score) == ("PASS", 0.89)
    one = run_decide((0.0, 0.90, 0.0, 0.0))
    assert (one.action, one.max_score, one.reason) == ("DROP", 0.90, "answer_leak")


def test_no_traces_flag_and_missing_traces_fall_back_to_the_diff(tmp_path):
    """C167, C210: --no-traces sends no traces; without traces the questions are judged on the diff."""
    doc = lock_document("jev", "enforce", shadow_evidence=EVIDENCE)
    with_traces, truncated, _ = prepare_request(fixed_input(), doc, tmp_path)
    assert with_traces is not None and with_traces["state"]["traces"] and not truncated
    for kw, inp in (({"no_traces": True}, fixed_input()), ({}, PreScreenInput(**{**fixed_input().__dict__, "traces": ()}))):
        request, _, _ = prepare_request(inp, doc, tmp_path, **kw)
        assert request is not None and "traces" not in request["state"]
        assert request["state"]["diff"] == fixed_input().diff and request["state"]["parent"] == fixed_input().parent_text
    no_diff = PreScreenInput(**{**fixed_input().__dict__, "diff": None})
    request, _, _ = prepare_request(no_diff, doc, tmp_path)
    assert request is not None and request["state"]["candidate"] == fixed_input().candidate_text


def test_deny_globs_withhold_whole_files_from_the_diff(tmp_path):
    """C211: a file matching .ams-gate/prescreen.deny is withheld from the request body."""
    (tmp_path / "prescreen.deny").write_text("secret_*.py\n", encoding="utf-8")
    diff = ("diff --git a/secret_keys.py b/secret_keys.py\n--- a/secret_keys.py\n+++ b/secret_keys.py\n"
            "@@ -0,0 +1 @@\n+DENIED_CANARY = 1\n"
            "diff --git a/solution.py b/solution.py\n--- a/solution.py\n+++ b/solution.py\n"
            "@@ -0,0 +1 @@\n+kept_line = 2\n")
    inp = PreScreenInput(**{**fixed_input().__dict__, "diff": diff, "parent_text": ""})
    doc = lock_document("jev", "enforce", shadow_evidence=EVIDENCE)
    request, _, blocked = prepare_request(inp, doc, tmp_path)
    assert blocked is None and request is not None
    assert "DENIED_CANARY" not in json.dumps(request) and "kept_line" in request["state"]["diff"]
    assert "candidate" not in request["state"] and "parent" not in request["state"]
    hunkless = diff.replace("@@ -0,0 +1 @@\n", "")
    inp = PreScreenInput(**{**fixed_input().__dict__, "diff": hunkless, "parent_text": ""})
    assert prepare_request(inp, doc, tmp_path)[0::2] == (None, "deny_unverifiable")


def test_request_envelope_is_fixed_endpoint_bearer_and_nothing_long_context(monkeypatch, tmp_path):
    """C213, C237, C238: fixed TypeSafe URL, POST with a Bearer key, and no long-context header, image or Box field."""
    from ams_gate.prescreen import jev

    assert jev.URL == "https://api.typesafe.ai/v1/systemone"
    request = fixed_request(tmp_path)
    with CaptureServer([(200, response_bytes(request, 0.01))]) as server:
        monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
        screen = make_screen("jev", state_dir=tmp_path, allow_egress="typesafe", _base_url=server.url)
        assert screen is not None and screen(fixed_input()).status == "ok"
    headers = {k.lower(): v for k, v in server.headers[0].items()}
    assert headers["authorization"] == "Bearer ts_test_key"
    assert set(headers) <= {"host", "accept-encoding", "user-agent", "content-length", "content-type",
                            "authorization", "connection"}
    body = json.loads(server.bodies[0].decode("utf-8"))
    assert set(body) == {"model", "state", "questions"} and body["model"] == "jev-1.14.0"
    assert set(body["state"]) <= {"task_brief", "diff", "candidate", "parent", "traces"}
    assert all(q["type"] == "noul" for q in body["questions"].values())


def test_one_stderr_line_per_run_for_missing_key_and_missing_egress_flag(monkeypatch, tmp_path, capsys):
    """C189: no key or no egress flag is PASS once per run with exactly one stderr line."""
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    screen = make_screen("jev", state_dir=tmp_path / "k", allow_egress="typesafe")
    assert screen is not None
    first, second = screen(fixed_input()), screen(fixed_input())
    err = capsys.readouterr().err.strip().splitlines()
    assert first.status == second.status == "unavailable:no_key" and len(err) == 1
    screen = make_screen("jev", state_dir=tmp_path / "e")
    assert screen is not None
    first, second = screen(fixed_input()), screen(fixed_input())
    err = capsys.readouterr().err.strip().splitlines()
    assert first.status == second.status == "unavailable:egress_not_acknowledged" and len(err) == 1


def test_defaults_retry_policy_and_non_retried_statuses(monkeypatch, tmp_path):
    """C190: a 3.0 second budget, one retry for 429 or 529 only, and no retry for any other status."""
    from ams_gate.prescreen import jev
    from ams_gate.prescreen.lock import DEFAULT_JEV

    assert DEFAULT_JEV["timeout_s"] == 3.0 and jev.RETRY_STATUSES == (429, 529)
    for status in (500, 404, 403):
        with CaptureServer([(status, b"error")]) as server:
            monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
            screen = make_screen("jev", state_dir=tmp_path / str(status), allow_egress="typesafe",
                                 _base_url=server.url)
            assert screen is not None
            assert screen(fixed_input()).status == f"error:http_{status}"
        assert len(server.bodies) == 1


def test_long_traces_do_not_block_a_drop(monkeypatch, tmp_path):
    """C187: trace truncation is recorded and a DROP still happens."""
    request = fixed_request(tmp_path)
    inp = PreScreenInput(**{**fixed_input().__dict__, "traces": ("y" * 5000,)})
    with CaptureServer([(200, response_bytes(request, 0.95))]) as server:
        monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
        screen = make_screen("jev", mode="shadow", state_dir=tmp_path / "t", allow_egress="typesafe",
                             _base_url=server.url)
        assert screen is not None
        r = screen(inp)
    assert (r.action, r.status, r.trace_truncated) == ("DROP", "ok", True)


def test_trace_truncation_flag_follows_the_scrubbed_text(tmp_path, monkeypatch):
    """C187, C210: a trace whose scrubbed form passes 2,000 characters is cut and reported as truncated."""
    monkeypatch.chdir(tmp_path)
    trace = "x" * 1994 + " ~/ab"  # 1,999 characters raw; the home path becomes <path>, 2,001 once cleaned
    inp = PreScreenInput(**{**fixed_input().__dict__, "traces": (trace,)})
    request, truncated, _ = prepare_request(inp, lock_document("jev", "shadow"), tmp_path)
    sent = request["state"]["traces"][0]
    assert len(sent) == 2000
    assert truncated is True

