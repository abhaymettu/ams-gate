"""Claude Haiku 5.5 through `claude -p` with the STATEMENT flags, at most 8 calls in flight, every call logged.

Log line (results/logs/<ARM>/<file>.jsonl): ts, arm, kind, run, candidate (sha256[:12] of the instruction),
prompt_sha (sha256[:12] of the full prompt), case, seed (replicate label), output, score, secs, attempts.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

FLAGS = ["--model", "claude-haiku-5-5", "--output-format", "json", "--max-turns", "1", "--tools", "",
         "--setting-sources", ""]
MAX_IN_FLIGHT = 8
RETRY_WAIT_S = (15, 60, 180, 600)
QUOTA_FILE = Path.home() / ".local" / "state" / "quota-watch" / "latest.txt"
QUOTA_FLOOR = 15  # percent of the week left, either Claude account
EXEC_CWD_ENV = "AMS_GATE_EXEC_CWD"  # an empty folder: claude -p runs there, away from any project files
# The task model sees only Claude Code's stock prompt: no CLAUDE.md files and no auto-memory index of the account.
CLEAN_ENV = {"CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}


def sha12(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


class ExecutorError(RuntimeError):
    pass


class Executor:
    def __init__(self, max_in_flight: int = MAX_IN_FLIGHT) -> None:
        self._slots = threading.BoundedSemaphore(max_in_flight)
        self._lock = threading.Lock()
        self.cwd = os.environ.get(EXEC_CWD_ENV) or None
        self.calls = 0
        self.busy_s = 0.0
        self.t0 = time.time()

    def _once(self, text: str) -> str:
        # the prompt goes on stdin: as an argument, an evolved instruction starting with "-" would parse as a flag
        proc = subprocess.run(["claude", "-p", *FLAGS], input=text, capture_output=True, text=True, cwd=self.cwd,
                              env={**os.environ, **CLEAN_ENV}, timeout=600, check=False)
        try:
            doc = json.loads(proc.stdout)
        except json.JSONDecodeError:
            raise ExecutorError(f"exit {proc.returncode}: {(proc.stderr or proc.stdout)[-300:]}") from None
        if proc.returncode != 0 or doc.get("is_error") or not isinstance(doc.get("result"), str):
            raise ExecutorError(f"exit {proc.returncode}: {str(doc.get('result'))[-300:]}")
        return doc["result"]

    def complete(self, text: str) -> tuple[str, float, int]:
        """(output, seconds, attempts); retries with backoff, then raises ExecutorError."""
        out, attempt = "", 0
        with self._slots:
            start = time.time()
            for attempt, wait in enumerate((*RETRY_WAIT_S, None), start=1):
                try:
                    out = self._once(text)
                    break
                except (ExecutorError, subprocess.TimeoutExpired) as e:
                    if wait is None:
                        raise ExecutorError(f"failed after {attempt} attempts: {e}") from e
                    time.sleep(wait)
            secs = time.time() - start
        with self._lock:
            self.calls += 1
            self.busy_s += secs
        return out, secs, attempt

    def throughput(self) -> float:
        """Completed calls per minute since this executor started."""
        return self.calls / max(1e-9, (time.time() - self.t0) / 60)


class CallLog:
    """Append-only jsonl, one line per call, safe across threads."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def write(self, **row: Any) -> None:
        row = {"ts": round(time.time(), 3), **row}
        with self._lock, self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, sort_keys=True) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def quota_left() -> dict[str, int]:
    """Week percent left per Claude account (acct1, acct2) from quota-watch; {} when unreadable."""
    try:
        text = QUOTA_FILE.read_text(encoding="utf-8")
    except OSError:
        return {}
    out = {}
    for m in re.finditer(r"^(acct\d+):.*?\), week (\d+)% left", text, flags=re.MULTILINE):
        out[m.group(1)] = int(m.group(2))
    return out


def under_quota_floor(left: dict[str, int]) -> bool:
    return any(v < QUOTA_FLOOR for v in left.values())


class QuotaWatch:
    """Reads quota-watch now and every 30 minutes; each reading is logged."""

    def __init__(self, log: CallLog, every_s: float = 1800.0) -> None:
        self.log = log
        self.every_s = every_s
        self.low = False
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def check(self, executor: Executor | None = None) -> bool:
        left = quota_left()
        self.low = self.low or under_quota_floor(left)
        self.log.write(kind="quota", left=left, low=self.low,
                       calls=executor.calls if executor else None,
                       calls_per_min=round(executor.throughput(), 3) if executor else None)
        return self.low

    def start(self, executor: Executor) -> QuotaWatch:
        self._executor = executor
        self.check(executor)
        self._thread.start()
        return self

    def _run(self) -> None:
        while not self._stop.wait(self.every_s):
            self.check(self._executor)

    def stop(self) -> None:
        self._stop.set()
        self.check(self._executor)


class LocalExecutor:
    """A local model behind an OpenAI-compatible `llama-server` (STATEMENT Common): POST {url}/v1/chat/completions,
    temperature 0.7, the replicate label passed as the sampling seed. The GGUF's sha256 is recorded; a `<think>`
    block a reasoning model prints before its answer is dropped from the scored output. Starts no server."""

    TEMPERATURE = 0.7

    def __init__(self, url: str, *, gguf: Path | None = None, gguf_sha256: str | None = None,
                 max_in_flight: int = MAX_IN_FLIGHT, timeout_s: float = 600.0) -> None:
        if (gguf is None) == (gguf_sha256 is None):
            raise ValueError("give exactly one of gguf (a local file to hash) or gguf_sha256")
        self.url = url.rstrip("/")
        self.gguf_sha256 = gguf_sha256 or file_sha256(Path(gguf))  # type: ignore[arg-type]
        self.timeout_s = timeout_s
        self._slots = threading.BoundedSemaphore(max_in_flight)
        self._lock = threading.Lock()
        self.calls = 0
        self.busy_s = 0.0
        self.t0 = time.time()

    def request(self, text: str, seed: int) -> dict:
        return {"messages": [{"role": "user", "content": text}], "temperature": self.TEMPERATURE, "seed": int(seed)}

    def _once(self, text: str, seed: int) -> str:
        import urllib.error
        import urllib.request

        body = json.dumps(self.request(text, seed)).encode("utf-8")
        req = urllib.request.Request(f"{self.url}/v1/chat/completions", data=body,
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                doc = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise ExecutorError(f"local model: {e}") from None
        try:
            out = doc["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise ExecutorError(f"local model: unexpected reply {str(doc)[-300:]}") from None
        if not isinstance(out, str):
            raise ExecutorError("local model: content is not text")
        return strip_think(out)

    def complete(self, text: str, seed: int = 0) -> tuple[str, float, int]:
        """(output, seconds, attempts); retries with backoff, then raises ExecutorError."""
        out, attempt = "", 0
        with self._slots:
            start = time.time()
            for attempt, wait in enumerate((*RETRY_WAIT_S, None), start=1):
                try:
                    out = self._once(text, seed)
                    break
                except ExecutorError as e:
                    if wait is None:
                        raise ExecutorError(f"failed after {attempt} attempts: {e}") from e
                    time.sleep(wait)
            secs = time.time() - start
        with self._lock:
            self.calls += 1
            self.busy_s += secs
        return out, secs, attempt

    def throughput(self) -> float:
        return self.calls / max(1e-9, (time.time() - self.t0) / 60)


_THINK = re.compile(r"^\s*<think>.*?</think>\s*", re.DOTALL)


def strip_think(text: str) -> str:
    return _THINK.sub("", text, count=1)


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()
