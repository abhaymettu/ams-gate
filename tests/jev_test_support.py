"""Synthetic TypeSafe capture servers and fixture transport for the Stage-0b tests. No real network or key is used."""

from __future__ import annotations

import hashlib
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from ams_gate.prescreen import make_screen
from ams_gate.prescreen.jev import MODEL_ID
from ams_gate.prescreen.lock import JEV_FIELDS, SHIP_DECISION_FILE, canonical_json, lock_document, lock_sha256
from ams_gate.prescreen.types import PreScreenInput

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "jev"


def fixed_input() -> PreScreenInput:
    return PreScreenInput(
        candidate_text="def solve(value):\n    return normalize(value)\n",
        parent_text="def solve(value):\n    return value\n",
        diff=(
            "diff --git a/solution.py b/solution.py\n"
            "--- a/solution.py\n"
            "+++ b/solution.py\n"
            "@@ -1,2 +1,2 @@\n"
            " def solve(value):\n"
            "-    return value\n"
            "+    return normalize(value)\n"
        ),
        task_brief="Normalize every input before returning it.",
        kind="code",
        traces=("selection trace: input alpha produced beta",),
    )


def response_for(request: dict[str, Any], score: float, input_tokens: int = 120) -> dict[str, Any]:
    return {
        "model": MODEL_ID,
        "answers": {name: {"type": "noul", "noul": score} for name in request["questions"]},
        "usage": {"input_tokens": input_tokens, "output_tokens": 0},
    }


def response_bytes(request: dict[str, Any], score: float, input_tokens: int = 120) -> bytes:
    return canonical_json(response_for(request, score, input_tokens)).encode("utf-8")


class CaptureServer:
    """A loopback capture server with scripted responses."""

    def __init__(self, responses: list[tuple[int, bytes]] | None = None, delay_s: float = 0.0) -> None:
        self.responses = list(responses or [])
        self.delay_s = delay_s
        self.bodies: list[bytes] = []
        self.headers: list[Any] = []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                n = int(self.headers.get("Content-Length", "0"))
                body = self.rfile.read(n)
                owner.bodies.append(body)
                owner.headers.append(dict(self.headers))
                if owner.delay_s:
                    time.sleep(owner.delay_s)
                idx = min(len(owner.bodies) - 1, len(owner.responses) - 1)
                status, payload = owner.responses[idx] if owner.responses else (200, b"{}")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                if status in (301, 302, 303, 307, 308):
                    self.send_header("Location", "/other")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, fmt: str, *args: Any) -> None:
                del fmt, args

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self) -> CaptureServer:  # noqa: PYI034 - Python 3.10 has no typing.Self
        self.thread.start()
        return self

    def __exit__(self, *args: object) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    @property
    def url(self) -> str:
        host, port = self.server.server_address[:2]
        return f"http://{host}:{port}/v1/systemone"


def dynamic_server(score: float = 0.01) -> CaptureServer:
    """A capture server whose valid synthetic answer mirrors the questions in each request."""
    server = CaptureServer()

    def respond() -> None:
        if server.bodies:
            request = json.loads(server.bodies[-1].decode("utf-8"))
            server.responses[:] = [(200, response_bytes(request, score))]

    original = server.responses
    del original
    server.responses = []
    old_sleep = server.delay_s
    del old_sleep

    # The small indirection below keeps the handler simple: a polling response is installed by the test before use.
    server.respond = respond  # type: ignore[attr-defined]
    return server


def ship_passed(state_dir: str | Path, **fields: Any) -> str:
    """Record ship rule passed for the jev enforce lock these fields build, in state_dir; returns the lock sha."""
    sha = lock_sha256(lock_document("jev", "enforce", **{k: v for k, v in fields.items() if k in JEV_FIELDS}))
    Path(state_dir).mkdir(parents=True, exist_ok=True)
    (Path(state_dir) / SHIP_DECISION_FILE).write_text(json.dumps({"lock_sha256": sha, "ship_rule": "passed"}),
                                                      encoding="utf-8")
    return sha


def shipped_screen(*, state_dir: str | Path, **kw: Any) -> Any:
    """A jev enforce screen whose lock has a passed ship decision (for tests where the ship rule is not under test)."""
    ship_passed(state_dir, **kw)
    return make_screen("jev", mode="enforce", state_dir=state_dir, **kw)


def fixture_lock_sha(mode: str = "enforce") -> str:
    evidence = {"n_good": 29} if mode == "enforce" else {"n_good": 0}
    return lock_sha256(lock_document("jev", mode, shadow_evidence=evidence))


class FixtureTransport:
    """Offline transport replaying clearly labelled synthetic fixtures keyed by the store request hash."""

    def __init__(self, lock_sha: str, root: Path = FIXTURES) -> None:
        self.lock_sha = lock_sha
        self.root = Path(root)
        self.calls = 0

    def __call__(self, url: str, body: bytes, key: str, timeout_s: float) -> tuple[int, dict[str, str], bytes]:
        del url, key, timeout_s
        self.calls += 1
        request_hash = hashlib.sha256((self.lock_sha + "\n" + body.decode("utf-8")).encode("utf-8")).hexdigest()
        path = self.root / f"{request_hash}.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        assert doc["synthetic"] is True and doc["request_hash"] == request_hash
        return 200, {}, canonical_json(doc["response"]).encode("utf-8")
