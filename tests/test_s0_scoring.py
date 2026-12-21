"""Deciding tests for the v0.3 Stage-0 evidence pipeline on clearly labelled synthetic corpora."""

from __future__ import annotations

import hashlib
import json
import math
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest
from jev_test_support import FixtureTransport, response_for
from test_ac import FakeProposer

from ams_gate.prescreen import input_digest
from ams_gate.prescreen.jev import audit_selected, prepare_request
from ams_gate.prescreen.lock import SHIP_DECISION_FILE, canonical_json, lock_document, lock_sha256
from ams_gate.prescreen.store import atomic_write_json, request_key
from bench import s0
from bench.ac import loop
from bench.ac.corpus import build_corpus
from bench.ac.enforce import run_enforce_unit
from bench.ac.evidence import prescreen_input
from bench.ac.freeze import NO_GOOD_TAU, choose_tau, freeze_lock
from bench.ac.loop import read_jsonl
from bench.ac.margin import stratified_between_run_se, write_margin
from bench.ac.planted import build_planted
from bench.ac.sandbox import Sandbox
from bench.ac.scoring import (
    compute_g4,
    compute_g5,
    cp_upper,
    fisher_drop_enriched,
    irls_logistic,
)
from bench.ac.shadow import screen_corpus


def _tiny_corpus_root(tmp_path: Path) -> Path:
    root = tmp_path / "ac"
    old = loop.PROPOSALS
    loop.PROPOSALS = 4
    try:
        sandbox = Sandbox(workers=4)
        for seed in (1, 2):
            loop.run_unit("format_duration", seed, proposer=FakeProposer("format_duration"), log_root=root,
                          sandbox=sandbox)
    finally:
        loop.PROPOSALS = old
    build_planted(root, n_per_class=1)
    build_corpus(root, sandbox=Sandbox(workers=4))
    return root


@pytest.fixture(scope="module")
def synthetic_corpus(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return _tiny_corpus_root(tmp_path_factory.mktemp("s0-corpus"))


def _score(row: dict) -> float:
    return 0.97 if row["heldout_label"] == "non-good" else 0.01


def fixture_transport(rows: list[dict], lock_doc: dict, state_dir: Path, tmp_path: Path) -> FixtureTransport:
    """Write synthetic response fixtures for exact requests, then use the existing fixture transport."""
    sha = lock_sha256(lock_doc)
    fdir = tmp_path / "jev-fixtures"
    fdir.mkdir(parents=True, exist_ok=True)
    for row in rows:
        request, _truncated, blocked = prepare_request(prescreen_input(row), lock_doc, state_dir)
        assert blocked is None and request is not None
        key = request_key(sha, canonical_json(request))
        doc = {"synthetic": True, "request_hash": key, "response": response_for(request, _score(row)),
               "note": "test-generated synthetic response"}
        atomic_write_json(fdir / f"{key}.json", doc)
    return FixtureTransport(sha, root=fdir)


def test_shadow_writes_rows_store_files_and_freeze_writes_lock(synthetic_corpus: Path, tmp_path: Path,
                                                               monkeypatch: pytest.MonkeyPatch) -> None:
    """C204, C205, C206, C203: shadow rows and the frozen enforce lock; dev numbers sit beside held-out numbers."""
    rows = read_jsonl(synthetic_corpus / "corpus.jsonl")
    lock_doc = lock_document("jev", "shadow")
    transport = fixture_transport(rows, lock_doc, synthetic_corpus, tmp_path)
    monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
    doc = screen_corpus(synthetic_corpus, transport=transport)
    assert doc["complete"] is True and doc["rows"] == len(rows) == 13
    shadow = read_jsonl(synthetic_corpus / "shadow.jsonl")
    assert len(shadow) == len(rows)
    assert {"row_id", "lint_action", "lint_reason", "jev_status", "scores", "max_score", "request_hash",
            "cached"} <= set(shadow[0])
    assert all(row["jev_status"] == "ok" for row in shadow)
    store = list((synthetic_corpus / "prescreen" / "store").glob("*.json"))
    assert store
    for path in store:
        stored = json.loads(path.read_text(encoding="utf-8"))
        assert set(stored) == {"request_hash", "response"}
        assert "state" not in json.dumps(stored)
    calls = transport.calls
    assert calls > 0
    again = screen_corpus(synthetic_corpus, transport=transport)
    assert again["cached"] == len(rows) and transport.calls == calls

    frozen = freeze_lock(synthetic_corpus)
    assert frozen["tau"] == 0.50 and frozen["heldout"]["n_good"] == 1
    assert (synthetic_corpus / "prescreen.enforce.lock.json").is_file()
    assert frozen["dev"]["n_rows"] == 4 and frozen["dev"]["n_good"] == 1


def _shadow_row(label: str, score: float, split: str) -> dict:
    return {"source": "loop", "split": split, "heldout_label": label, "jev_status": "ok", "max_score": score}


def test_freeze_tau_fallback_and_smallest_zero_drop_tie() -> None:
    """C205, C206: tau is chosen on dev rows only and frozen."""
    assert choose_tau([_shadow_row("non-good", 0.99, "dev")])[0] == NO_GOOD_TAU
    rows = [_shadow_row("good", 0.80, "dev"), _shadow_row("good", 0.20, "dev")]
    tau, rule = choose_tau(rows)
    assert tau == pytest.approx(0.85) and rule["rule"] == "smallest_zero_good_drop"


def test_cp_upper_matches_the_preregistered_design_time_values() -> None:
    """C224, C248: the one-sided 95% Clopper-Pearson upper bounds used by the G2 FRR bar."""
    assert cp_upper(0, 29) == pytest.approx(0.098, abs=0.0005)
    assert cp_upper(0, 59) == pytest.approx(0.050, abs=0.0005)
    assert cp_upper(1, 60) == pytest.approx(0.077, abs=0.0005)
    assert cp_upper(1, 80) == pytest.approx(0.058, abs=0.0005)


def test_fisher_matches_hand_computed_hypergeometric_tail() -> None:
    """C225: the exact one-sided Fisher enrichment test of G3."""
    # good 0/4 dropped, non-good 3/4 dropped: P(X >= 3) = C(4,3) / C(8,3) = 4/56.
    assert fisher_drop_enriched(0, 4, 3, 4) == pytest.approx(4 / 56)


def test_fisher_replay_rounds_only_after_counting_the_whole_tail() -> None:
    # Drawing only junk without replacement gives an independent exact product.
    p = math.prod(Fraction(433 - i, 480 - i) for i in range(52))
    assert fisher_drop_enriched(0, 47, 52, 433) == float(p)
    # With one good drop, both two and three junk drops contribute.
    assert fisher_drop_enriched(1, 4, 2, 4) == (6 * 4 + 4) / 56


def test_irls_recovers_known_logistic_coefficients() -> None:
    """C225, C207: the local logistic rival is fit by IRLS on labels."""
    rng = np.random.default_rng(3)
    n = 5_000
    x = np.column_stack([np.ones(n), rng.normal(size=n), rng.normal(size=n), rng.normal(size=n)])
    beta = np.array([-1.0, 1.5, -2.0, 0.8])
    p = 1.0 / (1.0 + np.exp(-(x @ beta)))
    y = (rng.random(n) < p).astype(float)
    got = irls_logistic(x, y)
    assert np.max(np.abs(got - beta)) < 0.15


def _hash_without_audit(lock_sha: str, tag: str, rho: float = 0.10) -> str:
    for i in range(10_000):
        h = hashlib.sha256(f"{tag}-{i}".encode()).hexdigest()
        if not audit_selected(lock_sha, h, rho):
            return h
    raise AssertionError("no non-audited synthetic hash found")


def _g4_row(task: str, seed: int, iteration: int, parent: str, n: int, calls: int, *, drop: bool = False,
            verdict: str = "NOISE", lock_sha: str = "0" * 64) -> dict:
    return {"source": "loop", "split": "heldout", "task": task, "run_seed": seed, "iteration": iteration,
            "parent_text": parent, "candidate_text": parent + f"\n# candidate {iteration}\n", "calls": calls,
            "verdict": {"verdict": verdict, "n": n},
            "shadow": {"row_id": f"r{iteration}", "lint_action": "DROP" if drop else "PASS",
                       "jev_status": "ok", "max_score": 0.99 if drop else 0.01,
                       "input_digest": _hash_without_audit(lock_sha, f"{task}-{seed}-{iteration}")}}


def test_g4_no_drop_replay_equals_logged_calls_and_planted_drop_saves_known_amount() -> None:
    """C226: G4 forward-simulates the parent cache over the passing subsequence."""
    lock_sha = "1" * 64
    rows = [
        _g4_row("format_duration", 2, 0, "parent", 2, 4, lock_sha=lock_sha),
        _g4_row("format_duration", 2, 1, "parent", 3, 4, lock_sha=lock_sha),
        _g4_row("format_duration", 2, 2, "parent", 4, 5, lock_sha=lock_sha),
    ]
    got = compute_g4(rows, 0.90, lock_sha=lock_sha, rho=0.10, boot=20)
    assert got["calls"] == {"baseline_formula": 13, "stage0_formula": 13, "logged": 13, "with_stage0": 13,
                            "baseline_gap": 0.0}
    assert got["reduction"]["point"] == 0.0

    rows[1]["shadow"]["lint_action"] = "DROP"
    rows[1]["shadow"]["max_score"] = 0.99
    got = compute_g4(rows, 0.90, lock_sha=lock_sha, rho=0.10, boot=20)
    assert got["calls"]["baseline_formula"] == 13 and got["calls"]["stage0_formula"] == 10
    assert got["reduction"]["point"] == pytest.approx(3 / 13)


def test_g4_dropped_accept_is_flagged_and_descendant_savings_are_excluded() -> None:
    """C226: a dropped logged ACCEPT is flagged and its descendants contribute no savings."""
    lock_sha = "2" * 64
    rows = [
        _g4_row("format_duration", 2, 0, "parent", 2, 4, drop=True, verdict="ACCEPT", lock_sha=lock_sha),
        _g4_row("format_duration", 2, 1, "child", 3, 6, lock_sha=lock_sha),
        _g4_row("format_duration", 2, 2, "child", 4, 5, drop=True, lock_sha=lock_sha),
    ]
    got = compute_g4(rows, 0.90, lock_sha=lock_sha, rho=0.10, boot=20)
    assert len(got["dropped_accepts"]) == 1
    assert got["calls"]["baseline_formula"] == 15 and got["calls"]["stage0_formula"] == 11
    assert got["excluded_descendant_savings"] == 5
    assert got["reduction"]["point"] == pytest.approx(4 / 15)


def test_g5_requires_margin_and_reports_enforce_locked(tmp_path: Path) -> None:
    """C227: G5 needs the frozen margin and is not run while enforce is locked."""
    with pytest.raises(FileNotFoundError, match="margin.json"):
        compute_g5(tmp_path)
    atomic_write_json(tmp_path / "margin.json", {"margin": 0.01})
    lock = lock_document("jev", "enforce", shadow_evidence={"n_good": 0})
    atomic_write_json(tmp_path / "prescreen.enforce.lock.json", lock)
    got = compute_g5(tmp_path, boot=5)
    assert got["status"] == "not run: enforce locked" and got["checks"]["enforce_unlocked"] is False


def test_margin_task_stratified_between_run_se_matches_hand_calculation() -> None:
    """C227: m is the task-stratified between-run SE of the v0.2.0 arm."""
    rows = [
        {"task": "a", "heldout_gain": 1.0}, {"task": "a", "heldout_gain": 3.0},
        {"task": "b", "heldout_gain": 2.0}, {"task": "b", "heldout_gain": 6.0},
        {"task": "c", "heldout_gain": 4.0}, {"task": "c", "heldout_gain": 8.0},
    ]
    # Sample variances 2, 8 and 8 over n=2 in each of three equally weighted strata.
    assert stratified_between_run_se(rows) == pytest.approx(((1 + 4 + 4) / 9) ** 0.5)


def test_margin_refuses_overwrite(tmp_path: Path) -> None:
    """C227: the margin is frozen once and never rewritten."""
    (tmp_path / "margin.json").write_text("{}\n", encoding="utf-8")
    with pytest.raises(FileExistsError):
        write_margin(tmp_path)


def _enforce_lock_and_transport(root: Path, rows: list[dict], tmp_path: Path) -> tuple[Path, FixtureTransport]:
    """Pick a deterministic synthetic tau whose planted-like drop is in neither stage's audit sample."""
    base = next(r for r in rows if r["source"] == "loop" and r["run_seed"] == 2 and r["iteration"] == 2)
    for tau in (0.90, 0.91, 0.92, 0.93, 0.94, 0.95):
        doc = lock_document("jev", "enforce", tau=tau, rho=0.10, eps_drop=0.10, shadow_evidence={"n_good": 29})
        sha = lock_sha256(doc)
        request, _tr, blocked = prepare_request(prescreen_input(base), doc, root)
        assert blocked is None and request is not None
        jev_audited = audit_selected(sha, request_key(sha, canonical_json(request)), 0.10)
        lint_audited = audit_selected(sha, input_digest(prescreen_input(base)), 0.10)  # a Stage-0a drop is audited too
        if not jev_audited and not lint_audited:
            lock_path = tmp_path / "prescreen.enforce.lock.json"
            atomic_write_json(lock_path, doc)
            atomic_write_json(tmp_path / SHIP_DECISION_FILE, {"lock_sha256": sha, "ship_rule": "passed"})
            return lock_path, fixture_transport(rows, doc, root, tmp_path / "enforce-fixtures")
    raise AssertionError("no synthetic unaudited lock found")


def test_enforce_runner_logs_screened_rows_for_planted_like_junk(synthetic_corpus: Path, tmp_path: Path,
                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    """C227: the enforce arm refuses to start before the margin is frozen, then runs the AC loop live and logs
    SCREENED rows."""
    rows = read_jsonl(synthetic_corpus / "corpus.jsonl")
    lock_path, transport = _enforce_lock_and_transport(synthetic_corpus, rows, tmp_path)
    monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
    with pytest.raises(FileNotFoundError, match="margin.json"):
        run_enforce_unit("format_duration", 2, lock_path=lock_path, log_root=tmp_path / "no-margin")
    if not (synthetic_corpus / "margin.json").is_file():
        atomic_write_json(synthetic_corpus / "margin.json", {"margin": 0.01})
    bare = tmp_path / "no-decision"
    bare.mkdir()
    (bare / lock_path.name).write_bytes(lock_path.read_bytes())
    with pytest.raises(ValueError, match="ship rule passed"):  # STATEMENT-V03 ship rule: no passed decision, no run
        run_enforce_unit("format_duration", 2, lock_path=bare / lock_path.name, log_root=synthetic_corpus)
    old = loop.PROPOSALS
    loop.PROPOSALS = 4
    try:
        doc = run_enforce_unit("format_duration", 2, lock_path=lock_path,
                               proposer=FakeProposer("format_duration"), log_root=synthetic_corpus,
                               sandbox=Sandbox(workers=4), transport=transport)
    finally:
        loop.PROPOSALS = old
    assert doc["prescreen"]["mode"] == "enforce"
    unit_rows = read_jsonl(synthetic_corpus / "enforce" / "format_duration" / "seed2" / "proposals.jsonl")
    screened = unit_rows[2]["verdict"]
    assert screened["verdict"] == "SCREENED" and screened["calls"] == 0
    assert screened["prescreen"]["action"] == "DROP" and screened["prescreen"]["status"] == "ok"
    assert unit_rows[3]["verdict"]["verdict"] == "ACCEPT"
    assert (synthetic_corpus / "enforce" / "format_duration" / "seed2" / "heldout.json").is_file()


def test_s0_g2_writes_undetermined_result_below_n_good_floor(synthetic_corpus: Path, tmp_path: Path,
                                                             monkeypatch: pytest.MonkeyPatch) -> None:
    """C224: below n_good = 29 the G2 arm reports undetermined, not a pass."""
    if not (synthetic_corpus / "shadow.jsonl").is_file():
        rows = read_jsonl(synthetic_corpus / "corpus.jsonl")
        transport = fixture_transport(rows, lock_document("jev", "shadow"), synthetic_corpus, tmp_path / "fx")
        monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
        screen_corpus(synthetic_corpus, transport=transport)
        freeze_lock(synthetic_corpus)
    rc = s0.main(["g2", "--log-root", str(synthetic_corpus), "--out", str(tmp_path)])
    assert rc == 0
    doc = json.loads((tmp_path / "S0G2.json").read_text(encoding="utf-8"))
    assert doc["arm"] == "S0G2" and doc["passed"] is None and doc["config"]["status"] == "undetermined"


def test_g4_audited_drops_are_paid_not_saved() -> None:
    """C201, C226: an audited would-be DROP reaches the gate, so its eval calls are not counted as savings."""
    lock_sha = "3" * 64
    rows = [_g4_row("format_duration", 2, i, "parent", n, c, lock_sha=lock_sha)
            for i, (n, c) in enumerate(((2, 4), (3, 4), (4, 5)))]
    for h in (hashlib.sha256(f"audit-{i}".encode()).hexdigest() for i in range(10_000)):
        if audit_selected(lock_sha, h, 0.10):
            rows[1]["shadow"].update(lint_action="DROP", max_score=0.99, input_digest=h)
            break
    got = compute_g4(rows, 0.90, lock_sha=lock_sha, rho=0.10, boot=20)
    assert got["audited_drops_paid"] == 1
    assert got["calls"]["stage0_formula"] == got["calls"]["baseline_formula"] and got["reduction"]["point"] == 0.0


def test_split_is_by_loop_run_and_the_rival_never_reads_jev_outputs() -> None:
    """C205, C207: every edit of a run shares its split; the rival's features ignore the Jev scores."""
    from bench.ac.corpus import split_for
    from bench.ac.scoring import design_matrix

    assert {split_for(1)} == {"dev"} and {split_for(2), split_for(3)} == {"heldout"}
    row = _g4_row("format_duration", 2, 0, "parent", 2, 4)
    row["selection"] = [{"candidate": "parent", "case": "c", "seed": 1, "split": "selection", "score": 0.0},
                        {"candidate": "child", "case": "c", "seed": 1, "split": "selection", "score": 1.0}]
    other = json.loads(json.dumps(row))
    other["shadow"].update(max_score=0.01, scores={"degenerate": 0.01}, lint_action="DROP")
    assert np.array_equal(design_matrix([row]), design_matrix([other]))


def test_g4_audit_uses_the_enforce_lock_hash_of_the_canonical_request() -> None:
    """C197, C226: a Stage-0b drop is audited in the replay exactly as enforce would audit it, by
    request_key(enforce lock sha, canonical request), never by the shadow-lock request hash; no key fails closed."""
    from ams_gate.prescreen.store import request_key

    lock_sha = "5" * 64
    rows = [_g4_row("format_duration", 2, i, "parent", 3, 4, lock_sha=lock_sha) for i in range(3)]
    for i in range(10_000):
        canonical = '{"q":' + str(i) + '}'
        if audit_selected(lock_sha, request_key(lock_sha, canonical), 0.10):
            break
    rows[1]["shadow"].update(lint_action="PASS", max_score=0.99, request_canonical=canonical,
                             request_hash=_hash_without_audit(lock_sha, "shadow-lock"))
    got = compute_g4(rows, 0.90, lock_sha=lock_sha, rho=0.10, boot=20)
    assert got["audited_drops_paid"] == 1
    rows[1]["shadow"].pop("request_canonical")
    import pytest

    with pytest.raises(ValueError, match="no audit key"):
        compute_g4(rows, 0.90, lock_sha=lock_sha, rho=0.10, boot=20)


def test_g4_reports_no_reduction_when_the_formula_undercounts_logged_calls_and_nothing_drops() -> None:
    """C226: with zero drops the reduction is exactly 0 even when logged calls exceed the epoch formula (each cached
    gate pays one parent call for its first row); savings are measured in the logged accounting."""
    rows = [_g4_row(task, seed, i, "parent", n, n + 4) for task in ("format_duration", "title_case", "wrap_text")
            for seed in (2, 3, 4) for i, n in enumerate((5, 6, 7))]
    got = compute_g4(rows, 0.90, lock_sha="0" * 64, rho=0.10, boot=50)
    assert got["calls"]["logged"] > got["calls"]["baseline_formula"]
    assert got["drops"] == 0 and got["reduction"]["point"] == 0.0 and got["reduction"]["bootstrap_lower"] == 0.0


def _row(split: str, label: str, *, source: str = "loop", score: float = 0.01, lint: str = "PASS", seed: int = 1,
         i: int = 0) -> dict:
    return {"split": split, "heldout_label": label, "source": source, "task": "t", "run_seed": seed,
            "parent_text": "def f():\n    return 1\n", "candidate_text": f"def f():\n    return {i}\n",
            "selection": [{"candidate": "parent", "split": "selection", "score": 0.0},
                          {"candidate": "child", "split": "selection", "score": 0.1 * (i % 3)}],
            "verdict": {"verdict": "REJECT"},
            "shadow": {"jev_status": "ok", "max_score": score, "lint_action": lint}}


def test_g3_is_undetermined_when_dev_has_no_good_edits() -> None:
    """C225: with no dev good edits the rival threshold cannot be matched to Jev's dev FRR, so G3 cannot pass."""
    from bench.ac.scoring import compute_g3

    rows = [_row("dev", "non-good", i=i) for i in range(4)]
    rows += [_row("heldout", "good", seed=2, i=i) for i in range(5)]
    rows += [_row("heldout", "non-good", score=0.97, seed=2 + i % 2, i=i) for i in range(6)]
    got = compute_g3(rows, 0.5, boot=50)
    assert got["status"] == "undetermined"
    assert got["checks"]["rival_fit_has_dev_good"] is False


def test_g2_planted_class_with_no_rows_is_undetermined_not_recall_zero() -> None:
    """C224: an empty claimed planted class reports n = 0 and no recall; it can neither pass nor fail G2."""
    from bench.ac.scoring import compute_g2

    rows = [_row("heldout", "good", seed=2, i=i) for i in range(30)]
    for cls in ("noop", "restate", "paste_answers", "off_task"):
        rows += [_row("heldout", "non-good", source=f"planted:{cls}", score=0.97, lint="DROP", i=i) for i in range(3)]
    got = compute_g2(rows, 0.5)
    r = got["recall"]["stage0b"]["weaken_check"]
    assert r["n"] == 0 and r["recall"] is None
    assert got["status"] == "undetermined"
    assert got["checks_by_stage"]["stage0b"]["recall_claims"] is None


def test_g2_reports_checks_per_stage_so_lint_can_ship_without_jev() -> None:
    """C224: Stage-0a's G2 rows pass on their own while Stage-0b fails its recall."""
    from bench.ac.scoring import compute_g2

    rows = [_row("heldout", "good", seed=2, i=i) for i in range(30)]
    for cls in ("noop", "restate", "paste_answers", "off_task", "weaken_check"):
        lint = "DROP" if cls in ("noop", "paste_answers") else "PASS"
        rows += [_row("heldout", "non-good", source=f"planted:{cls}", score=0.01, lint=lint, i=i) for i in range(3)]
    got = compute_g2(rows, 0.5)
    assert got["status_by_stage"] == {"stage0a": "pass", "stage0b": "fail"}
    assert all(got["checks_by_stage"]["stage0a"].values())
    assert got["checks_by_stage"]["stage0b"]["recall_claims"] is False
    assert got["status"] == "fail"


def test_c247_evaluation_statistics_use_the_preregistered_parameters() -> None:
    """C247: bootstrap 10,000 resamples with seed 7; simulation RNG rooted at [arm_seed, cell, gate]; Wilson rates."""
    from bench import common, g1, g8
    from bench.ac.scoring import BOOT_RESAMPLES, BOOT_SEED

    assert (BOOT_RESAMPLES, BOOT_SEED) == (10_000, 7)
    assert (g1.SEED, g8.SEED) == (401, 408)
    assert g1.stream_parts(g1.CELLS[2], 5).entropy == [401, 2, 5]
    assert np.random.default_rng(g1.stream_parts(g1.CELLS[2], 5)).random() == np.random.default_rng([401, 2, 5]).random()
    m = common.rate_metric(3, 10)
    assert (m["ci_low"], m["ci_high"]) == common.wilson(3, 10)


def test_rows_jev_never_answered_are_not_counted_as_screened_good_edits() -> None:
    """C203, C224, C250: a good edit whose Jev call failed was not screened, so it is neither in the lock's n_good nor in
    Stage-0b's FRR; it still counts as junk Jev missed, and the error count is reported."""
    from bench.ac.freeze import _counts, choose_tau
    from bench.ac.scoring import compute_g2, compute_g3

    def failed(row: dict) -> dict:
        row["shadow"].update(jev_status="error:network", max_score=None)
        return row

    held = [failed(_row("heldout", "good", seed=2, i=i)) for i in range(29)]
    for cls in ("noop", "restate", "paste_answers", "off_task", "weaken_check"):
        held += [_row("heldout", "non-good", source=f"planted:{cls}", score=0.97, lint="DROP", i=i) for i in range(3)]
    got = compute_g2(held, 0.5)
    assert got["frr"]["stage0b"]["n"] == 0 and got["n_good_jev_unanswered"] == 29
    assert got["status_by_stage"]["stage0b"] == "undetermined"
    assert got["status_by_stage"]["stage0a"] == "pass"
    flat = [{**r, **r["shadow"]} for r in held]
    assert _counts(flat, 0.5)["n_good"] == 0
    dev = [failed(_row("dev", "good", i=i)) for i in range(3)] + [_row("dev", "non-good", i=9)]
    assert choose_tau([{**r, **r["shadow"], "source": "loop"} for r in dev])[1]["n_good"] == 0
    g3 = compute_g3(dev + held + [_row("heldout", "good", seed=3, i=50)], 0.5, boot=20)
    assert g3["fisher"]["good_n"] == 1 and g3["fisher"]["good_jev_unanswered"] == 29


def test_a_logged_accept_jev_drops_counts_against_g2() -> None:
    """C224, C226: a logged ACCEPT that Stage 0b drops counts against G2 as a false drop, even when the held-out
    labels did not confirm it good."""
    from bench.ac.scoring import compute_g2

    held = [_row("heldout", "good", seed=2, i=i) for i in range(30)]
    for cls in ("noop", "restate", "paste_answers", "off_task", "weaken_check"):
        held += [_row("heldout", "non-good", source=f"planted:{cls}", score=0.97, lint="DROP", i=i) for i in range(3)]
    base = compute_g2(held, 0.5)["frr"]["stage0b"]
    accept = _row("heldout", "non-good", score=0.97, seed=3, i=99)
    accept["verdict"] = {"verdict": "ACCEPT"}
    got = compute_g2([*held, accept], 0.5)
    assert got["frr"]["stage0b"]["drop"] == base["drop"] + 1 and got["frr"]["stage0b"]["n"] == base["n"] + 1
    assert got["jev_logged_accept_drops_not_good"] == 1


def test_g5_is_undetermined_when_the_screen_dropped_nothing() -> None:
    """C228, C252: G5 measures Stage 0 end to end; with zero Stage-0 drops (enforced or audited) in the enforce runs the
    arm cannot pass, because any call difference is then run-to-run noise (the committed AC logs are that case)."""
    from bench.ac.loop import LOG_ROOT

    got = compute_g5(LOG_ROOT, boot=50)
    assert got["stage0_drops"] == 0
    assert got["status"].startswith("undetermined") and got["checks"]["screen_dropped_an_edit"] is False
    # G5 reads the ship decision beside the lock: the committed AC decision is failed, so the arm cannot pass
    assert got["ship_rule"] == "failed" and got["checks"]["ship_decision_passed"] is False


def test_g5_counts_enforced_and_audited_stage0_drops(tmp_path: Path) -> None:
    """C228: the drop count G5 needs reads SCREENED verdicts and audited DROPs from the unit's gate ledger."""
    import json

    from bench.ac.scoring import _stage0_drops

    led = tmp_path / "ams-gate" / "log"
    led.mkdir(parents=True)
    rows = [{"verdict": {"verdict": "SCREENED", "prescreen": {"action": "DROP"}}},
            {"verdict": {"verdict": "ACCEPT", "prescreen": {"action": "DROP", "audited": True}}},
            {"verdict": {"verdict": "NOISE", "prescreen": {"action": "PASS"}}}]
    (led / "verdicts.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    assert _stage0_drops(tmp_path) == 2
    assert _stage0_drops(tmp_path / "missing") == 0


def test_g3_rival_never_sees_heldout_labels() -> None:
    """C226 (STATEMENT-V03 G3): the rival is fit on dev-run gate labels only; flipping every held-out label of the dev
    rows leaves the fitted rival unchanged."""
    import copy

    from bench.ac.loop import LOG_ROOT
    from bench.ac.scoring import fit_rival, load_joined

    rows = load_joined(LOG_ROOT)
    flipped = copy.deepcopy(rows)
    for r in flipped:
        if r.get("split") == "dev":
            r["heldout_label"] = "good" if r["heldout_label"] != "good" else "non-good"
    a, b = fit_rival(rows, 0.9), fit_rival(flipped, 0.9)
    assert a["beta"] == b["beta"] and a["threshold"] == b["threshold"] and a["label_source"] == "dev_gate_verdict"
