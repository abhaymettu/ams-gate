"""I11 response store: keyed replay, no state at rest, atomic files and the spend cap."""

from __future__ import annotations

import json
import socket

from jev_test_support import CaptureServer, fixed_input, response_bytes

from ams_gate.prescreen import PreScreenInput, make_screen
from ams_gate.prescreen.jev import prepare_request
from ams_gate.prescreen.lock import canonical_json, lock_document, lock_sha256
from ams_gate.prescreen.store import PRICE_PER_INPUT_TOKEN, request_key

EVIDENCE = {"n_good": 29, "ship_rule": "passed"}


def fixed_request(tmp_path):
    doc = lock_document("jev", "enforce", shadow_evidence=EVIDENCE)
    request, _, _ = prepare_request(fixed_input(), doc, tmp_path)
    assert request is not None
    return request


def test_replay_hits_store_with_zero_network_calls(monkeypatch, tmp_path):
    """C195: a stored answer is reused and reported with status ok and cached."""
    request = fixed_request(tmp_path)
    with CaptureServer([(200, response_bytes(request, 0.95))]) as server:
        monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
        screen = make_screen("jev", mode="enforce", state_dir=tmp_path, allow_egress="typesafe",
                             shadow_evidence=EVIDENCE, _base_url=server.url)
        assert screen is not None
        first = screen(fixed_input())
    assert first.action == "DROP" and not first.cached and len(server.bodies) == 1

    def connect(self, address):
        raise OSError("network forbidden")

    monkeypatch.setattr(socket.socket, "connect", connect)
    second = screen(fixed_input())
    assert (second.action, second.status, second.cached) == ("DROP", "ok", True)

    # C181, C185: a replay needs no key and no spend headroom, so recorded answers rescore offline (CI)
    monkeypatch.delenv("TYPESAFE_API_KEY")
    third = screen(fixed_input())
    assert (third.action, third.status, third.cached) == ("DROP", "ok", True)


def test_parent_and_traces_are_part_of_store_key(monkeypatch, tmp_path):
    """C182: another parent or other traces is another store key."""
    request = fixed_request(tmp_path)
    with CaptureServer([(200, response_bytes(request, 0.01))]) as server:
        monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
        screen = make_screen("jev", mode="enforce", state_dir=tmp_path, allow_egress="typesafe",
                             shadow_evidence=EVIDENCE, _base_url=server.url)
        assert screen is not None
        base = fixed_input()
        screen(base)
        screen(PreScreenInput(base.candidate_text, "different parent", base.diff, base.task_brief, base.kind,
                              traces=base.traces))
        screen(PreScreenInput(base.candidate_text, base.parent_text, base.diff, base.task_brief, base.kind,
                              traces=("different trace",)))
    assert len(server.bodies) == 3


def test_store_holds_no_state_text_and_no_temp_files(monkeypatch, tmp_path):
    """C183, C184: entries hold the response and request hash only, and writes leave no temp files."""
    request = fixed_request(tmp_path)
    with CaptureServer([(200, response_bytes(request, 0.95))]) as server:
        monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
        screen = make_screen("jev", mode="enforce", state_dir=tmp_path, allow_egress="typesafe",
                             shadow_evidence=EVIDENCE, _base_url=server.url)
        assert screen is not None
        screen(fixed_input())
    store = tmp_path / "prescreen" / "store"
    entries = list(store.glob("*.json"))
    assert len(entries) == 1
    doc = json.loads(entries[0].read_text(encoding="utf-8"))
    assert set(doc) == {"request_hash", "response"}
    raw = entries[0].read_text(encoding="utf-8")
    for text in (fixed_input().candidate_text, fixed_input().parent_text, fixed_input().diff or "", fixed_input().traces[0]):
        assert text not in raw
    assert list(store.glob("*.tmp")) == []


def test_spend_cap_stops_later_sends(monkeypatch, tmp_path):
    """C196: reaching the spend cap is a hard stop that PASSes with unavailable:spend_cap."""
    request = fixed_request(tmp_path)
    cap = 120 * PRICE_PER_INPUT_TOKEN
    with CaptureServer([(200, response_bytes(request, 0.95, input_tokens=120))]) as server:
        monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
        screen = make_screen("jev", mode="enforce", state_dir=tmp_path, allow_egress="typesafe",
                             shadow_evidence=EVIDENCE, spend_cap_usd=cap, _base_url=server.url)
        assert screen is not None
        assert screen(fixed_input()).status == "ok"
        changed = fixed_input().__dict__ | {"candidate_text": "def solve(value):\n    return other(value)\n",
                                            "diff": "+    return other(value)\n"}
        second = screen(PreScreenInput(**changed))
    assert (second.action, second.status) == ("PASS", "unavailable:spend_cap")
    assert len(server.bodies) == 1


def test_store_key_contains_lock_and_canonical_request(tmp_path):
    """C182: the store key is a hash of the lock SHA and the canonical request."""
    request = fixed_request(tmp_path)
    doc = lock_document("jev", "enforce", shadow_evidence=EVIDENCE)
    want = request_key(lock_sha256(doc), canonical_json(request))
    assert len(want) == 64 and want != canonical_json(request)


def test_response_store_is_per_lock_and_keys_cover_lock_and_request(monkeypatch, tmp_path):
    """C182, C239: another lock (here another tau) never reuses a stored answer, and the key covers lock and request."""
    request = fixed_request(tmp_path)
    assert request_key("a" * 64, canonical_json(request)) != request_key("b" * 64, canonical_json(request))
    assert request_key("a" * 64, canonical_json(request)) != request_key("a" * 64, canonical_json({**request, "model": "x"}))
    with CaptureServer([(200, response_bytes(request, 0.01))]) as server:
        monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
        for tau in (0.90, 0.91):
            screen = make_screen("jev", state_dir=tmp_path, allow_egress="typesafe", tau=tau, _base_url=server.url)
            assert screen is not None
            r = screen(fixed_input())
            assert r.status == "ok" and not r.cached
        assert len(server.bodies) == 2
        again = make_screen("jev", state_dir=tmp_path, allow_egress="typesafe", tau=0.91, _base_url=server.url)
        assert again is not None and again(fixed_input()).cached is True
