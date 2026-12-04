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
EVIDENCE = {"n_good": 29}


def fixed_request(tmp_path):
    doc = lock_document("jev", "enforce", shadow_evidence=EVIDENCE)
    request, truncated, blocked = prepare_request(fixed_input(), doc, tmp_path)
    assert blocked is None and not truncated and request is not None
    return request


def test_none_lint_and_jev_without_egress_make_zero_connections(monkeypatch, tmp_path):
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
    with CaptureServer([(status, b"redirect")]) as server:
        monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
        screen = make_screen("jev", state_dir=tmp_path, allow_egress="typesafe", _base_url=server.url)
        assert screen is not None
        r = screen(fixed_input())
    assert (r.action, r.status) == ("PASS", f"error:http_{status}")
    assert len(server.bodies) == 1


def test_environment_reads_and_key_hygiene(monkeypatch, tmp_path, capsys):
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
    monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
    with pytest.raises(ValueError):
        make_screen("jev", state_dir=tmp_path, allow_egress="typesafe", _base_url="https://example.com/v1/systemone")


def test_threshold_is_exact_and_trace_truncation(monkeypatch, tmp_path):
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
