"""v0.2 bench runners at tiny scale, the R2-v2 replays, and the v0.2 report sections (bench/STATEMENT.md)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest

from ams_gate.auto.engine import Core, Gate, GateMeta
from ams_gate.contracts import EvalRecord, Row
from bench import common, k1v2, n0v2, s1v2
from bench.r2v2 import replay
from bench.r2v2.__main__ import HAIKU, allowed


def _write(arm: str, out: Path, **kw) -> Path:
    saved, common.RESULTS = common.RESULTS, out
    try:
        return common.write_result(arm, allow_dirty=True, **kw)
    finally:
        common.RESULTS = saved


def test_n0v2_smoke_cells_routes_cache_and_bars():
    # Claims: C108, C116, C120, C122
    r = n0v2.run(40, cells=("B1", "U3", "K5", "L1", "C1_mde"), n_workers=1)
    m, c = r["metrics"], r["checks"]
    for key in ("B1.false_accept_rate", "U3.false_accept_rate", "K5.futile_rate", "C1_mde.futile_rate",
                "L1.false_accept_per_gated", "L1.pr_accept_jge2_given_gated", "L1.referee_policy.pr_accept_j2_after_near_miss"):
        assert key in m, key
    assert {"B1.false_accept_le_bar", "U3.false_accept_le_bar", "K5.false_futile_le_bar", "C1_mde.false_futile_le_bar",
            "L1.false_accept_per_gated_le_bar"} <= set(c)
    assert m["L1.cached_parent_share"]["value"] > 0  # later siblings reuse the parent's cached rows
    assert r["cache_cells"]["L1"]["gated"] >= 40
    assert r["mde"]["B1"] > 0 and r["mde"]["B1-cold"] is None and math.isfinite(r["mde"]["U3"])


def test_n0v2_gate_seeding_replays_any_prefix():
    # Claims: C108
    me = n0v2.mdes()
    a = n0v2.batch_chunk(("B3", 0, 30, me))[2]
    b = n0v2.batch_chunk(("B3", 10, 30, me))[2]
    assert np.array_equal(a["code"][10:], b["code"]) and np.array_equal(a["pairs"][10:], b["pairs"])


def test_k1v2_smoke_parts_a_to_e():
    # Claims: C124, C125, C129
    r = k1v2.run(0.01)
    c = r["checks"]
    assert any(k.startswith("a.EXACT") for k in c) and any(k.startswith("a.T") for k in c)
    assert {"b.median_dp", "b.median_e_ratio", "b.mean_power", "c.pooled.stored_share_in_band"} <= set(c)
    assert sum(k.startswith("d.n") for k in c) == 9
    assert "e.v02_predicted_median_accept_pairs" in r["metrics"] or "e.v02_predicted_p_accept" in r["metrics"]


@pytest.mark.parametrize("law", s1v2.LAWS)
def test_s1v2_arms_share_proposals_and_store_rules(law):
    # Claims: C57
    rows = {arm: s1v2.run_one((law, arm, 0, s1v2.MINIBATCH)) for arm in ("naive", "v0.1", "v0.2")}
    assert len({rows[a]["selection_calls"] for a in rows}) == 1  # same proposals, same minibatch
    assert rows["naive"]["gates"] == 0 and rows["v0.2"]["gates"] > 0
    for a in ("v0.1", "v0.2"):
        assert rows[a]["total_calls"] == rows[a]["selection_calls"] + rows[a]["gate_calls"]


def test_h1v2_dry_run_logs_verdicts(tmp_path):
    # Claims: C141
    from bench import h1v2

    assert h1v2.main(["--out", str(tmp_path)]) == 0
    doc = json.loads((tmp_path / "H1v2.json").read_text())
    assert doc["arm"] == "H1v2" and doc["config"]["routes"] == ["EXACT"] and "code_tree" in doc
    assert (tmp_path / "logs" / "H1v2" / "verdicts.jsonl").read_text().strip()


def test_r2v2a_replays_the_31_logged_gates_without_imputing():
    r = replay.v2a()
    assert r["n"] == 31 and sum(r["cross"].values()) == 31 and r["pairs_v01"] == 2030
    for g in r["gates"]:
        assert g["v02_pairs"] <= g["logged_rows"]
        assert g["v02"] != "undetermined" or g["v02_pairs"] == g["logged_rows"]


def _live_log(tmp_path: Path, tamper: str | None = None) -> Path:
    rng = np.random.default_rng(1)
    sched = [(f"confirm:{i}", 1000 + i, float(rng.random() < 0.5) if i % 3 == 0 else None) for i in range(20)]
    core = Core("EXACT", 20, 1, min_effect=0.3)
    g = Gate(core, schedule=[Row(c, s, k is not None) for c, s, k in sched],
             meta=GateMeta(outcome="binary", type_source="user"),
             known_parent={(c, s): k for c, s, k in sched if k is not None})
    rows = []
    for c, s, k in sched:
        p = k if k is not None else float(rng.random() < 0.5)
        ch = float(rng.random() < 0.6)
        rows.append([c, s, p, ch])
        st = g.step([EvalRecord("parent", c, s, "confirm", p), EvalRecord("child", c, s, "confirm", ch)])
        if st.status != "KEEP_SAMPLING":
            break
    v = json.loads(json.dumps(st.verdict.to_dict(), default=lambda x: None))
    if tamper == "verdict":
        v["n"] += 1
    if tamper == "truncate":
        rows = rows[:-1]
    d = tmp_path / "m" / "t" / "v0.2-run1"
    d.mkdir(parents=True)
    (d / "verdicts.jsonl").write_text(json.dumps({"verdict": v, "schedule": [list(x) for x in sched],
                                                  "rows": rows}) + "\n")
    return tmp_path


@pytest.mark.parametrize("tamper,want", [(None, (0, 0)), ("verdict", (1, 0)), ("truncate", (0, 1))])
def test_r2v2_live_replay_counts_changed_and_undetermined(tmp_path, tamper, want):
    # Claims: C142
    r = replay.replay_units(_live_log(tmp_path, tamper))
    assert r["n"] == 1 and (r["changed"], r["undetermined"]) == want


def test_r2v2_replay_registered_with_parity():
    # Claims: C142
    from bench import parity

    assert "R2v2" in parity.live_replays() and "R2v2" in common.LIVE_ARMS_V02


def test_r2v2_floor_cuts_in_statement_order():
    tasks = {HAIKU: ["dyck_languages", "boolean_expressions", "causal_judgement"], "local": ["a", "b", "c"]}
    assert all(allowed(HAIKU, "dyck_languages", 3, tasks, cut) for cut in range(4))
    assert allowed(HAIKU, "boolean_expressions", 3, tasks, 0) and not allowed(HAIKU, "boolean_expressions", 3, tasks, 1)
    assert allowed(HAIKU, "causal_judgement", 1, tasks, 1) and not allowed(HAIKU, "causal_judgement", 1, tasks, 2)
    assert allowed("local", "a", 3, tasks, 2) and not allowed("local", "a", 3, tasks, 3)


def test_v02_report_sections_render_from_results_only(tmp_path, monkeypatch):
    # Claims: C25, C26, C27, C28, C79, C150
    from report import render

    r = n0v2.run(20, cells=("B1", "U3", "L1", "C3", "C4"), n_workers=1)
    _write("N0v2", tmp_path, config={"bar": n0v2.BAR, "checks": r["checks"]}, seeds=[n0v2.SEED], n=60,
           metrics=r["metrics"], pass_bar=n0v2.PASS_BAR, passed=all(r["checks"].values()))
    monkeypatch.setattr(render, "RESULTS", tmp_path)
    results = render.load_results()
    allowed_ph = render.allowed_numerals()
    for name in ("README.md", "BENCHMARKS.md", "writeup.md"):
        tpl = (render.TEMPLATES / name).read_text(encoding="utf-8")
        assert render.bad_numerals(name, tpl, allowed_ph) == []
        out = render.render(tpl, results)
        status = "pass" if results["N0v2"]["passed"] else "fail"
        if name == "writeup.md":  # the site page names each arm in words instead of by code
            assert f"| false accepts under the null | {status} |" in out
            assert "| live GEPA loops | (not yet run) |" in out
        else:
            assert f"| N0v2 | null calibration, auto mode | {status} |" in out
            assert "| R2v2 | live GEPA loops, cost and held-out gain | (not yet run) |" in out
    bench_md = render.render((render.TEMPLATES / "BENCHMARKS.md").read_text(encoding="utf-8"), results)
    assert "`B1.false_accept_rate`" in bench_md and "_R2v2 (live loops, cost and held-out gain): not yet run._" in bench_md


def test_v02_figure_only_with_its_results():
    # Claims: C25, C27, C151
    from report import figures

    v01_only = {k: v for k, v in figures.load_results().items() if k not in figures.V02_ARMS}
    assert not any("v02" in k for k in figures.build(v01_only))  # no v0.2 results: no v0.2 figure
    m = {"value": 0.03, "ci_low": 0.02, "ci_high": 0.04, "n": 100}
    res = {"N0v2": {"config": {"bar": 0.05436}, "metrics": {"B1.false_accept_rate": m, "U3.false_accept_rate": m,
                                                              "L1.false_accept_per_gated": m}},
           "S1v2": {"metrics": {"binary.v0.1.gate_calls_per_gate": m, "binary.v0.2.gate_calls_per_gate": m}},
           "R2v2": {"metrics": {f"{figures.V02_CELL}.naive.heldout_gain": m, f"{figures.V02_CELL}.v0.2.heldout_gain": m}}}
    html = figures.v02_summary("dark", res)
    assert "False ACCEPT under the null" in html and "GEPA + v0.2 hook" in html and "Hatched: baseline" in html


def test_s1v2_an_accepted_child_scores_as_the_parent() -> None:
    # After an ACCEPT the child (named C<j>) is the incumbent: its rows must score as the parent's, so later edits
    # can still be kept (the STATEMENT law: the parent is correct iff u < p_P).
    from bench import s1v2

    kept = [s1v2._run_one(("continuous", "v0.2", r, 20))["kept"] for r in range(4)]
    assert max(kept) >= 2, kept
    w = s1v2.BinaryWorld(np.random.default_rng(0))
    w.p.update(P0=0.6, C3=0.6)
    w.incumbent = "C3"
    assert w.score("C3", "c1", 0) == float(w.u[("c1", 0)] < 0.6)


def test_r2v2_units_log_without_swapping_stdout(tmp_path, monkeypatch):
    # Claims: C142 (parallel live units; GEPA's Logger swaps sys.stdout process-wide and closes it per run)
    import sys
    import threading

    from bench.r2v2 import live

    before = sys.stdout
    logs = [live.UnitLogger(tmp_path / f"u{i}.txt") for i in range(4)]
    threads = [threading.Thread(target=lambda lg=lg: [lg.log(f"line {k}") for k in range(200)]) for lg in logs]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sys.stdout is before
    assert all(len((tmp_path / f"u{i}.txt").read_text().splitlines()) == 200 for i in range(4))
    src = (Path(live.__file__)).read_text()
    assert "logger=UnitLogger(" in src


def test_r2v2_summarize_omits_rates_over_zero_items():
    # A v0.2 unit that kept no edit has no classified edits and may have no verdicts: the results file carries no
    # rate for it (C93: committed results are standard JSON with finite numbers), not a 0/0 NaN.
    from bench.r2v2 import live

    unit = {"model": "m", "task": "t", "arm": "v0.2", "run": 1, "heldout_gain": 0.0, "edits_kept": 0,
            "gepa_metric_calls": 300, "gate_calls": 179, "cached_parent_calls": 0, "classes": [], "verdicts": []}
    metrics, _, n_runs = live.summarize([unit, {**unit, "arm": "naive", "gate_calls": 0}])
    assert "m.t.v0.2.replicate_share" not in metrics and "m.t.naive.replicate_share" not in metrics
    assert all(math.isfinite(v["value"]) for v in metrics.values())
    assert n_runs == {"m.t.naive": 1, "m.t.v0.2": 1}
