"""Audit 2026-12-05 P1-2, P1-3, P1-4: each test is the audit's repro, red on v0.2.0."""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path

import pytest

from ams_gate import gate
from ams_gate.auto import cache as cache_mod
from ams_gate.contracts import EvalRecord

CASES = [f"c{i}" for i in range(25)]


def _make_eval(p: float, c: float):
    def evaluate(cand: str, case: str, seed: int) -> float:
        return p if cand == "parent" else c

    return evaluate


# Claims: C121
def test_p1_2_two_closures_of_one_name_never_share_a_cache(tmp_path: Path) -> None:
    td = str(tmp_path)
    gate(_make_eval(0.0, 0.0), cases=CASES, outcome="binary", horizon=20, cache=True, state_dir=td)
    v_b = gate(_make_eval(1.0, 1.0), cases=CASES, outcome="binary", horizon=20, cache=True, state_dir=td)
    assert v_b.cached_parent_calls == 0 and v_b.verdict != "ACCEPT"  # true gain 0: model A's parent scores stay out
    assert cache_mod.callable_id(_make_eval(0.0, 0.0)) is None


# Claims: C121
def test_p1_2_callable_id_hashes_code_not_only_the_name() -> None:
    def f(c: str, k: str, s: int) -> float:
        return 0.0

    g = f
    a = cache_mod.callable_id(g)

    def f(c: str, k: str, s: int) -> float:  # same qualname, other code
        return 1.0

    assert a is not None and cache_mod.callable_id(f) is not None and a != cache_mod.callable_id(f)


# Claims: C121
def test_p1_2_corrupt_stream_meta_is_refused_not_generation_0(tmp_path: Path) -> None:
    sha = cache_mod.eval_config_sha("ev", CASES)
    s = cache_mod.ParentStream("P0", CASES, sha, tmp_path)
    s.store(1, 0.0)
    s.rotate()
    assert s.generation == 1 and not list(s.dir.glob("*.tmp"))  # rotate leaves no temp file behind
    s.meta_path.write_text("{truncated", encoding="utf-8")
    with pytest.raises(ValueError, match="corrupt"):
        cache_mod.ParentStream("P0", CASES, sha, tmp_path)


# Claims: C8
def test_p1_3_auto_mode_refuses_unpaired_confirm_rows() -> None:
    recs = [r for i in range(20) for r in (EvalRecord("parent", f"ok{i}", 0, "confirm", 0.0),
                                           EvalRecord("child", f"ok{i}", 0, "confirm", 1.0))]
    recs += [EvalRecord("parent", f"drop{i}", 0, "confirm", 1.0) for i in range(20)]
    with pytest.raises(ValueError, match="without both parent and child"):
        gate(records=recs, mode="auto", outcome="binary", horizon=20)


def _init(argv: list[str]) -> int:
    from ams_gate.cli import main

    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return main(argv)


def test_p1_4_init_pilot_never_writes_through_a_config_link(tmp_path: Path) -> None:
    repo, outside = tmp_path / "repo", tmp_path / "outside.txt"
    (repo / ".ams-gate").mkdir(parents=True)
    outside.write_text("KEEP\n")
    (repo / ".ams-gate" / "config.json").symlink_to(outside)
    pilot = tmp_path / "p.jsonl"
    pilot.write_text("".join(json.dumps({"candidate": c, "case": f"x{i}", "seed": 0, "split": "pilot", "score": s})
                             + "\n" for i in range(30) for c, s in (("p", 0.0), ("c", 1.0))))
    assert _init(["init", str(repo), "--pilot", str(pilot)]) == 1
    assert outside.read_text() == "KEEP\n" and not (repo / "AGENTS.md").exists()


def test_p1_4_init_cases_link_is_refused_before_any_write(tmp_path: Path) -> None:
    repo, outside = tmp_path / "repo", tmp_path / "outside.txt"
    (repo / ".ams-gate").mkdir(parents=True)
    outside.write_text("KEEP\n")
    (repo / ".ams-gate" / "confirm_cases.txt").symlink_to(outside)
    cases = tmp_path / "cases.txt"
    cases.write_text("a\nb\n")
    assert _init(["init", str(repo), "--cases", str(cases)]) == 1
    assert outside.read_text() == "KEEP\n" and not (repo / "AGENTS.md").exists()
    assert not (repo / ".ams-gate" / "manifest.json").exists()


# Claims: C121
def test_p1_2_gate_many_closures_of_one_name_never_share_a_cache(tmp_path: Path) -> None:
    from ams_gate.auto.many import gate_many

    td = str(tmp_path)
    gate_many(_make_eval(0.0, 0.0), cases=CASES, parent="parent", children=["child"], state_dir=td,
              outcome="binary", horizon=20)
    _w, vs = gate_many(_make_eval(1.0, 1.0), cases=CASES, parent="parent", children=["child"], state_dir=td,
                       outcome="binary", horizon=20)
    assert vs["child"].cached_parent_calls == 0 and vs["child"].verdict != "ACCEPT"


# Claims: C121
def test_p1_2_explicit_eval_id_still_carries_the_confirm_split() -> None:
    """A named eval on two confirm splits keys two streams; the caller's eval_id never drops the split tag."""
    from ams_gate.integrations import auto_extras

    a = auto_extras({"eval_id": "ev"}, parent_id="p", eval_fn=None, stream_seed=1, eval_tag="confirm:aaa")
    b = auto_extras({"eval_id": "ev"}, parent_id="p", eval_fn=None, stream_seed=1, eval_tag="confirm:bbb")
    assert a["eval_id"] != b["eval_id"] and a["eval_id"].startswith("ev#")
