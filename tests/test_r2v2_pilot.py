"""R2-v2b pilots (STATEMENT R2-v2b) and the local-model executor (STATEMENT Common)."""

from __future__ import annotations

import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import ClassVar

import pytest

from bench.r1r2 import data, pilot_v2
from bench.r1r2.executor import LocalExecutor, strip_think


def test_task_order_is_statement_order() -> None:
    assert pilot_v2.TASK_ORDER[:6] == data.TASKS
    assert list(pilot_v2.OTHER_TASKS) == sorted(pilot_v2.OTHER_TASKS) and len(pilot_v2.OTHER_TASKS) == 21
    assert len(set(pilot_v2.TASK_ORDER)) == 27


@pytest.fixture
def bbh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "bbh"
    root.mkdir()
    for task in pilot_v2.TASK_ORDER:
        exs = [{"input": f"{task} q{i}", "target": f"a{i}"} for i in range(40)]
        (root / f"{task}.json").write_text(json.dumps({"examples": exs}), encoding="utf-8")
    monkeypatch.setenv(data.BBH_ENV, str(root))
    return root


class Fake:
    """Answers right on the first `right[task]` of the 30 pilot questions."""

    def __init__(self, right: dict[str, int]) -> None:
        self.right = right
        self.calls = 0
        self.lock = threading.Lock()

    def complete(self, text: str):
        q = text.split("\n\n", 1)[1]
        task, i = q.rsplit(" q", 1)
        with self.lock:
            self.calls += 1
        assert text.startswith(data.SEED_INSTRUCTION + "\n\n")
        return (f"a{i}" if int(i) < self.right.get(task, 0) else "wrong"), 0.01, 1

    def throughput(self) -> float:
        return 0.0


def test_haiku_reuses_r1_six_then_pilots_in_order_until_three(bbh: Path, tmp_path: Path) -> None:
    order = pilot_v2.OTHER_TASKS
    right = {order[0]: 30, order[1]: 12, order[2]: 3, order[3]: 21, order[4]: 15}  # 1.0, 0.4, 0.1, 0.7, 0.5
    ex = Fake(right)
    doc = pilot_v2.pilot_v2(ex, pilot_v2.HAIKU, log_dir=tmp_path / "R2v2")
    # R1's log: only dyck_languages (0.567) qualifies; then 0.4 and 0.7 (inclusive band) complete the three.
    assert doc["tasks"] == ["dyck_languages", order[1], order[3]]
    assert ex.calls == 4 * 30  # R1's six cost nothing; the walk stops after the third qualifier
    assert [t["source"] for t in doc["table"][:6]] == ["results/logs/R1/pilot.jsonl"] * 6
    assert doc["table"][6]["accuracy"] == 1.0 and not doc["table"][6]["qualifies"]
    rows = [json.loads(x) for x in (tmp_path / "R2v2" / "pilot.jsonl").read_text().splitlines()]
    assert rows[0]["kind"] == "code" and "code_tree" in rows[0]
    calls = [r for r in rows if r["kind"] == "pilot"]
    assert len(calls) == 120 and {r["seed"] for r in calls} == {0} and {r["model"] for r in calls} == {pilot_v2.HAIKU}
    again = Fake(right)
    assert pilot_v2.pilot_v2(again, pilot_v2.HAIKU, log_dir=tmp_path / "R2v2")["tasks"] == doc["tasks"]
    assert again.calls == 0  # resumes from the log
    saved = json.loads((tmp_path / "R2v2" / "pilot_tasks.json").read_text())
    assert saved[pilot_v2.HAIKU]["tasks"] == doc["tasks"]


def test_fewer_than_three_qualify_states_what_qualified(bbh: Path, tmp_path: Path) -> None:
    doc = pilot_v2.pilot_v2(Fake({}), pilot_v2.HAIKU, log_dir=tmp_path / "R2v2")
    assert doc["tasks"] == ["dyck_languages"] and len(doc["table"]) == 27


class Handler(BaseHTTPRequestHandler):
    seen: ClassVar[list[dict]] = []

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Handler.seen.append({"path": self.path, **body})
        out = {"choices": [{"message": {"content": "<think>\nhmm\n</think>\n\na1"}}]}
        raw = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *args) -> None:
        pass


def test_local_executor_temperature_seed_sha_and_think_strip(tmp_path: Path) -> None:
    gguf = tmp_path / "m.gguf"
    gguf.write_bytes(b"weights")
    srv = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        ex = LocalExecutor(f"http://127.0.0.1:{srv.server_port}/", gguf=gguf)
        assert ex.gguf_sha256 == hashlib.sha256(b"weights").hexdigest()
        out, _, attempts = ex.complete("hello", seed=7)
        assert out == "a1" and attempts == 1
        req = Handler.seen[-1]
        assert req["path"] == "/v1/chat/completions" and req["temperature"] == 0.7 and req["seed"] == 7
        assert req["messages"] == [{"role": "user", "content": "hello"}]
    finally:
        srv.shutdown()
    with pytest.raises(ValueError):
        LocalExecutor("http://x")
    assert strip_think("plain") == "plain"
