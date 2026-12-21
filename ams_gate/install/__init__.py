"""Installer (DESIGN 5.2): `ams-gate doctor | init | verify | selftest | uninstall`.

Every command prints one human summary on stderr and one JSON document on stdout. Exit codes: 0 ok, 1 refused or
failed check, 2 usage error.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import shutil
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, cast

from ams_gate.contracts import InstalledFile, InstallManifest

__all__ = ["cli_doctor", "cli_init", "cli_selftest", "cli_uninstall", "cli_verify", "detect", "entry_files"]

STATE_DIR = ".ams-gate"
MANIFEST = f"{STATE_DIR}/manifest.json"
GIT_SOURCE = "git+https://github.com/abhaymettu/ams-gate"
SKILL_PATH = ".claude/skills/ams-gate/SKILL.md"
AGENTS_PATH = "AGENTS.md"
BEGIN, END = "<!-- ams-gate:begin -->", "<!-- ams-gate:end -->"

# The five instruction lines every entry file carries, verbatim.
INSTRUCTIONS = (
    "1. Run `ams-gate doctor .` (missing? `uv tool install " + GIT_SOURCE + "`) and read the plan it prints.\n"
    "2. At each accept step it names, apply the one-line patch it prints there and change nothing else.\n"
    "3. Run `ams-gate selftest`; it must exit 0.\n"
    "4. Run this repo's own tests.\n"
    "5. If any step fails, revert your patch.\n"
)
SKILL_TEXT = (
    "---\n"
    "name: ams-gate\n"
    "description: \"Use when this repo's self-improving loop (GEPA, Harness², hill-climb, any eval loop) accepts a candidate: gate that accept step with ams-gate so only gains that replicate on fresh cases are kept.\"\n"
    "---\n\n"
    "# ams-gate\n\n" + INSTRUCTIONS
)
AGENTS_BLOCK = f"{BEGIN}\n## ams-gate: keep only the gains that replicate\n\n{INSTRUCTIONS}{END}\n"

HOSTS = ("claude-code", "codex", "opencode", "cursor", "generic")
MARKERS: dict[str, tuple[str, ...]] = {
    "claude-code": (".claude/", "CLAUDE.md"),
    "codex": (".codex/",),
    "opencode": ("opencode.json",),
    "cursor": (".cursor/rules/",),
    "generic": ("AGENTS.md",),
}
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "site-packages", "__pycache__", STATE_DIR, ".tox", "dist",
             "build"}
MAX_SCAN_FILES, MAX_SCAN_BYTES = 5000, 1_000_000

PATCHES: dict[str, str] = {
    "gepa": ("acceptance_criterion=AmsGateAcceptance(evaluate, confirm, seed=<this call's seed>, family=family, selection_examples=[*train, *val]),"
             "  # from ams_gate.integrations.gepa import AmsGateAcceptance"),
    "harness2": "from ams_gate.integrations import harness2 as _ag; _ag.patch(evaluate=evaluate, cases=confirm_cases, family=family)",
    "hill-climb": ("if <this condition> and (<candidate score> := confirmed_score(evaluate, confirm_cases, <incumbent score>, "
                   "<candidate score>, parent=<incumbent>, child=<candidate>, "
                   "family=family, selected_on=(<cases the score came from>, <their seed>))) is not None:"
                   "  # from ams_gate.integrations.hillclimb import confirmed_score"),
}
HARNESS2_RUNS = {"run_domain", "run_task", "run_sweep"}


class Refused(Exception):
    """A command refused to act; the message says why and nothing was written."""


# ---------------------------------------------------------------------------------------------------- helpers


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _emit(human: str, doc: dict[str, Any], code: int) -> int:
    print(human, file=sys.stderr)
    print(json.dumps(doc, sort_keys=True))
    return code


class _Exit(Exception):
    """argparse finished (help printed: code 0) or rejected the arguments (code 2)."""

    def __init__(self, code: int):
        self.code = code


def _parse(cmd: str, argv: list[str], *, repo: bool = True, force: bool = False,
           pilot: bool = False) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog=f"ams-gate {cmd}")
    if repo:
        p.add_argument("repo", nargs="?", default=".", help="repository root (default: .)")
    if pilot:
        p.add_argument("--pilot", metavar="FILE", help="pilot or history EvalRecord JSONL: write the proposed outcome "
                       "type to .ams-gate/config.json (DESIGN-V02 4.1)")
        p.add_argument("--cases", metavar="FILE", help="the host adapter's confirm split, one case id per line: "
                       "written to .ams-gate/confirm_cases.txt, the default --cases of `ams-gate run` (11.1)")
    if force:
        p.add_argument("--force", action="store_true", help="remove files even when their hash changed since init")
    try:
        return p.parse_args(argv)
    except SystemExit as e:
        raise _Exit(0 if e.code == 0 else 2) from None


def _returns_code(fn):
    """`cli_<cmd>(argv) -> int` like `cli_run`: argparse's exits become exit codes, never SystemExit."""
    import functools

    @functools.wraps(fn)
    def wrapper(argv: list[str]) -> int:
        try:
            return fn(argv)
        except _Exit as e:
            return e.code

    return wrapper


def _root(arg: str) -> Path:
    root = Path(arg).expanduser().resolve()
    if not root.is_dir():
        raise Refused(f"{arg} is not a directory")
    return root


def _inside(root: Path, rel: str) -> Path:
    """`root/rel`, refusing absolute paths, `..` escapes and symlinks anywhere under the root."""
    if Path(rel).is_absolute() or ".." in Path(rel).parts:
        raise Refused(f"path {rel!r} leaves the repository")
    path = root / rel
    cur = root
    for part in Path(rel).parts:
        cur = cur / part
        if cur.is_symlink():
            raise Refused(f"{cur.relative_to(root)} is a symlink; ams-gate never writes through links")
    return path


def _read_manifest(root: Path) -> InstallManifest | None:
    path = _inside(root, MANIFEST)
    if not path.is_file():
        return None
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        files = [InstalledFile(**f) for f in d["files"]]
        return InstallManifest(d["ams_gate_version"], d["host"], d["root"], files)
    except (ValueError, KeyError, TypeError) as e:
        raise Refused(f"{MANIFEST} is unreadable ({type(e).__name__}: {e})") from e


def _version() -> str:
    from ams_gate import __version__

    return __version__


# ---------------------------------------------------------------------------------------------------- detection


def detect(root: Path) -> list[str]:
    """Agent harnesses present in `root`, in priority order; `["generic"]` when no marker is found."""
    found = [h for h in HOSTS if any((root / m.rstrip("/")).is_dir() if m.endswith("/") else (root / m).is_file()
                                     for m in MARKERS[h])]
    return found or ["generic"]


def _python_files(root: Path):
    n = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.endswith(".egg-info"))
        for name in sorted(filenames):
            if name.endswith(".py"):
                n += 1
                if n > MAX_SCAN_FILES:
                    return
                yield Path(dirpath) / name


def _name(node: ast.AST) -> str:
    """Last dotted component of a Name or Attribute, else ""."""
    return node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else ""


def _kind(node: ast.AST, imports: set[str]) -> str | None:
    if isinstance(node, ast.Call):
        name = _name(node.func)
        if name == "optimize" and "gepa" in imports:
            return "gepa"
        if name in HARNESS2_RUNS and "harness2" in imports:
            return "harness2"
    if isinstance(node, ast.If) and isinstance(node.test, ast.Compare) and len(node.test.ops) == 1:
        op, left, right = node.test.ops[0], _name(node.test.left), _name(node.test.comparators[0])
        if isinstance(op, ast.Gt | ast.GtE) and "score" in left.lower() and "best" in right.lower():
            return "hill-climb"
    return None


def accept_steps(root: Path) -> list[dict[str, Any]]:
    """Known accept steps outside tests: GEPA `optimize(...)` calls, Harness² run calls, hill-climb
    `if <score> > <best>:` lines."""
    steps: list[dict[str, Any]] = []
    for path in _python_files(root):
        rel = path.relative_to(root)
        if path.stat().st_size > MAX_SCAN_BYTES or "tests" in rel.parts or path.name.startswith("test_"):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            continue
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                imports.add(node.module.split(".")[0])
        lines = text.splitlines()
        for node in ast.walk(tree):
            kind = _kind(node, imports)
            if kind and isinstance(node, ast.Call | ast.If):
                steps.append({"kind": kind, "file": rel.as_posix(), "line": node.lineno,
                              "code": lines[node.lineno - 1].strip()[:160], "patch": PATCHES[kind]})
    return sorted(steps, key=lambda s: (s["file"], s["line"]))


def entry_files(root: Path, hosts: list[str]) -> list[tuple[str, bytes]]:
    """(relative path, bytes to write) for each entry file the hosts read."""
    out: list[tuple[str, bytes]] = []
    if "claude-code" in hosts:
        out.append((SKILL_PATH, SKILL_TEXT.encode()))
    if set(hosts) & {"codex", "opencode", "cursor", "generic"}:
        agents = _inside(root, AGENTS_PATH)  # containment and symlinks first: never read through a link
        old = agents.read_bytes() if agents.is_file() else b""
        if old:
            sep = b"" if old.endswith(b"\n\n") else (b"\n" if old.endswith(b"\n") else b"\n\n")
            out.append((AGENTS_PATH, old + sep + AGENTS_BLOCK.encode()))
        else:
            out.append((AGENTS_PATH, AGENTS_BLOCK.encode()))
    return out


@dataclass
class _Step:
    path: str
    action: Literal["create", "modify", "skip", "conflict"]
    data: bytes
    reason: str = ""


def _plan(root: Path, hosts: list[str]) -> list[_Step]:
    steps = []
    for rel, data in entry_files(root, hosts):
        target = _inside(root, rel)
        if not target.exists():
            steps.append(_Step(rel, "create", data))
        elif rel == AGENTS_PATH and BEGIN.encode() in target.read_bytes():
            steps.append(_Step(rel, "skip", data, "already carries the ams-gate block"))
        elif rel == AGENTS_PATH and target.is_file():
            steps.append(_Step(rel, "modify", data, "append the ams-gate block; original backed up"))
        else:
            steps.append(_Step(rel, "conflict", data, "exists and ams-gate did not write it; move it aside"))
    return steps


# ---------------------------------------------------------------------------------------------------- commands


@_returns_code
def cli_doctor(argv: list[str]) -> int:
    """Detect harnesses and accept steps; print the plan. Writes nothing."""
    args = _parse("doctor", argv)
    try:
        root = _root(args.repo)
        hosts = detect(root)
        manifest = _read_manifest(root)
        plan = [] if manifest else _plan(root, hosts)
        steps = accept_steps(root)
    except Refused as e:
        return _emit(f"ams-gate doctor: refused: {e}", {"ok": False, "error": str(e)}, 1)
    lines = [f"ams-gate doctor: {root} (hosts: {', '.join(hosts)})"]
    if manifest:
        lines.append(f"installed: {len(manifest.files)} file(s), ams-gate {manifest.ams_gate_version}; "
                     "`ams-gate verify .` checks them")
    else:
        lines.append("plan for `ams-gate init .`:")
        lines += [f"  {s.action:<7}{s.path}" + (f"  ({s.reason})" if s.reason else "") for s in plan]
    if steps:
        lines.append("Create one shared family before the loop: from ams_gate.integrations.family import Family")
        lines.append("family = Family(journal='.ams-gate/decision.sqlite')  # reuse across retries of this search")
        lines.append("Use independent cases per adaptive look and group= for aliases. Split names prove nothing.")
        lines.append("Use family.compare for one fixed set of competitors. Fresh seeds alone retest fixed tasks.")
        lines.append("accept steps: apply each patch at its line")
        for s in steps:
            lines.append(f"  {s['file']}:{s['line']}  {s['kind']}: {s['code']}")
            lines.append(f"    patch: {s['patch']}")
    else:
        lines.append("accept steps: none found; gate a win by hand with "
                     "`ams-gate run --eval-cmd 'CMD {candidate} {case} {seed}' --cases cases.txt`")
    doc = {"ok": True, "root": str(root), "hosts": hosts, "host": hosts[0], "installed": manifest is not None,
           "plan": [{"path": s.path, "action": s.action} for s in plan], "accept_steps": steps}
    return _emit("\n".join(lines), doc, 0)


@_returns_code
def cli_init(argv: list[str]) -> int:
    """Write the entry files additively, back up any file modified, record the manifest."""
    args = _parse("init", argv, pilot=True)
    try:
        root = _root(args.repo)
        hosts = detect(root)
        manifest = _read_manifest(root)
        if manifest is not None:
            changed = _changed(root, manifest)
            if changed:
                raise Refused(f"{', '.join(changed)} changed since ams-gate wrote it; ams-gate will not overwrite. "
                              "Restore it or run `ams-gate uninstall --force .` first")
            proposed, ids = _check_inputs(root, args.pilot, args.cases)
            outcome = _record_outcome(root, proposed)
            n_cases = _record_cases(root, ids)
            return _emit(f"ams-gate init: already installed ({len(manifest.files)} file(s)); nothing written",
                         {"ok": True, "written": [], "manifest": manifest.to_dict(), "outcome": outcome,
                          "confirm_cases": n_cases}, 0)
        proposed, ids = _check_inputs(root, args.pilot, args.cases)  # every input checked before the first write
        plan = _plan(root, hosts)
        conflicts = [s.path for s in plan if s.action == "conflict"]
        if conflicts:
            raise Refused(f"{', '.join(conflicts)} exists and ams-gate did not write it; ams-gate will not overwrite. "
                          "Move it aside, then rerun")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        for s in plan:  # every path init will write, checked before the first write
            if s.action in ("create", "modify"):
                _inside(root, s.path + ".ams-gate.tmp")
            if s.action == "modify":
                _inside(root, f"{STATE_DIR}/backup/{stamp}/{s.path}")
        _inside(root, MANIFEST)
    except Refused as e:
        return _emit(f"ams-gate init: refused: {e}", {"ok": False, "error": str(e)}, 1)
    files: list[InstalledFile] = []
    for s in plan:
        if s.action not in ("create", "modify"):
            continue
        target = root / s.path
        backup = None
        if s.action == "modify":
            backup = f"{STATE_DIR}/backup/{stamp}/{s.path}"
            (root / backup).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(target, root / backup)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(target.name + ".ams-gate.tmp")
        tmp.write_bytes(s.data)
        os.replace(tmp, target)
        files.append(InstalledFile(s.path, s.action, _sha256(s.data), backup))
    manifest = InstallManifest(_version(), cast(Any, hosts[0]), str(root), files)
    mpath = root / MANIFEST
    mpath.parent.mkdir(parents=True, exist_ok=True)
    mpath.write_text(json.dumps(manifest.to_dict(), indent=1, sort_keys=True) + "\n", encoding="utf-8")
    human = [f"ams-gate init: {root} (host {hosts[0]})"]
    human += [f"  {f.action:<7}{f.path}" + (f"  (backup {f.backup_path})" if f.backup_path else "") for f in files]
    outcome = _record_outcome(root, proposed)
    if outcome:
        human.append(f"  outcome {outcome} written to {STATE_DIR}/config.json (type_source pilot)")
    n_cases = _record_cases(root, ids)
    if n_cases:
        human.append(f"  {n_cases} confirm case(s) written to {STATE_DIR}/{CONFIRM_CASES}")
    human.append(f"  manifest {MANIFEST}; next: `ams-gate doctor .` for the accept-step patch, then "
                 "`ams-gate verify .`")
    return _emit("\n".join(human), {"ok": True, "written": [f.path for f in files], "manifest": manifest.to_dict(),
                                    "outcome": outcome, "confirm_cases": n_cases}, 0)


CONFIRM_CASES = "confirm_cases.txt"


def _check_inputs(root: Path, pilot: str | None, cases: str | None) -> tuple[str | None, list[str] | None]:
    """Read and check --pilot and --cases before init writes anything (Refused on a bad file or on a link at the
    file either one writes): the outcome the pilot proposes (binary on at least 50 scores all in {0, 1};
    DESIGN-V02 4.1) and the confirm case ids (unique, non-empty; 11.1)."""
    if pilot:
        _inside(root, f"{STATE_DIR}/config.json")
    if cases:
        _inside(root, f"{STATE_DIR}/{CONFIRM_CASES}")
    proposed = None
    if pilot:
        from ams_gate.auto.planner import pilot_stats, propose_outcome
        from ams_gate.contracts import read_jsonl

        try:
            proposed = propose_outcome(pilot_stats(read_jsonl(pilot)))
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise Refused(f"cannot use --pilot {pilot}: {e}") from None
    ids = None
    if cases:
        try:
            ids = [ln.strip() for ln in Path(cases).read_text(encoding="utf-8").splitlines() if ln.strip()]
        except OSError as e:
            raise Refused(f"cannot read --cases {cases}: {e}") from None
        if not ids:
            raise Refused(f"--cases {cases} lists no case ids")
        if len(set(ids)) != len(ids):
            raise Refused(f"--cases {cases} repeats a case id; confirm cases are distinct")
    return proposed, ids


def _record_outcome(root: Path, proposed: str | None) -> str | None:
    """Write the pilot's proposed outcome once to .ams-gate/config.json. Returns the outcome written, else None."""
    from ams_gate.auto.planner import write_outcome_config

    if proposed is None or not write_outcome_config(str(_inside(root, STATE_DIR)), proposed):
        return None
    return proposed


def _record_cases(root: Path, ids: list[str] | None) -> int | None:
    """Write the host adapter's confirm split to .ams-gate/confirm_cases.txt, one id per line. Returns the count."""
    if not ids:
        return None
    path = _inside(root, f"{STATE_DIR}/{CONFIRM_CASES}")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".ams-gate.tmp")
    tmp.write_text("\n".join(ids) + "\n", encoding="utf-8")
    os.replace(tmp, path)  # replaces a link at the path, never writes through it
    return len(ids)


def _changed(root: Path, manifest: InstallManifest) -> list[str]:
    out = []
    for f in manifest.files:
        path = _inside(root, f.path)
        if not path.is_file() or _sha256(path.read_bytes()) != f.sha256_after:
            out.append(f.path)
    return out


def selftest_report() -> list[dict[str, Any]]:
    """Run every golden vector through the installed package: verdict in `expect`, every `expect_fields` match."""
    from importlib import resources

    from ams_gate import gate
    from ams_gate.contracts import EvalRecord

    golden = resources.files("ams_gate") / "golden"
    names = sorted(p.name for p in golden.iterdir() if p.name.endswith(".json"))
    required = {"null_edit.json", "plus3se_fixed.json", "selection_only.json"}
    rows: list[dict[str, Any]] = [{"name": n[:-5], "ok": False, "error": "golden vector missing"}
                                  for n in sorted(required - set(names))]
    for name in names:
        doc = json.loads((golden / name).read_text(encoding="utf-8"))
        row: dict[str, Any] = {"name": name[:-5], "expect": doc["expect"]}
        if doc.get("kind") == "prescreen_lint":
            from ams_gate.prescreen import PreScreenInput, lint

            sel = tuple(EvalRecord.from_dict(r) for r in doc.get("selection", ()))
            inp = PreScreenInput(candidate_text=doc["candidate_text"], parent_text=doc["parent_text"],
                                 diff=doc.get("diff"), task_brief=doc.get("task_brief"), kind=doc.get("input_kind"),
                                 case_targets=(tuple(doc["case_targets"]) if doc.get("case_targets") is not None
                                               else None), selection=sel)
            res = lint(inp)
            bad = sorted(k for k, want in doc.get("expect_fields", {}).items() if getattr(res, k) != want)
            row.update(verdict=res.action, ok=res.action in doc["expect"] and not bad,
                       summary=f"stage {res.stage}, reason {res.reason}, status {res.status}")
            if bad:
                row["field_mismatch"] = bad
            rows.append(row)
            continue
        try:
            v = gate(records=[EvalRecord.from_dict(r) for r in doc["records"]], parent=doc["parent"],
                     child=doc["child"], **doc["config"])
            bad = {k: getattr(v, k) for k, want in doc.get("expect_fields", {}).items()
                   if not (abs(getattr(v, k) - want) <= 1e-9 if isinstance(want, float) else getattr(v, k) == want)}
            row.update(verdict=v.verdict, ok=v.verdict in doc["expect"] and not bad, summary=v.summary())
            if bad:
                row["field_mismatch"] = bad
        except (ValueError, TypeError, KeyError, ArithmeticError) as e:  # a failed vector, reported
            row.update(ok=False, error=f"{type(e).__name__}: {e}")
        rows.append(row)
    from ams_gate.auto import golden as golden_v02

    try:
        bad = golden_v02.check()
        rows.append({"name": "v02", "expect": ["exact"], "ok": not bad,
                     "summary": "v0.2 McNemar cutoffs, certificates, futility, G-study: exact" if not bad else "; ".join(bad)})
    except (OSError, ValueError, KeyError) as e:  # a missing or unreadable vector, reported
        rows.append({"name": "v02", "ok": False, "error": f"{type(e).__name__}: {e}"})
    return rows


@_returns_code
def cli_selftest(argv: list[str]) -> int:
    """Golden vectors: null edit not accepted, +3 SE accepted, selection-only winner rejected."""
    _parse("selftest", argv, repo=False)
    rows = selftest_report()
    ok = all(r["ok"] for r in rows)
    human = [f"ams-gate selftest: {'ok' if ok else 'FAILED'} ({sum(r['ok'] for r in rows)}/{len(rows)} vectors)"]
    for r in rows:
        mark = "ok  " if r["ok"] else "FAIL"
        human.append(f"  {mark} {r['name']}: " + (r.get("summary") or r.get("error", "")) +
                     ("" if r["ok"] else f" (expect {' or '.join(r.get('expect', []))})"))
    from ams_gate import __file__ as pkg_file

    return _emit("\n".join(human), {"ok": ok, "package": str(Path(pkg_file).parent), "vectors": rows}, 0 if ok else 1)


@_returns_code
def cli_verify(argv: list[str]) -> int:
    """The install matches its manifest byte for byte, and the selftest passes."""
    args = _parse("verify", argv)
    try:
        root = _root(args.repo)
        manifest = _read_manifest(root)
        if manifest is None:
            raise Refused(f"no {MANIFEST}; run `ams-gate init .` first")
        changed = _changed(root, manifest)
    except Refused as e:
        return _emit(f"ams-gate verify: {e}", {"ok": False, "error": str(e)}, 1)
    rows = selftest_report()
    st_ok = all(r["ok"] for r in rows)
    ok = not changed and st_ok
    human = [(f"ams-gate verify: {'ok' if ok else 'FAILED'}: {len(manifest.files) - len(changed)}/"
             f"{len(manifest.files)} file(s) match the manifest; selftest {'ok' if st_ok else 'FAILED'}")]
    human += [f"  changed since init: {p}" for p in changed]
    human += [f"  selftest FAIL {r['name']}" for r in rows if not r["ok"]]
    doc = {"ok": ok, "changed": changed, "selftest_ok": st_ok, "files": [f.path for f in manifest.files]}
    return _emit("\n".join(human), doc, 0 if ok else 1)


@_returns_code
def cli_uninstall(argv: list[str]) -> int:
    """Restore every file byte for byte from the manifest, then remove .ams-gate/."""
    args = _parse("uninstall", argv, force=True)
    try:
        root = _root(args.repo)
        manifest = _read_manifest(root)
        if manifest is None:
            raise Refused(f"no {MANIFEST}; nothing to uninstall")
        changed = _changed(root, manifest)
        if changed and not args.force:
            raise Refused(f"{', '.join(changed)} changed since init; rerun with --force to discard those edits")
        for f in manifest.files:
            if f.action == "modify":
                if not f.backup_path or not f.backup_path.startswith(f"{STATE_DIR}/backup/"):
                    raise Refused(f"manifest entry {f.path} has no backup under {STATE_DIR}/backup/")
                if not _inside(root, f.backup_path).is_file():
                    raise Refused(f"backup {f.backup_path} is missing; {f.path} cannot be restored")
                _inside(root, f.path + ".ams-gate.tmp")
    except Refused as e:
        return _emit(f"ams-gate uninstall: refused: {e}", {"ok": False, "error": str(e)}, 1)
    restored, removed = [], []
    for f in manifest.files:
        target = root / f.path
        if f.action == "modify" and f.backup_path:
            data = (root / f.backup_path).read_bytes()
            tmp = target.with_name(target.name + ".ams-gate.tmp")
            tmp.write_bytes(data)
            os.replace(tmp, target)
            restored.append(f.path)
        else:
            target.unlink(missing_ok=True)
            removed.append(f.path)
            parent = target.parent
            while parent != root and parent.is_dir() and not any(parent.iterdir()):
                parent.rmdir()
                parent = parent.parent
    shutil.rmtree(root / STATE_DIR)
    human = [f"ams-gate uninstall: {root} restored"]
    human += [f"  restored {p}" for p in restored] + [f"  removed  {p}" for p in removed]
    return _emit("\n".join(human), {"ok": True, "restored": restored, "removed": removed}, 0)
