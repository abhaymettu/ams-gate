"""Raw-socket transport faults: a slow body is cut at the wall clock, and malformed HTTP is a counted error."""

from __future__ import annotations

import json
import socket
import threading
import time
import urllib.error

import pytest

from ams_gate.prescreen import make_screen, run_screen
from ams_gate.prescreen.types import PreScreenInput

BODY = json.dumps({"model": "jev-1.14.0", "answers": {"degenerate": {"type": "noul", "noul": 0.99},
                                                      "answer_leak": {"type": "noul", "noul": 0.1}},
                   "usage": {"input_tokens": 10, "output_tokens": 0}}).encode()


def _serve(handler):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(8)

    def loop() -> None:
        while True:
            try:
                c, _ = s.accept()
            except OSError:
                return
            threading.Thread(target=handler, args=(c,), daemon=True).start()

    threading.Thread(target=loop, daemon=True).start()
    return s, f"http://127.0.0.1:{s.getsockname()[1]}/v1/systemone"


def _read_request(c) -> None:
    data = b""
    while b"\r\n\r\n" not in data:
        data += c.recv(65536)
    head, rest = data.split(b"\r\n\r\n", 1)
    n = int(next(x for x in head.split(b"\r\n") if x.lower().startswith(b"content-length")).split(b":")[1])
    while len(rest) < n:
        rest += c.recv(65536)


def _drip(c) -> None:
    _read_request(c)
    c.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n" % len(BODY))
    for i in range(len(BODY)):
        try:
            c.sendall(BODY[i:i + 1])
            time.sleep(0.03)
        except OSError:
            break
    c.close()


def _badline(c) -> None:
    _read_request(c)
    c.sendall(b"NOT-HTTP garbage\r\n\r\n")
    c.close()


def _screen(url, tmp_path, timeout_s):
    return make_screen("jev", mode="shadow", state_dir=tmp_path, allow_egress="typesafe", _base_url=url,
                       timeout_s=timeout_s)


def test_slow_drip_body_is_cut_at_the_wall_clock(tmp_path, monkeypatch) -> None:
    """C191: the timeout bounds the whole call, body included; a body dripped byte by byte cannot hold the gate."""
    monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
    s, url = _serve(_drip)
    try:
        t0 = time.monotonic()
        r = run_screen(_screen(url, tmp_path, 0.5), PreScreenInput(candidate_text="child", parent_text="parent"))
        wall = time.monotonic() - t0
    finally:
        s.close()
    assert r.action == "PASS" and r.status == "error:timeout"
    assert wall < 1.5


def test_malformed_http_is_a_counted_jev_error_that_opens_the_circuit(tmp_path, monkeypatch) -> None:
    """C191, C194: a bad status line is a Stage-0b network error with the lock stamped, and three in a row open the
    circuit."""
    monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
    s, url = _serve(_badline)
    scr = _screen(url, tmp_path, 3.0)
    try:
        out = [run_screen(scr, PreScreenInput(candidate_text=f"child {i}", parent_text="parent")) for i in range(5)]
    finally:
        s.close()
    assert all(r.action == "PASS" for r in out)
    assert out[0].stage == "jev" and out[0].status == "error:network" and out[0].lock_sha
    assert out[-1].status == "disabled:circuit"


def test_error_body_read_obeys_the_wall_clock(monkeypatch):
    """C186, I13: a non-200 response that drips its body is cut at the call's deadline like a 200 body."""
    import io

    from ams_gate.prescreen import jev

    class Drip(io.RawIOBase):
        left = 15  # 3 s of body at one byte per 0.2 s

        def readable(self):
            return True

        def readinto(self, b):
            if Drip.left == 0:
                return 0
            Drip.left -= 1
            time.sleep(0.2)
            b[:1] = b"x"
            return 1

    def opener_open(self, req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 500, "err", {}, io.BufferedReader(Drip(), buffer_size=1))

    monkeypatch.setattr(urllib.request.OpenerDirector, "open", opener_open)
    t0 = time.monotonic()
    with pytest.raises(jev.JevTimeoutError):
        jev._urllib_transport("https://example.invalid/v1", b"{}", "k", 0.5)
    assert time.monotonic() - t0 < 1.5
