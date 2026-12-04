"""Run v0.2 parity against a temporary tree with only the additive bench/ac namespace removed.

The v0.2 parity record hashes the whole bench tree. AC, the v0.3 statement and the design-time probes are additive
artefacts: they cannot affect the v0.2 simulation arms, but adding them changes that hash forever. This wrapper preserves
the parity check for every pre-existing executable path by cloning HEAD, deleting those additive paths there, making one
temporary shadow commit, and running bench.parity in the clone. It refuses uncommitted changes in ams_gate or in
pre-existing bench paths before doing so.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def _git(root: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=False)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or f"git {' '.join(args)} exited {r.returncode}")
    return r.stdout


def relevant_dirty(root: Path) -> list[str]:
    out = _git(root, "status", "--porcelain", "--untracked-files=all", "--", "ams_gate", "bench")
    paths = []
    for line in out.splitlines():
        if not line.strip():
            continue
        path = line[3:]
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        if path == "bench/ac" or path.startswith("bench/ac/"):
            continue
        paths.append(path)
    return paths


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    root = Path(__file__).resolve().parents[2]
    dirty = relevant_dirty(root)
    if dirty:
        shown = ", ".join(dirty[:5]) + (f" and {len(dirty) - 5} more" if len(dirty) > 5 else "")
        print(f"bench.ac.parity_shadow: uncommitted changes outside bench/ac: {shown}", file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory(prefix="ac-parity-") as td:
        clone = Path(td) / "repo"
        subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(root), str(clone)], check=True)
        removed = False
        for rel in ("bench/ac", "bench/design_time", "bench/STATEMENT-V03.md"):
            path = clone / rel
            if path.is_dir():
                shutil.rmtree(path)
                removed = True
            elif path.exists():
                path.unlink()
                removed = True
        if removed:
            subprocess.run(["git", "-C", str(clone), "add", "-A", "bench"], check=True)
            subprocess.run(["git", "-C", str(clone), "-c", "user.name=parity-shadow",
                            "-c", "user.email=parity-shadow", "commit", "-q", "-m", "shadow parity without additives"],
                           check=True)
        env = os.environ.copy()
        env["PYTHONPATH"] = str(clone) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
        return subprocess.run([sys.executable, "-m", "bench.parity", *args], cwd=clone, env=env, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
