"""Subprocess execution and caching for AC candidate code.

Candidates run under `python -I` in a fresh temporary directory with a minimal environment. CPU and memory limits are
set with `resource` where the platform offers them. Network access is blocked in user space by patching `socket` in
the child before the candidate is exec'd; that is the documented limit. This is a bench harness, not a kernel sandbox:
candidate code that deliberately reloads or bypasses the patched module can escape the network block.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import pickle
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

TIMEOUT_S = 2.0
MEMORY_BYTES = 256 * 1024 * 1024
CHUNK_SIZE = 30


@dataclass(frozen=True)
class ScoreJob:
    source: str
    family: int
    seed: int
    value: Any
    expected: str


@dataclass(frozen=True)
class ScoreResult:
    output: str | None
    failure: str | None
    score: int

    @property
    def shown(self) -> str:
        """The output string, or the failure marker when execution did not produce one."""
        return self.output if self.output is not None else f"<{self.failure or 'error'}>"


def source_sha256(source: str) -> str:
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def _pack(value: Any) -> str:
    return base64.b64encode(pickle.dumps(value, protocol=4)).decode("ascii")


_RUNNER = r'''
import base64
import json
import pickle
import signal
import sys

try:
    import resource
except ImportError:
    resource = None

try:
    import errno
    import socket

    def _denied(*args, **kwargs):
        raise OSError(errno.ENETUNREACH, "network disabled in AC sandbox")

    def _connect_ex(*args, **kwargs):
        return errno.ENETUNREACH

    socket.socket.connect = _denied
    socket.socket.connect_ex = _connect_ex
    socket.create_connection = _denied
    socket.getaddrinfo = _denied
except Exception:
    pass


class InputTimeout(Exception):
    pass


def _alarm(signum, frame):
    raise InputTimeout()


def main():
    payload = json.loads(sys.stdin.read())
    jobs = payload["jobs"]
    timeout = float(payload["timeout"])
    if resource is not None:
        cpu = int(timeout * len(jobs) + 3)
        mem = int(payload["memory"])
        for name, value in (("RLIMIT_CPU", (cpu, cpu + 1)), ("RLIMIT_AS", (mem, mem))):
            if hasattr(resource, name):
                try:
                    resource.setrlimit(getattr(resource, name), value)
                except (OSError, ValueError):
                    pass
    if hasattr(signal, "setitimer"):
        signal.signal(signal.SIGALRM, _alarm)
    out = []
    for job in jobs:
        result = {"index": job["index"], "output": None, "failure": None}
        try:
            ns = {"__name__": "ac_candidate"}
            try:
                exec(compile(job["source"], "candidate.py", "exec"), ns)
            except BaseException as exc:
                raise RuntimeError("invalid_source:" + type(exc).__name__) from exc
            fn = ns.get("solve")
            if not callable(fn):
                raise RuntimeError("missing_function")
            value = pickle.loads(base64.b64decode(job["value"].encode("ascii")))
            try:
                if hasattr(signal, "setitimer"):
                    signal.setitimer(signal.ITIMER_REAL, timeout)
                try:
                    answer = fn(value)
                finally:
                    if hasattr(signal, "setitimer"):
                        signal.setitimer(signal.ITIMER_REAL, 0.0)
            except InputTimeout:
                raise RuntimeError("timeout") from None
            except BaseException as exc:
                raise RuntimeError("exception:" + type(exc).__name__) from exc
            if not isinstance(answer, str):
                raise RuntimeError("wrong_type:" + type(answer).__name__)
            result["output"] = answer
        except RuntimeError as exc:
            result["failure"] = str(exc)
        except BaseException as exc:
            result["failure"] = "runner:" + type(exc).__name__
        out.append(result)
    sys.stdout.write(json.dumps({"results": out}))


try:
    main()
except BaseException as exc:
    sys.stdout.write(json.dumps({"fatal": "runner:" + type(exc).__name__}))
'''


def _clean_env() -> dict[str, str]:
    keep = ("PATH", "LANG", "LC_ALL", "TMPDIR", "TEMP", "TMP", "SYSTEMROOT", "COMSPEC")
    return {k: os.environ[k] for k in keep if k in os.environ}


def _run_chunk(payload: dict[str, Any], timeout_s: float) -> dict[str, Any]:
    jobs = payload["jobs"]
    wall = timeout_s * len(jobs) + 4.0
    with tempfile.TemporaryDirectory(prefix="ac-sandbox-") as td:
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-c", _RUNNER],
                input=json.dumps(payload),
                capture_output=True,
                text=True,
                cwd=td,
                env=_clean_env(),
                timeout=wall,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return {"fatal": "timeout"}
    if not proc.stdout.strip():
        return {"fatal": f"exit:{proc.returncode}"}
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"fatal": "bad_runner_output"}


def worker_count() -> int:
    try:
        return max(1, int(os.environ.get("HEAVY_CORES", "4") or "4"))
    except ValueError:
        return 4


class Sandbox:
    """Batch scorer with an in-memory cache keyed by `(sha256(source), family, seed)`."""

    def __init__(self, *, workers: int | None = None, timeout_s: float = TIMEOUT_S) -> None:
        self.workers = max(1, workers if workers is not None else worker_count())
        self.timeout_s = float(timeout_s)
        self.cache: dict[tuple[str, int, int], ScoreResult] = {}
        self._lock = threading.Lock()

    def key(self, job: ScoreJob) -> tuple[str, int, int]:
        return source_sha256(job.source), int(job.family), int(job.seed)

    def score_many(self, jobs: list[ScoreJob], *, chunk_size: int = CHUNK_SIZE) -> list[ScoreResult]:
        if not jobs:
            return []
        out: list[ScoreResult | None] = [None] * len(jobs)
        missing: dict[tuple[str, int, int], tuple[str, int, int, Any, str, list[int]]] = {}
        with self._lock:
            for i, job in enumerate(jobs):
                key = self.key(job)
                hit = self.cache.get(key)
                if hit is not None:
                    out[i] = hit
                else:
                    entry = missing.setdefault(key, (job.source, job.family, job.seed, job.value, job.expected, []))
                    entry[5].append(i)
        if missing:
            flat = []
            for key, (source, family, seed, value, expected, positions) in missing.items():
                flat.append({"key": key, "source": source, "family": family, "seed": seed, "value": value,
                             "expected": expected, "positions": positions})
            chunks = [flat[i:i + chunk_size] for i in range(0, len(flat), chunk_size)]

            def one(chunk: list[dict[str, Any]]) -> list[tuple[dict[str, Any], ScoreResult]]:
                payload = {"timeout": self.timeout_s, "memory": MEMORY_BYTES,
                           "jobs": [{"index": j, "source": item["source"], "value": _pack(item["value"])}
                                    for j, item in enumerate(chunk)]}
                doc = _run_chunk(payload, self.timeout_s)
                rows = doc.get("results") if isinstance(doc, dict) else None
                by_index = {int(r["index"]): r for r in rows or [] if isinstance(r, dict) and "index" in r}
                ans = []
                for j, item in enumerate(chunk):
                    row = by_index.get(j)
                    if row is None:
                        res = ScoreResult(None, str(doc.get("fatal", "worker_error") if isinstance(doc, dict) else "worker_error"), 0)
                    else:
                        output = row.get("output") if isinstance(row.get("output"), str) else None
                        failure = row.get("failure") if isinstance(row.get("failure"), str) else None
                        if output is None and failure is None:
                            failure = "wrong_type:non_string_json"
                        res = ScoreResult(output, failure, int(output == item["expected"]))
                    ans.append((item, res))
                return ans

            with ThreadPoolExecutor(max_workers=min(self.workers, len(chunks))) as pool:
                for chunk_results in pool.map(one, chunks):
                    with self._lock:
                        for item, res in chunk_results:
                            self.cache[item["key"]] = res
                            for pos in item["positions"]:
                                out[pos] = res
        return [r if r is not None else ScoreResult(None, "cache_error", 0) for r in out]

    def score_one(self, job: ScoreJob) -> ScoreResult:
        return self.score_many([job])[0]


def score_many(jobs: list[ScoreJob], *, workers: int | None = None) -> list[ScoreResult]:
    """Stateless convenience wrapper; callers that repeat parents should keep one Sandbox for its cache."""
    return Sandbox(workers=workers).score_many(jobs)
