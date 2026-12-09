"""The mutation script's own guard: a kill only counts when the unmutated tree passes the same tests."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load():
    spec = importlib.util.spec_from_file_location("mutants_script", ROOT / "scripts" / "mutants.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def test_baseline_failure_stops_the_run_before_any_kill_is_counted(tmp_path: Path, monkeypatch, capsys) -> None:
    """Mutation testing: a test that fails without any mutation would 'kill' every mutant; the run refuses instead."""
    mod = _load()
    broken = tmp_path / "test_always_red.py"
    broken.write_text("def test_red():\n    assert False\n", encoding="utf-8")
    mutant = {"name": "harmless", "file": "ams_gate/prescreen/jev.py", "old": "import", "new": "import",
              "tests": [str(broken)]}
    monkeypatch.setattr(mod, "MUTANTS", [mutant])
    rc = mod.main()
    out = capsys.readouterr()
    assert rc == 2
    assert "baseline" in (out.out + out.err)
    assert "KILLED" not in out.out


def test_tau_boundary_is_inclusive_mutant_is_listed() -> None:
    """C174: s >= tau, not s > tau, is pinned by a mutant."""
    names = {m["name"]: m for m in _load().MUTANTS}
    m = names["tau boundary made exclusive"]
    assert m["old"] == 'action = "DROP" if max_score >= tau else "PASS"'
    assert m["new"] == 'action = "DROP" if max_score > tau else "PASS"'


# Claims: C267
def test_every_mutant_snippet_is_present_in_the_tree() -> None:
    """C267: make verify runs scripts/mutants.py with 300s per-mutant timeouts, and every snippet exists in the tree."""
    missing = [m["name"] for m in _load().MUTANTS if m["old"] not in (ROOT / m["file"]).read_text(encoding="utf-8")]
    assert missing == []
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "mutants" in makefile and "scripts/mutants.py" in makefile
    script_src = (ROOT / "scripts" / "mutants.py").read_text(encoding="utf-8")
    assert "timeout=300" in script_src
