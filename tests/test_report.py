"""report.render and report.figures (CONTRACTS S8): numbers come only from results/*.json; --check catches drift
and stray numerals.

Claims: C25 C26 (README and writeup byte-for-byte from results), C27 (results are the sole number source),
C28 (a changed result changes the render; no result number without provenance), C79 (render and --check
semantics), C80 (the AMS figure is never claimed as checked), C150 (docs/BENCHMARKS.md from results), C151 (figures
from results, stamped).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_NAMES = ("README.md", "BENCHMARKS.md", "writeup.md")
OUTPUT_PATHS = ("README.md", "docs/BENCHMARKS.md", "site/writeup.md")

CF1: dict[str, Any] = {
    "arm": "CF1", "statement_sha256": "0" * 64, "git_commit": "abc1234", "command": "python -m bench.cf1",
    "config": {"tasks": 41}, "seeds": [0], "n": 123, "pass_bar": "flip below naive", "passed": True, "logs": None,
    "metrics": {
        "undetected_wrong_naive": {"value": 0.8125, "ci_low": 0.7311, "ci_high": 0.8733, "n": 123},
        "undetected_wrong_flip": {"value": 0.3577, "ci_low": 0.2781, "ci_high": 0.4452, "n": 123},
        "detection_flip": {"value": 0.5521, "ci_low": 0.4521, "ci_high": 0.6481, "n": 96},
        "detection_placebo_flip": {"value": 0.0938, "ci_low": 0.0502, "ci_high": 0.1688, "n": 96},
        "mcnemar_p_flip_vs_naive": {"value": 1.234e-9, "ci_low": None, "ci_high": None, "n": 51},
    },
}


@pytest.fixture
def work(tmp_path: Path) -> Path:
    """A repo copy holding the report package, real templates, and an empty results directory."""
    w = tmp_path / "repo"
    shutil.copytree(ROOT / "report", w / "report", ignore=shutil.ignore_patterns("__pycache__"))
    (w / "results").mkdir()
    (w / "site").mkdir()
    return w


def run(work: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": str(work)}
    return subprocess.run([sys.executable, "-m", "report.render", *args], cwd=work, env=env,
                          capture_output=True, text=True, check=False)


def write_result(work: Path, doc: dict) -> None:
    (work / "results" / f"{doc['arm']}.json").write_text(json.dumps(doc), encoding="utf-8")


def outputs(work: Path) -> str:
    return "".join((work / p).read_text(encoding="utf-8") for p in OUTPUT_PATHS)


def test_c79_render_writes_both_and_check_is_clean_with_json_stdout(work: Path) -> None:
    r = run(work)
    assert r.returncode == 0, r.stderr
    doc = json.loads(r.stdout)
    assert doc["ok"] and set(doc["outputs"]) == set(OUTPUT_PATHS)
    assert all((work / p).is_file() for p in OUTPUT_PATHS)
    c = run(work, "--check")
    assert c.returncode == 0 and json.loads(c.stdout)["outputs"] == dict.fromkeys(OUTPUT_PATHS, "matches")


def test_c79_missing_arms_render_as_not_yet_run(work: Path) -> None:
    assert run(work).returncode == 0
    text = outputs(work)
    for arm in ("N0", "K1", "S1", "CF1", "R1", "R2", "H1"):
        assert f"_{arm} (" in text and "not yet run" in text


def test_c25_c26_c150_c28_result_numbers_flow_through_and_stale_output_fails_check(work: Path) -> None:
    write_result(work, CF1)
    assert run(work).returncode == 0
    text = outputs(work)
    for token in ("123", "41", "81.2% [73.1%, 87.3%]", "35.8% [27.8%, 44.5%]", "1.2e-09"):
        assert token in text, token
    assert "35.8% [27.8%, 44.5%]" in (work / "docs" / "BENCHMARKS.md").read_text(encoding="utf-8")
    doc = json.loads(json.dumps(CF1))
    doc["metrics"]["undetected_wrong_flip"]["value"] = 0.2999
    write_result(work, doc)
    c = run(work, "--check")
    assert c.returncode == 1 and json.loads(c.stdout)["outputs"]["README.md"] == "drift"
    assert run(work).returncode == 0
    assert "30.0%" in outputs(work) and "35.8% [" not in outputs(work)


def test_c27_every_output_numeral_is_from_results_or_allowed(work: Path) -> None:
    """Strip result-derived tokens; what remains must be an allowed template numeral or generated table text."""
    write_result(work, CF1)
    assert run(work).returncode == 0
    numeral = r"(?<![A-Za-z0-9])[0-9]*\.?[0-9]+(?:[.,][0-9]+)*(?:[eE][-+]?[0-9]+)?"
    phrases = [line.split("|")[0].strip() for line in (work / "report" / "allowed_numerals.txt").read_text().splitlines()
               if line.strip() and not line.startswith("#")]
    allowed = {t for p in phrases for t in re.findall(numeral, p)}
    from_results = set()
    for m in CF1["metrics"].values():
        for v in (m["value"], m["ci_low"], m["ci_high"]):
            if v is not None:
                from_results |= {f"{v:.3f}", f"{v * 100:.1f}", f"{v:.1e}"}
        from_results.add(str(m["n"]))
    from_results |= {str(CF1["n"]), str(CF1["config"]["tasks"])}
    install_steps = {"1", "2", "3", "4", "5"}  # numbered steps of the INSTALL.md prompt, when present
    prose = re.sub(r"`[^`]*`", " ", outputs(work))
    prose = re.sub(r"^<!-- Generated.*-->$", " ", prose, flags=re.MULTILINE)
    stray = set(re.findall(numeral, prose)) - allowed - from_results
    stray -= install_steps if (work / "INSTALL.md").is_file() else set()
    assert not stray, stray


def test_c79_unlisted_numeral_in_template_fails_and_reasonless_allow_line_errors(work: Path) -> None:
    tpl = work / "report" / "templates" / "writeup.md"
    tpl.write_text(tpl.read_text(encoding="utf-8") + "\nGain of 4242 points.\n", encoding="utf-8")
    r = run(work)
    assert r.returncode == 1 and any(b["numeral"] == "4242" for b in json.loads(r.stdout)["numerals"])
    assert run(work, "--check").returncode == 1
    allow = work / "report" / "allowed_numerals.txt"
    allow.write_text(allow.read_text(encoding="utf-8") + "4242\n", encoding="utf-8")
    assert run(work, "--check").returncode == 2


def test_c79_placeholders_are_not_counted_as_numerals(work: Path) -> None:
    tpl = work / "report" / "templates" / "README.md"
    tpl.write_text(tpl.read_text(encoding="utf-8") + "\n{{table:K1:sequential.k3.*}}\n", encoding="utf-8")
    assert run(work).returncode == 0


def test_c27_metric_missing_from_present_arm_is_a_render_error(work: Path) -> None:
    doc = json.loads(json.dumps(CF1))
    del doc["metrics"]["detection_flip"]
    write_result(work, doc)
    r = run(work)
    assert r.returncode == 2 and "detection_flip" in json.loads(r.stdout)["error"]
    assert not (work / "README.md").exists()


def test_c79_install_prompt_pulled_from_install_md(work: Path) -> None:
    (work / "INSTALL.md").write_text("# Install\n\n## Hand this repo to your agent\n\nPaste this:\n\n```text\n"
                                     "Install ams-gate here.\n```\n", encoding="utf-8")
    assert run(work).returncode == 0
    readme = (work / "README.md").read_text(encoding="utf-8")
    assert "```text\nInstall ams-gate here.\n```" in readme and "not yet on main" not in readme


def test_c80_ams_figure_quoted_as_theirs_never_as_checked() -> None:
    for name in TEMPLATE_NAMES:
        text = (ROOT / "report" / "templates" / name).read_text(encoding="utf-8")
        assert "22%" in text and re.search(r"not (be )?checked|quoted, not checked|does not check", text), name
        assert not re.search(r"(verified|confirmed|reproduced|checked) (the|their|AMS'?s?) (published )?22", text)


def test_writing_rules_no_em_dashes_and_writeup_has_no_raw_html() -> None:
    for name in TEMPLATE_NAMES:
        assert not re.search("[\u2014\u2013]", (ROOT / "report" / "templates" / name).read_text(encoding="utf-8"))
    writeup = (ROOT / "report" / "templates" / "writeup.md").read_text(encoding="utf-8")
    assert writeup.startswith("# ") and "<" not in re.sub(r"`[^`]*`|<=", "", writeup)


@pytest.mark.parametrize("literal", [".05", "3e-7", "_0.87_", "10^9", "a 7-fold gain", "95 wrong edits"])
def test_c79_numeral_scan_catches_decimals_exponents_italics_and_unscoped_ints(work: Path, literal: str) -> None:
    """Allowed numerals are scoped to their phrase: a bare 7 or 95 elsewhere in prose is still flagged."""
    tpl = work / "report" / "templates" / "README.md"
    tpl.write_text(tpl.read_text(encoding="utf-8") + f"\nObserved {literal} here.\n", encoding="utf-8")
    r = run(work)
    assert r.returncode == 1 and json.loads(r.stdout)["numerals"], literal
    assert not (work / "README.md").exists(), "no file is written while a template holds an unlisted numeral"


def test_c28_stale_statement_hash_fails_check(work: Path) -> None:
    (work / "bench").mkdir()
    (work / "bench" / "STATEMENT.md").write_text("frozen\n", encoding="utf-8")
    (work / "bench" / "STATEMENT-v0.1.md").write_text("frozen v0.1\n", encoding="utf-8")
    write_result(work, CF1)  # statement_sha256 is "0" * 64, not the hash of this statement
    r = run(work)
    assert r.returncode == 1 and json.loads(r.stdout)["stale"] == ["CF1"]
    assert run(work, "--check").returncode == 1


# Claims: C141
def test_c141_v01_files_match_the_v01_statement_v02_files_the_current_one(work: Path) -> None:
    import hashlib

    (work / "bench").mkdir()
    (work / "bench" / "STATEMENT.md").write_text("v0.2 statement\n", encoding="utf-8")
    (work / "bench" / "STATEMENT-v0.1.md").write_text("v0.1 statement\n", encoding="utf-8")
    v01 = hashlib.sha256(b"v0.1 statement\n").hexdigest()
    v02 = hashlib.sha256(b"v0.2 statement\n").hexdigest()
    write_result(work, {**CF1, "statement_sha256": v01})
    assert json.loads(run(work).stdout)["stale"] == []
    tree = {"code_tree": {"ams_gate": "a" * 40, "bench": "b" * 40}, "dirty": False}
    write_result(work, {**CF1, **tree, "statement_sha256": v01})  # a v0.2 file under the v0.1 statement
    assert json.loads(run(work).stdout)["stale"] == ["CF1"]
    write_result(work, {**CF1, **tree, "statement_sha256": v02})
    assert json.loads(run(work).stdout)["stale"] == []


@pytest.mark.parametrize("bad", [
    "{{#arm CF1}}\nopen {{#arm N0}} inner {{/arm}}\n",  # nested or unclosed block
    "{{CF1:\ndetection_flip}}\n",  # a placeholder broken across lines
    "{{CF1@config.tasks\n",  # an unclosed placeholder
])
def test_c79_malformed_template_is_a_render_error(work: Path, bad: str) -> None:
    write_result(work, CF1)
    tpl = work / "report" / "templates" / "writeup.md"
    tpl.write_text(tpl.read_text(encoding="utf-8") + "\n" + bad, encoding="utf-8")
    assert run(work).returncode == 2


@pytest.mark.parametrize("value", [None, float("nan"), float("inf")])
def test_c27_missing_or_nonfinite_number_is_a_render_error(work: Path, value: float | None) -> None:
    doc = json.loads(json.dumps(CF1))
    doc["metrics"]["detection_flip"]["n"] = value
    (work / "results" / "CF1.json").write_text(json.dumps(doc), encoding="utf-8")
    r = run(work)
    assert r.returncode == 2 and json.loads(r.stdout)["error"]


def test_c79_install_md_without_the_prompt_block_is_a_render_error(work: Path) -> None:
    (work / "INSTALL.md").write_text("# Install\n\nNo prompt section.\n", encoding="utf-8")
    assert run(work).returncode == 2


# C77, C79: --require-all fails while any pre-registered arm has no results file; plain --check does not.
def test_c77_c79_require_all_fails_on_missing_arms(work: Path) -> None:
    write_result(work, CF1)
    assert run(work).returncode == 0
    assert run(work, "--check").returncode == 0
    r = run(work, "--check", "--require-all")
    doc = json.loads(r.stdout)
    # every pre-registered arm, v0.1.0, v0.2 and v0.3 (U1 of design-gate check 2)
    assert r.returncode == 1 and doc["missing"] == ["N0", "K1", "S1", "R1", "R2", "H1", "N0v2", "K1v2", "S1v2", "G2",
                                                    "CF2", "R2v2", "H1v2", "AC", "S0G1", "S0G2", "S0G3", "S0G4",
                                                    "S0G5", "S0G8"]
    assert "N0" in r.stderr
    # The passing side runs in `make verify` on the repo once every pre-registered arm has a results file.


# Claims: C151, C28
def test_c151_c28_figures_change_with_results_and_carry_their_numbers() -> None:
    """A figure's source is built from results/*.json: its numbers appear in it and a changed result changes it."""
    from report import figures

    results = figures.load_results()
    before = figures.build(results)
    page = before["results-summary-light.png"][0]
    for token in ("74.2%", "33.3%", "5.67", "2.33", "0.244", "0.252"):
        assert token in page, token
    changed = json.loads(json.dumps(results))
    changed["CF1"]["metrics"]["undetected_wrong_flip"]["value"] = 0.2999
    after = figures.build(changed)
    assert "30.0%" in after["results-summary-light.png"][0]
    assert figures.sha(after["results-summary-dark.png"][0]) != figures.sha(before["results-summary-dark.png"][0])
    assert after["architecture-light.png"] == before["architecture-light.png"]


# Claims: C151
def test_c151_figure_stamp_round_trips_and_mismatch_is_drift(tmp_path: Path, monkeypatch) -> None:
    from report import figures

    png = (ROOT / "docs" / "assets" / "architecture-light.png").read_bytes()
    assert figures.read_stamp(figures.stamp(png, "f" * 64)) is not None
    monkeypatch.setattr(figures, "ASSETS", tmp_path)
    for name in figures.build(figures.load_results()):
        (tmp_path / name).write_bytes(png)
    assert figures.main(["--check"]) == 1
