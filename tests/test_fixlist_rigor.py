"""Red-first regression tests for the ams-gate@7360212 design-gate fixlist (serious ledger, unstated, open, plain)."""

from __future__ import annotations

import http.client
import json
import math
import urllib.error
from pathlib import Path

import numpy as np
import pytest

from ams_gate import gate
from ams_gate.auto import cache as cache_mod
from ams_gate.auto import planner
from ams_gate.auto.engine import Core, Gate, rotate_parent_stream
from ams_gate.auto.many import gate_many, read_ledger
from ams_gate.cli import main as cli_main
from ams_gate.contracts import EvalRecord
from ams_gate.prescreen.jev import JevNetworkError, _urllib_transport, prepare_request, screen_jev
from ams_gate.prescreen.killswitch import ensure_state, load_state, record_outcome, save_state
from ams_gate.prescreen.lint import lint
from ams_gate.prescreen.lock import lock_document
from ams_gate.prescreen.scrub import filter_diff, has_hit
from ams_gate.prescreen.store import read_spend
from ams_gate.prescreen.types import PreScreenInput

pytestmark = pytest.mark.filterwarnings("ignore::ams_gate.auto.tpath.AsymptoticContractWarning")
CASES = [f"c{i:03d}" for i in range(200)]


def _det_binary(p_parent: float, p_child: float, counter: dict[str, int] | None = None):
    def ev(cand: str, case: str, seed: int) -> bool:
        if counter is not None:
            counter[cand] = counter.get(cand, 0) + 1
        h = cache_mod.H(cand, case, seed) / 2**63
        return bool(h < (p_child if cand != "parent" else p_parent))

    return ev


# Claims: C102
def test_c102_offline_bool_records_route_to_exact_not_error() -> None:
    """Offline EvalRecords carrying bool scores auto-route to EXACT (type_source='bool') rather than ERROR on T."""
    recs = []
    for i in range(25):
        recs.append(EvalRecord("parent", f"c{i}", 0, "confirm", False))
        recs.append(EvalRecord("child", f"c{i}", 0, "confirm", True))
    v = gate(records=recs, parent="parent", child="child", cases=[f"c{i}" for i in range(25)], max_pairs=25)
    assert v.route == "EXACT"
    assert v.type_source == "bool"
    assert v.verdict == "ACCEPT"


# Claims: C121
def test_c121_scorer_version_and_executor_flags_isolate_parent_cache(tmp_path: Path) -> None:
    """gate_auto and rotate_parent_stream forward scorer_version and executor_flags into eval_config_sha."""
    root = str(tmp_path)
    cnt1: dict[str, int] = {}
    v1 = gate(
        _det_binary(0.5, 0.5, cnt1), child="c1", cases=CASES[:60], outcome="binary",
        cache=True, parent_id="P", cache_root=root, eval_id="ev",
        scorer_version="v1", executor_flags={"temp": 0.0},
    )
    assert v1.route == "EXACT" and v1.cached_parent_calls == 0

    # Same scorer_version + executor_flags reuses cache
    cnt2: dict[str, int] = {}
    v2 = gate(
        _det_binary(0.5, 0.5, cnt2), child="c2", cases=CASES[:60], outcome="binary",
        cache=True, parent_id="P", cache_root=root, eval_id="ev",
        scorer_version="v1", executor_flags={"temp": 0.0},
    )
    assert v2.cached_parent_calls > 0

    # Different scorer_version must NOT reuse v1 cache
    cnt3: dict[str, int] = {}
    v3 = gate(
        _det_binary(0.5, 0.5, cnt3), child="c3", cases=CASES[:60], outcome="binary",
        cache=True, parent_id="P", cache_root=root, eval_id="ev",
        scorer_version="v2", executor_flags={"temp": 0.0},
    )
    assert v3.cached_parent_calls == 0

    # Different executor_flags must NOT reuse v1 cache
    cnt4: dict[str, int] = {}
    v4 = gate(
        _det_binary(0.5, 0.5, cnt4), child="c4", cases=CASES[:60], outcome="binary",
        cache=True, parent_id="P", cache_root=root, eval_id="ev",
        scorer_version="v1", executor_flags={"temp": 0.7},
    )
    assert v4.cached_parent_calls == 0

    # rotate_parent_stream with matching scorer_version/executor_flags rotates the exact stream
    rotate_parent_stream(
        _det_binary(0.5, 0.5), parent="P", cases=CASES[:60], root=root, eval_id="ev",
        scorer_version="v1", executor_flags={"temp": 0.0},
    )
    v5 = gate(
        _det_binary(0.5, 0.5), child="c5", cases=CASES[:60], outcome="binary",
        cache=True, parent_id="P", cache_root=root, eval_id="ev",
        scorer_version="v1", executor_flags={"temp": 0.0},
    )
    assert v5.cached_parent_calls == 0


# Claims: C122, C158
def test_c122_c158_gate_many_default_is_in_contract_and_rotates_on_any_cached_child(tmp_path: Path) -> None:
    """Default gate_many logs in_contract=True (DESIGN-V02 6) and rotates/folds whenever any child used the cache."""
    sd = str(tmp_path)
    winner, _out = gate_many(
        _det_binary(0.1, 0.9), parent="parent", children=["child1", "child2"],
        cases=CASES[:40], state_dir=sd, eval_id="ev_many",
    )
    assert winner is not None
    led = read_ledger(sd)
    assert len(led) == 2
    assert all(e["in_contract"] is True for e in led)

    # Verify parent stream rotates and parked audited outcome folds on gate_many ACCEPT
    sd2 = str(tmp_path / "mixed")
    ensure_state(sd2, 0.10)
    record_outcome(sd2, True)
    assert len(load_state(sd2)["pending"]) == 1
    sha = cache_mod.eval_config_sha("ev_mix", CASES[:30])
    stream_before = cache_mod.ParentStream("parent", CASES[:30], sha, sd2)
    gen_before = stream_before.generation
    stream_before.store(1, 0.0)
    w2, _ = gate_many(
        _det_binary(0.1, 0.9), parent="parent", children=["c1", "c2"],
        cases=CASES[:30], state_dir=sd2, eval_id="ev_mix",
    )
    assert w2 is not None
    assert cache_mod.ParentStream("parent", CASES[:30], sha, sd2).generation == gen_before + 1
    assert load_state(sd2)["pending"] == []


# Claims: C124
def test_c124_sim_power_includes_futility() -> None:
    """planner._sim_power must include planned futility so make_plan power matches predict() with futility active."""
    pl = planner.make_plan("BET-FIXED", max_pairs=100, min_effect=0.15, sd=0.30, r=1.0, sims=800, seed=7)
    pred = planner.predict(pl, deltas=(0.15,), R=800, seed=7)["deltas"][repr(0.15)]
    assert pl.achieved_power is not None
    # With futility included in _sim_power, make_plan achieved_power matches predict()'s P(ACCEPT) closely
    assert abs(pl.achieved_power - pred["p_accept"]) < 0.03

    # Also verify _sim_power directly reflects futility (lower than min_effect=None when delta=0.12, sd=0.30, H=100)
    pw_with_fut = planner._sim_power("BET-FIXED", 100, 1, 0.12, 0.05, 0.0, 1.0, 1000, 0, min_effect=0.12, sd=0.30)
    pw_no_fut = planner._sim_power("BET-FIXED", 100, 1, 0.12, 0.05, 0.0, 1.0, 1000, 0, min_effect=None, sd=0.30)
    assert pw_with_fut < pw_no_fut


# Claims: C135
def test_c135_stratified_decision_uses_weighted_composite_not_pooled_mean() -> None:
    """Unequal strata_weights: 60 stratum-A (+0.50, w=0.1) + 5 stratum-B (-0.20, w=0.9) has composite -0.13 -> REJECT."""
    cases_a = [f"a{i:02d}" for i in range(60)]
    cases_b = [f"b{i:02d}" for i in range(5)]
    all_cases = cases_a + cases_b
    strata = {**{c: "A" for c in cases_a}, **{c: "B" for c in cases_b}}
    weights = {"A": 0.1, "B": 0.9}

    rng = np.random.default_rng(42)
    noise_a = rng.normal(0.0, 0.01, size=60)
    noise_b = rng.normal(0.0, 0.01, size=5)
    recs = []
    for i, c in enumerate(cases_a):
        recs.append(EvalRecord("parent", c, 0, "confirm", 0.0))
        recs.append(EvalRecord("child", c, 0, "confirm", float(0.50 + noise_a[i])))
    for i, c in enumerate(cases_b):
        recs.append(EvalRecord("parent", c, 0, "confirm", 0.0))
        recs.append(EvalRecord("child", c, 0, "confirm", float(-0.20 + noise_b[i])))

    v = gate(
        records=recs, parent="parent", child="child", cases=all_cases,
        outcome="unbounded", max_pairs=65, strata=strata, strata_weights=weights,
    )
    assert v.verdict == "REJECT"
    assert math.isclose(v.paired_gain, -0.13, abs_tol=0.02)
    assert v.ci_high < 0.0


# Unstated U3
def test_u3_offline_t_allows_selection_case_on_fresh_seed_while_exact_refuses() -> None:
    """DESIGN-V02 4.2: case-level selection exclusion applies to EXACT; T allows fresh seeds on selection cases."""
    cases = [f"c{i}" for i in range(15)]
    sel = [
        EvalRecord("parent", "c0", 0, "selection", 0.1),
        EvalRecord("child", "c0", 0, "selection", 0.5),
    ]
    confirm_t = []
    for i, c in enumerate(cases):
        confirm_t.append(EvalRecord("parent", c, 1, "confirm", 0.1))
        confirm_t.append(EvalRecord("child", c, 1, "confirm", 0.55 + 0.01 * i))
    v_t = gate(records=confirm_t, selection=sel, cases=cases, outcome="unbounded", max_pairs=15)
    assert v_t.route == "T" and v_t.verdict == "ACCEPT" and v_t.n == 15

    # EXACT still enforces case-level disjointness (DESIGN-V02 4.2)
    core_ex = Core("EXACT", 10, 1, 0.05, 0.20, 0.0, None, 1.0)
    g_ex = Gate(core_ex, schedule=None, sel_keys={("c0", 0)}, sel_cases={"c0"})
    with pytest.raises(ValueError, match="overlaps the selection"):
        g_ex.step([EvalRecord("parent", "c0", 1, "confirm", 0.0)])


# Open R12 & Plain 1
def test_lint_canonical_isolates_class_and_nested_scopes() -> None:
    """Stage-0a AST canonicalizer must not conflate ClassDef attributes or nested params with outer locals."""
    parent = (
        "def make():\n"
        "    a = 1\n"
        "    class C:\n"
        "        a = 2\n"
        "    return C\n"
    )
    child = (
        "def make():\n"
        "    b = 1\n"
        "    class C:\n"
        "        b = 2\n"
        "    return C\n"
    )
    r = lint(PreScreenInput(candidate_text=child, parent_text=parent, kind="code"))
    assert r.action == "PASS"

    # Nested function parameter must not be renamed by outer local mapping
    parent_nested = "def f():\n    x = 1\n    def g(x=2):\n        return x\n    return g\n"
    child_nested = "def f():\n    y = 1\n    def g(x=2):\n        return y\n    return g\n"
    r2 = lint(PreScreenInput(candidate_text=child_nested, parent_text=parent_nested, kind="code"))
    assert r2.action == "PASS"


# Open R3
def test_lint_catches_repr_escaped_multiline_case_target() -> None:
    """Stage-0a answer_leak detects multiline case_targets pasted as Python repr strings (escaped \\n)."""
    parent = "def solve(x):\n    return str(x)\n"
    target = "line one\nline two"
    child = f"def solve(x):\n    if x == 1:\n        return {target!r}\n    return str(x)\n"
    r = lint(PreScreenInput(candidate_text=child, parent_text=parent, kind="code", case_targets=(target,)))
    assert r.action == "DROP" and r.reason == "answer_leak"


# Plain 2 & Plain 9
def test_scrub_deny_space_timestamps_and_basic_english_prose() -> None:
    """filter_diff strips space-delimited timestamps in ---/+++ headers; _AUTH ignores 'basic examples'."""
    diff = (
        "--- a/secret.env 2026-01-01 00:00:00 +0000\n"
        "+++ b/secret.env 2026-01-01 00:00:01 +0000\n"
        "@@ -1 +1 @@\n-old\n+SECRET_VALUE=12345\n"
        "--- a/app.py 2026-01-01 00:00:00 +0000\n"
        "+++ b/app.py 2026-01-01 00:00:01 +0000\n"
        "@@ -1 +1 @@\n-x = 1\n+x = 2\n"
    )
    filtered = filter_diff(diff, ["*.env"])
    assert filtered is not None
    assert "SECRET_VALUE" not in filtered
    assert "x = 2" in filtered

    assert not has_hit("Here are some basic examples and a basic function for the basic solution.")
    assert has_hit("Basic dGVzdA==")
    assert has_hit("Authorization: Basic dGVzdA==")


# Open R11 & Plain 3
def test_prepare_request_allows_repo_internal_paths_under_home(tmp_path: Path) -> None:
    """Repo-internal absolute paths under /home/... are normalized relative before scrub check."""
    cwd = Path.cwd().resolve()
    assert str(cwd).startswith(("/home/", "/Users/"))
    internal_path = f"{cwd}/ams_gate/cli.py"
    doc = lock_document("jev", "shadow")
    inp = PreScreenInput(
        candidate_text=f"See {internal_path} for details",
        parent_text="See old file",
        diff=None,
    )
    req, _trunc, blocked = prepare_request(inp, doc, tmp_path)
    assert blocked is None and req is not None
    assert "ams_gate/cli.py" in req["state"]["candidate"]
    assert str(cwd) not in req["state"]["candidate"]

    # Outside home path still blocks judged text!
    inp_out = PreScreenInput(candidate_text="See /home/otheruser/private.key", parent_text="old")
    req_out, _, blocked_out = prepare_request(inp_out, doc, tmp_path)
    assert req_out is None and blocked_out == "scrub"


# Plain 4
def test_tripped_killswitch_does_not_disable_shadow_mode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A tripped kill switch disables enforce mode, never shadow mode recalibration."""
    state = ensure_state(tmp_path, 0.10)
    state["tripped"] = True
    save_state(tmp_path, state)
    monkeypatch.setenv("TYPESAFE_API_KEY", "ts_key")
    doc = lock_document("jev", "shadow")

    def fake_transport(url, body, key, timeout_s):
        payload = {
            "model": doc["model_id"],
            "answers": {
                "degenerate": {"type": "noul", "noul": 0.1},
                "answer_leak": {"type": "noul", "noul": 0.1},
            },
            "usage": {"input_tokens": 10, "output_tokens": 2},
        }
        return 200, {}, json.dumps(payload).encode("utf-8")

    res = screen_jev(
        PreScreenInput(candidate_text="new rule", parent_text="old rule"),
        state_dir=tmp_path, lock_sha="abc", lock_doc=doc,
        allow_egress="typesafe", no_traces=True, enforce=False, _transport=fake_transport,
    )
    assert res.status == "ok"


# Plain 5
def test_read_spend_rejects_nan_and_infinity(tmp_path: Path) -> None:
    """read_spend must reject NaN/Infinity total_usd so spend_cap_usd cannot be bypassed."""
    p = tmp_path / "prescreen" / "spend.json"
    p.parent.mkdir(parents=True)
    for bad_val in ("NaN", "Infinity", "-Infinity"):
        p.write_text(f'{{"input_tokens": 10, "calls": 1, "total_usd": {bad_val}}}', encoding="utf-8")
        with pytest.raises(OSError):
            read_spend(tmp_path)


# Plain 7
def test_cli_run_populates_prescreen_selection_from_records_and_selection(tmp_path: Path) -> None:
    """cli_run populates PreScreenInput.selection so selection case IDs are excluded from answer_leak."""
    case_id = "case-abc1234"
    cand_file = tmp_path / "cand.txt"
    parent_file = tmp_path / "parent.txt"
    targets_file = tmp_path / "targets.txt"
    sel_file = tmp_path / "sel.jsonl"
    rec_file = tmp_path / "rec.jsonl"

    cand_file.write_text(f"use {case_id} cleanly", encoding="utf-8")
    parent_file.write_text("base prompt", encoding="utf-8")
    targets_file.write_text(f"{case_id}\n", encoding="utf-8")
    sel_file.write_text(
        json.dumps({"candidate": "parent", "case": case_id, "seed": 0, "split": "selection", "score": 0.0}) + "\n",
        encoding="utf-8",
    )
    recs = []
    for i in range(12):
        recs.append({"candidate": "parent", "case": f"c{i}", "seed": 1, "split": "confirm", "score": 0.0})
        recs.append({"candidate": "child", "case": f"c{i}", "seed": 1, "split": "confirm", "score": 1.0})
    rec_file.write_text("\n".join(json.dumps(r) for r in recs) + "\n", encoding="utf-8")

    rc = cli_main([
        "run", "--records", str(rec_file), "--selection", str(sel_file),
        "--outcome", "binary", "--state-dir", str(tmp_path / "st"),
        "--prescreen", "lint", "--prescreen-mode", "enforce",
        "--candidate-text", str(cand_file), "--parent-text", str(parent_file),
        "--case-targets", str(targets_file), "--json",
    ])
    # Must NOT be SCREENED (exit 16) because case_id is in --selection!
    assert rc != 16


# Plain 8
def test_urllib_transport_catches_incomplete_read_on_http_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """_read_until errors inside except HTTPError map to JevNetworkError instead of escaping."""
    class BrokenErr(urllib.error.HTTPError):
        def read1(self, n=-1):
            raise http.client.IncompleteRead(b"partial")

        def read(self, n=-1):
            raise http.client.IncompleteRead(b"partial")

    class FakeOpener:
        def open(self, req, timeout=None):
            raise BrokenErr(req.full_url, 502, "Bad Gateway", {}, None)

    monkeypatch.setattr("urllib.request.build_opener", lambda *a, **kw: FakeOpener())
    with pytest.raises(JevNetworkError):
        _urllib_transport("http://127.0.0.1:9999/v1", b"{}", "k", 2.0)


# Plain 6
def test_offline_auto_with_case_list_handles_per_case_distinct_seeds() -> None:
    """Offline mode='auto' with cases= works when each confirm case carries its own distinct seed (stream seeds)."""
    cases = [f"c{i:02d}" for i in range(15)]
    recs = []
    for i, c in enumerate(cases):
        s = 1000 + i * 7  # distinct per-case seed
        recs.append(EvalRecord("parent", c, s, "confirm", 0.0))
        recs.append(EvalRecord("child", c, s, "confirm", 1.0))
    v = gate(records=recs, cases=cases, outcome="binary", max_pairs=15)
    assert v.verdict == "ACCEPT"
    assert v.n >= 10
    assert len(v.fresh_seeds) == v.n


# Claims: C265
def test_c265_wilcoxon_tost_exact_above_25_and_hl_ci_inversion() -> None:
    """wilcoxon_tost uses exact signed-rank DP beyond n=25 and exact Hodges-Lehmann CI inversion."""
    from ams_gate.stats.core import _wilcoxon_greater_p, wilcoxon_tost

    # n=30 with rank 1 negative and ranks 2..30 positive => W- = 1, exact P(W- <= 1) = 2 / 2^30
    n = 30
    base = [0.0] * n
    cand = [-0.01] + [0.02 + 0.01 * i for i in range(1, n)]
    res = wilcoxon_tost(base, cand, margin=0.05, alpha=0.05)
    assert res["p_better"] == pytest.approx(2.0 / (1 << n), rel=1e-12, abs=0.0)
    assert res["verdict"] == "BETTER"

    # Moderate tail at n=30: exact DP must match exact combinatorial count (differs from normal approx)
    diffs_30 = [(-1.0 if i in (0, 3, 7, 11, 16, 20) else 1.0) * (i + 1.0) * 0.01 for i in range(n)]
    res_mod = wilcoxon_tost([0.0] * n, diffs_30, margin=0.25, alpha=0.05)
    w_minus = 1 + 4 + 8 + 12 + 17 + 21  # 63
    dp = [0] * (w_minus + 1)
    dp[0] = 1
    for r in range(1, n + 1):
        for s in range(w_minus, r - 1, -1):
            dp[s] += dp[s - r]
    exact_p_better = sum(dp) / (1 << n)
    assert res_mod["p_better"] == pytest.approx(exact_p_better, rel=1e-12, abs=0.0)

    # Exact Hodges-Lehmann CI duality for n=6 (no off-by-one anti-conservatism)
    diffs_6 = [1.0, 2.1, 3.7, 6.2, 10.5, 19.3]
    res_6 = wilcoxon_tost([0.0] * 6, diffs_6, margin=50.0, alpha=0.05)
    walsh_6 = sorted(0.5 * (diffs_6[i] + diffs_6[j]) for i in range(6) for j in range(i, 6))
    # For n=6, alpha=0.05: P(W <= 2) = 3/64 < 0.05, P(W <= 3) = 5/64 > 0.05 => exact CI is [walsh[2], walsh[18]]
    assert res_6["ci90_low"] == walsh_6[2]
    assert res_6["ci90_high"] == walsh_6[-3]
    assert _wilcoxon_greater_p(diffs_6, res_6["ci90_low"] - 1e-6) < 0.05
    assert _wilcoxon_greater_p(diffs_6, res_6["ci90_low"] + 1e-6) >= 0.05

    # Exact Hodges-Lehmann CI duality for n=30 (no normal approximation)
    diffs_30_strict = [0.05 + 0.03 * i + 0.0007 * (i * i % 13) for i in range(n)]
    res_30_ci = wilcoxon_tost([0.0] * n, diffs_30_strict, margin=5.0, alpha=0.05)
    assert _wilcoxon_greater_p(diffs_30_strict, res_30_ci["ci90_low"] - 1e-6) < 0.05
    assert _wilcoxon_greater_p(diffs_30_strict, res_30_ci["ci90_low"] + 1e-6) >= 0.05
    assert _wilcoxon_greater_p([-d for d in diffs_30_strict], -(res_30_ci["ci90_high"] + 1e-6)) < 0.05
    assert _wilcoxon_greater_p([-d for d in diffs_30_strict], -(res_30_ci["ci90_high"] - 1e-6)) >= 0.05


# Claims: C192, C196
def test_u2_jev_accepts_valid_answers_without_output_tokens_or_usage_and_bounds_spend(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Valid model and answers are not discarded when output_tokens or usage is absent; spend remains bounded."""
    monkeypatch.setenv("TYPESAFE_API_KEY", "ts_key")
    doc = lock_document("jev", "enforce", shadow_evidence={"n_good": 29})
    doc["tau"] = 0.90

    # Missing output_tokens only
    def transport_no_out(url, body, key, timeout_s):
        payload = {
            "model": doc["model_id"],
            "answers": {
                "degenerate": {"type": "noul", "noul": 0.96},
                "answer_leak": {"type": "noul", "noul": 0.02},
            },
            "usage": {"input_tokens": 75},
        }
        return 200, {}, json.dumps(payload).encode("utf-8")

    sd1 = tmp_path / "no_out"
    res1 = screen_jev(
        PreScreenInput(candidate_text="new text a", parent_text="old text a"),
        state_dir=sd1, lock_sha="sha1", lock_doc=doc,
        allow_egress="typesafe", no_traces=True, enforce=False, _transport=transport_no_out,
    )
    assert res1.status == "ok" and res1.action == "DROP"
    assert read_spend(sd1)["input_tokens"] == 75

    # Missing usage block altogether: answers still honored, conservative byte-count spend recorded
    def transport_no_usage(url, body, key, timeout_s):
        payload = {
            "model": doc["model_id"],
            "answers": {
                "degenerate": {"type": "noul", "noul": 0.95},
                "answer_leak": {"type": "noul", "noul": 0.01},
            },
        }
        return 200, {}, json.dumps(payload).encode("utf-8")

    sd2 = tmp_path / "no_usage"
    res2 = screen_jev(
        PreScreenInput(candidate_text="new text b", parent_text="old text b"),
        state_dir=sd2, lock_sha="sha2", lock_doc=doc,
        allow_egress="typesafe", no_traces=True, enforce=False, _transport=transport_no_usage,
    )
    assert res2.status == "ok" and res2.action == "DROP"
    assert read_spend(sd2)["input_tokens"] > 0

    # Malformed usage still fails closed with error:schema
    def transport_bad_usage(url, body, key, timeout_s):
        payload = {
            "model": doc["model_id"],
            "answers": {
                "degenerate": {"type": "noul", "noul": 0.95},
                "answer_leak": {"type": "noul", "noul": 0.01},
            },
            "usage": {"input_tokens": -5},
        }
        return 200, {}, json.dumps(payload).encode("utf-8")

    sd3 = tmp_path / "bad_usage"
    res3 = screen_jev(
        PreScreenInput(candidate_text="new text c", parent_text="old text c"),
        state_dir=sd3, lock_sha="sha3", lock_doc=doc,
        allow_egress="typesafe", no_traces=True, enforce=False, _transport=transport_bad_usage,
    )
    assert res3.status == "error:schema" and res3.action == "PASS"


# Claims: C36
def test_u1_cli_run_rejects_nonpositive_or_nonfinite_timeout(tmp_path: Path) -> None:
    """CLI --timeout (default 600s) fails closed with exit 2 on <=0 or non-finite values."""
    cases_file = tmp_path / "cases.txt"
    cases_file.write_text("c0\nc1\n", encoding="utf-8")
    for bad in ("0", "-5", "nan", "inf"):
        rc_auto = cli_main(["run", "--eval", "echo 1", "--cases", str(cases_file), "--timeout", bad])
        assert rc_auto == 2
        rc_v01 = cli_main(
            ["run", "--mode", "fixed", "--eval-cmd", "echo 1", "--cases", str(cases_file), "--timeout", bad]
        )
        assert rc_v01 == 2


# Claims: C6, C103, C154
def test_c6_c103_c154_auto_gate_eval_error_vs_unexpected_python_exception() -> None:
    """EvalError ends gate(mode='auto') as ERROR (eval_error) on sniff or later rows; unexpected Python bugs propagate."""
    from ams_gate.auto.engine import EvalError

    def eval_err_first(cand: str, case: str, seed: int) -> bool:
        raise EvalError("transient backend failure")

    v1 = gate(eval_err_first, cases=CASES[:20], mode="auto")
    assert v1.verdict == "ERROR" and v1.stop_reason == "eval_error"

    seen = {"n": 0}

    def eval_err_later(cand: str, case: str, seed: int) -> bool:
        seen["n"] += 1
        if seen["n"] == 5:
            raise EvalError("mid-gate failure")
        return cand == "child"

    v2 = gate(eval_err_later, cases=CASES[:20], mode="auto")
    assert v2.verdict == "ERROR" and v2.stop_reason == "eval_error"
    assert v2.calls == 4

    def bug_in_callable(cand: str, case: str, seed: int) -> bool:
        raise RuntimeError("caller bug")

    with pytest.raises(RuntimeError, match="caller bug"):
        gate(bug_in_callable, cases=CASES[:20], mode="auto")


# Claims: C224, C225, C226, C227, C252, C268
def test_c224_to_c227_v03_ship_rule_and_negative_result_locked_out() -> None:
    """Committed v0.3 AC results honestly record failed G2-G4, undetermined G5, and block Stage-0b enforce."""
    from ams_gate.prescreen import make_screen

    root = Path(__file__).resolve().parent.parent
    s0g2 = json.loads((root / "results" / "S0G2.json").read_text(encoding="utf-8"))
    s0g3 = json.loads((root / "results" / "S0G3.json").read_text(encoding="utf-8"))
    s0g4 = json.loads((root / "results" / "S0G4.json").read_text(encoding="utf-8"))
    s0g5 = json.loads((root / "results" / "S0G5.json").read_text(encoding="utf-8"))
    ship = json.loads((root / "results" / "logs" / "AC" / "ship-decision.json").read_text(encoding="utf-8"))
    readme = (root / "README.md").read_text(encoding="utf-8")

    assert s0g2["passed"] is False and s0g3["passed"] is False and s0g4["passed"] is False
    assert s0g5["passed"] is None and s0g5["config"]["checks"]["screen_dropped_an_edit"] is False
    assert s0g5["config"]["checks"]["ship_decision_passed"] is False
    assert ship["ship_rule"] == "failed" and set(ship["failed_arms"]) == {"S0G2", "S0G3", "S0G4"}
    assert "Neither stage cleared its bar." in readme
    with pytest.raises(ValueError, match="ship"):
        make_screen("jev", mode="enforce", state_dir=root / "results" / "logs" / "AC")
