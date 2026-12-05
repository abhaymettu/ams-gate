"""G7 live fail-open fuzz: every Stage-0b failure is the exact pass-all gate path."""

from __future__ import annotations

import json
import socket
import time

import pytest
from jev_test_support import CaptureServer, fixed_input, response_bytes

from ams_gate import gate
from ams_gate.prescreen import PreScreenInput, PreScreenResult, make_screen
from ams_gate.prescreen.jev import prepare_request
from ams_gate.prescreen.lock import lock_document
from ams_gate.prescreen.store import request_key

CASES = [f"c{i}" for i in range(10)]
EVIDENCE = {"n_good": 29, "ship_rule": "passed"}


def ev(candidate: str, case: str, seed: int) -> float:
    return float(candidate == "child")


def strip(v):
    d = v.to_dict()
    d.pop("prescreen", None)
    return json.dumps(d, sort_keys=True, allow_nan=False)


def baseline():
    calls = []

    def counted(*args):
        calls.append(args)
        return ev(*args)

    return gate(evaluate=counted, cases=CASES, outcome="binary", horizon=8, seeds=[3], state_dir=None), calls


def pass_result():
    return PreScreenResult(action="PASS", stage="jev", reason=None, scores={}, max_score=None, model_id=None,
                           lock_sha=None, latency_ms=0.0, status="ok")


def check_differential(result):
    calls = []
    def counted(*args):
        calls.append(args)
        return ev(*args)
    v = gate(evaluate=counted, cases=CASES, outcome="binary", horizon=8, seeds=[3], state_dir=None,
             prescreen=lambda inp: result, prescreen_input=fixed_input(), prescreen_mode="enforce")
    base, base_calls = baseline()
    assert strip(v) == strip(base)
    assert calls == base_calls
    assert result.action == "PASS"


def fixed_request(tmp_path):
    doc = lock_document("jev", "enforce", shadow_evidence=EVIDENCE)
    request, _, _ = prepare_request(fixed_input(), doc, tmp_path)
    assert request is not None
    return request


def run_server_case(monkeypatch, tmp_path, responses, want, delay=0.0, timeout_s=0.25, inp=None):
    with CaptureServer(responses, delay_s=delay) as server:
        monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
        screen = make_screen("jev", mode="enforce", state_dir=tmp_path, allow_egress="typesafe",
                             shadow_evidence=EVIDENCE, timeout_s=timeout_s, _base_url=server.url)
        assert screen is not None
        r = screen(inp or fixed_input())
    assert (r.action, r.status) == ("PASS", want)
    check_differential(r)
    return server


@pytest.mark.parametrize("status", [400, 401, 403, 404, 413, 415, 422, 500, 501, 502, 503, 504])
def test_http_errors_pass_exactly(monkeypatch, tmp_path, status):
    """C188, C191, C229: any non-200 status is PASS with error:http_<code> and the gate record is the pass-all record."""
    server = run_server_case(monkeypatch, tmp_path, [(status, b"error")], f"error:http_{status}")
    assert len(server.bodies) == 1


@pytest.mark.parametrize("status", [429, 529])
def test_rate_limit_retries_then_passes(monkeypatch, tmp_path, status):
    """C188, C190, C229: 429 or 529 beyond the budget is PASS error:rate_limited after exactly one retry."""
    server = run_server_case(monkeypatch, tmp_path, [(status, b"busy"), (status, b"busy")], "error:rate_limited")
    assert len(server.bodies) == 2


def test_timeout_redirect_network_dns_and_tls_errors_pass(monkeypatch, tmp_path):
    """C188, C190, C191, C229: timeout, redirect, connection, DNS and TLS failures are PASS."""
    run_server_case(monkeypatch, tmp_path, [(200, b"{}")], "error:timeout", delay=0.35, timeout_s=0.08)
    run_server_case(monkeypatch, tmp_path, [(307, b"redirect")], "error:http_307")

    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
    screen = make_screen("jev", mode="enforce", state_dir=tmp_path / "c", allow_egress="typesafe",
                         shadow_evidence=EVIDENCE, timeout_s=0.1, _base_url=f"http://127.0.0.1:{port}/v1/systemone")
    assert screen is not None
    assert screen(fixed_input()).status == "error:network"

    screen = make_screen("jev", mode="enforce", state_dir=tmp_path / "d", allow_egress="typesafe",
                         shadow_evidence=EVIDENCE, timeout_s=0.2, _base_url="http://nonexistent.invalid/v1/systemone")
    assert screen is not None
    assert screen(fixed_input()).status == "error:network"

    with CaptureServer([(200, b"{}")]) as server:
        url = server.url.replace("http://", "https://", 1)
        screen = make_screen("jev", mode="enforce", state_dir=tmp_path / "t", allow_egress="typesafe",
                             shadow_evidence=EVIDENCE, timeout_s=0.2, _base_url=url)
        assert screen is not None
        assert screen(fixed_input()).status == "error:network"


def test_wall_clock_timeout_rejects_a_late_valid_drop(monkeypatch, tmp_path):
    """C188, C190: the whole transport call is inside the wall-clock budget even when the transport ignores timeout_s."""
    calls = []

    def transport(url, body, key, timeout_s):
        del url, key, timeout_s
        calls.append(body)
        time.sleep(0.12)
        return 200, {}, response_bytes(json.loads(body.decode("utf-8")), 0.95)

    monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
    screen = make_screen("jev", mode="enforce", state_dir=tmp_path, allow_egress="typesafe",
                         shadow_evidence=EVIDENCE, timeout_s=0.05, _transport=transport)
    assert screen is not None
    r = screen(fixed_input())
    assert (r.action, r.status) == ("PASS", "error:timeout")
    assert len(calls) == 1
    check_differential(r)


def test_wall_clock_timeout_includes_the_retry(monkeypatch, tmp_path):
    """C188, C190: the one permitted 429 retry shares the same wall-clock budget as the first attempt."""
    calls = []

    def transport(url, body, key, timeout_s):
        del url, key, timeout_s
        calls.append(body)
        if len(calls) == 1:
            return 429, {"Retry-After": "0.05"}, b"busy"
        time.sleep(0.12)
        return 200, {}, response_bytes(json.loads(body.decode("utf-8")), 0.95)

    monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
    screen = make_screen("jev", mode="enforce", state_dir=tmp_path, allow_egress="typesafe",
                         shadow_evidence=EVIDENCE, timeout_s=0.12, _transport=transport)
    assert screen is not None
    r = screen(fixed_input())
    assert (r.action, r.status) == ("PASS", "error:timeout")
    assert len(calls) == 2
    check_differential(r)


@pytest.mark.parametrize("case_index", range(6))
def test_schema_errors_pass_exactly(monkeypatch, tmp_path, case_index):
    """C186, C188, C192, C229: invalid JSON, wrong model, missing answer, NaN, boolean or out-of-range probability is PASS error:schema."""
    request = fixed_request(tmp_path)
    good = json.loads(response_bytes(request, 0.01))
    docs = []
    wrong = json.loads(json.dumps(good)) | {"model": "jev-1.13.0"}
    missing = json.loads(json.dumps(good)); missing["answers"].pop("degenerate")
    boolean = json.loads(json.dumps(good)); boolean["answers"]["degenerate"]["noul"] = True
    high = json.loads(json.dumps(good)); high["answers"]["degenerate"]["noul"] = 1.2
    docs = [b"not json", json.dumps(wrong).encode(), json.dumps(missing).encode(),
            b'{"model":"jev-1.14.0","answers":{"degenerate":{"type":"noul","noul":NaN}},"usage":{"input_tokens":1,"output_tokens":0}}',
            json.dumps(boolean).encode(), json.dumps(high).encode()]
    server = run_server_case(monkeypatch, tmp_path, [(200, docs[case_index])], "error:schema")
    assert len(server.bodies) == 1


def test_oversize_corrupt_store_no_key_and_no_egress(monkeypatch, tmp_path):
    """C184, C188, C189, C193, C229: oversize sends nothing, a corrupt store entry is a miss, no key and no egress flag PASS."""
    big = fixed_input().__dict__ | {"candidate_text": "x" * 48001}
    inp = PreScreenInput(**big)
    monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
    screen = make_screen("jev", mode="enforce", state_dir=tmp_path / "o", allow_egress="typesafe",
                         shadow_evidence=EVIDENCE)
    assert screen is not None
    r = screen(inp)
    assert (r.action, r.status) == ("PASS", "oversize")
    check_differential(r)

    state = tmp_path / "corrupt"
    request = fixed_request(state)
    key = request_key(__import__("ams_gate.prescreen.lock", fromlist=["lock_sha256"]).lock_sha256(
        lock_document("jev", "enforce", shadow_evidence=EVIDENCE)), __import__("ams_gate.prescreen.lock", fromlist=["canonical_json"]).canonical_json(request))
    corrupt = state / "prescreen" / "store" / f"{key}.json"
    corrupt.parent.mkdir(parents=True)
    corrupt.write_text("{corrupt", encoding="utf-8")
    payload = response_bytes(request, 0.01)
    with CaptureServer([(200, payload)]) as server:
        screen = make_screen("jev", mode="enforce", state_dir=state, allow_egress="typesafe",
                             shadow_evidence=EVIDENCE, _base_url=server.url)
        assert screen is not None
        r = screen(fixed_input())
    assert r.status == "ok" and not r.cached and len(server.bodies) == 1

    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    screen = make_screen("jev", mode="enforce", state_dir=tmp_path / "k", allow_egress="typesafe",
                         shadow_evidence=EVIDENCE)
    assert screen is not None
    r = screen(fixed_input())
    assert (r.action, r.status) == ("PASS", "unavailable:no_key")
    check_differential(r)

    screen = make_screen("jev", mode="enforce", state_dir=tmp_path / "e", shadow_evidence=EVIDENCE)
    assert screen is not None
    r = screen(fixed_input())
    assert (r.action, r.status) == ("PASS", "unavailable:egress_not_acknowledged")
    check_differential(r)


def test_circuit_opens_after_three_consecutive_errors(monkeypatch, tmp_path):
    """C194, C229: the circuit opens after 3 consecutive errors and passes with disabled:circuit."""
    with CaptureServer([(500, b"error")]) as server:
        monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
        screen = make_screen("jev", mode="enforce", state_dir=tmp_path, allow_egress="typesafe",
                             shadow_evidence=EVIDENCE, _base_url=server.url)
        assert screen is not None
        got = [screen(fixed_input()).status for _ in range(4)]
    assert got[:3] == ["error:http_500"] * 3
    assert got[3] == "disabled:circuit"


def test_429_then_200_inside_budget_honors_drop(monkeypatch, tmp_path):
    """C186, C190: a 429 followed by a valid 200 inside the budget is honored as DROP."""
    request = fixed_request(tmp_path)
    payload = response_bytes(request, 0.95)
    with CaptureServer([(429, b"busy"), (200, payload)]) as server:
        monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
        screen = make_screen("jev", mode="enforce", state_dir=tmp_path, allow_egress="typesafe",
                             shadow_evidence=EVIDENCE, _base_url=server.url)
        assert screen is not None
        r = screen(fixed_input())
    assert (r.action, r.status) == ("DROP", "ok")
    assert len(server.bodies) == 2
