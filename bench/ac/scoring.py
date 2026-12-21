"""Pre-registered v0.3 evidence statistics for the AC corpus. Stdlib and numpy only."""

from __future__ import annotations

import difflib
import math
from pathlib import Path
from typing import Any

import numpy as np

from ams_gate.prescreen.jev import audit_selected
from ams_gate.prescreen.store import request_key
from bench.ac.evidence import (
    MARGIN_FILE,
    jev_answered,
    jev_drop,
    joined_rows,
    lint_drop,
    load_json,
    pipeline_drop,
    planted_class,
    selection_gain,
)
from bench.ac.labels import label_unit
from bench.ac.loop import completed_units, read_jsonl

BOOT_RESAMPLES = 10_000
BOOT_SEED = 7


def _logchoose(n: int, k: int) -> float:
    if k < 0 or k > n:
        return -math.inf
    return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)


def _logsumexp(xs: list[float]) -> float:
    top = max(xs)
    return top + math.log(sum(math.exp(x - top) for x in xs))


def binom_cdf(k: int, n: int, p: float) -> float:
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    logs = [_logchoose(n, i) + i * math.log(p) + (n - i) * math.log1p(-p) if 0.0 < p < 1.0 else
            (0.0 if (i == 0 and p == 0.0) or (i == n and p == 1.0) else -math.inf)
            for i in range(k + 1)]
    return math.exp(_logsumexp(logs))


def cp_upper(k: int, n: int, alpha: float = 0.05) -> float:
    """One-sided Clopper-Pearson upper bound by exact binomial-tail inversion."""
    k, n = int(k), int(n)
    if n <= 0 or k >= n:
        return 1.0
    if k < 0:
        raise ValueError("k must be non-negative")
    lo, hi = 0.0, 1.0
    for _ in range(100):
        mid = (lo + hi) / 2.0
        if binom_cdf(k, n, mid) >= alpha:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def fisher_drop_enriched(good_drops: int, good_n: int, junk_drops: int, junk_n: int) -> float:
    """One-sided exact Fisher p for a higher drop rate in non-good rows."""
    a, b = int(junk_drops), int(good_drops)
    junk_n, good_n = int(junk_n), int(good_n)
    total_n = junk_n + good_n
    drops = a + b
    if total_n == 0 or drops == 0:
        return 1.0
    hi = min(drops, junk_n)
    lo = max(a, max(0, drops - good_n))
    if lo > hi:
        return 1.0
    # Replay compares the serialized probability exactly. Count tables as integers
    # and round only once, avoiding platform differences in lgamma and exp.
    tail = sum(math.comb(junk_n, x) * math.comb(good_n, drops - x) for x in range(lo, hi + 1))
    return tail / math.comb(total_n, drops)


def sigmoid(z: np.ndarray) -> np.ndarray:
    out = np.empty_like(z, dtype=float)
    pos = z >= 0
    out[pos] = 1.0 / (1.0 + np.exp(-z[pos]))
    ez = np.exp(z[~pos])
    out[~pos] = ez / (1.0 + ez)
    return out


def irls_logistic(x: np.ndarray, y: np.ndarray, *, max_iter: int = 100, tol: float = 1e-9) -> np.ndarray:
    """Binomial logistic regression by unpenalized IRLS, with only numerical jitter in the solve."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if x.ndim != 2 or len(x) != len(y) or not len(x):
        raise ValueError("x must be an n by p matrix matching y")
    beta = np.zeros(x.shape[1], dtype=float)
    jitter = 1e-10 * np.eye(x.shape[1])
    for _ in range(max_iter):
        p = np.clip(sigmoid(x @ beta), 1e-12, 1.0 - 1e-12)
        w = p * (1.0 - p)
        grad = x.T @ (y - p)
        h = (x.T * w) @ x + jitter
        try:
            step = np.linalg.solve(h, grad)
        except np.linalg.LinAlgError:
            step = np.linalg.pinv(h) @ grad
        beta = beta + step
        if float(np.max(np.abs(step))) < tol:
            break
    return beta


def features(row: dict[str, Any]) -> list[float]:
    parent = str(row["parent_text"])
    child = str(row["candidate_text"])
    return [
        float(difflib.SequenceMatcher(None, parent, child).ratio()),
        float(len(child) / max(1, len(parent))),
        float(selection_gain(row)),
    ]


def design_matrix(rows: list[dict[str, Any]]) -> np.ndarray:
    return np.array([[1.0, *features(row)] for row in rows], dtype=float)


def probabilities(model: dict[str, Any], rows: list[dict[str, Any]]) -> np.ndarray:
    return sigmoid(design_matrix(rows) @ np.asarray(model["beta"], dtype=float))


def choose_threshold(scores: np.ndarray, target_count: int) -> dict[str, Any]:
    """Choose a deterministic >= threshold closest to exactly target_count of the scores."""
    vals = np.array(sorted({float(x) for x in scores}), dtype=float)
    if not len(vals):
        return {"threshold": 1.0, "count": 0}
    candidates = [float(np.nextafter(vals[0], -math.inf))]
    candidates.extend(float((vals[i] + vals[i + 1]) / 2.0) for i in range(len(vals) - 1))
    candidates.append(float(np.nextafter(vals[-1], math.inf)))
    scored = []
    for threshold in candidates:
        count = int(np.sum(scores >= threshold))
        scored.append((abs(count - target_count), count, -threshold, threshold))
    _gap, count, _neg, threshold = min(scored)
    return {"threshold": float(threshold), "count": count}


def fit_rival(rows: list[dict[str, Any]], tau: float) -> dict[str, Any]:
    """Fit the pre-registered local rival on dev rows only, with dev-run gate labels (STATEMENT-V03 G3): y = 0 for a
    gate ACCEPT, 1 for every other dev proposal. Held-out labels are never read here."""
    dev = [r for r in rows if r.get("source") == "loop" and r.get("split") == "dev"]
    if not dev:
        raise ValueError("rival fit needs dev loop rows")
    x = design_matrix(dev)
    accepted = [(r.get("verdict") or {}).get("verdict") == "ACCEPT" for r in dev]
    y = np.array([0.0 if a else 1.0 for a in accepted], dtype=float)
    beta = irls_logistic(x, y)
    probs = sigmoid(x @ beta)
    good = np.array([i for i, a in enumerate(accepted) if a], dtype=int)
    good_scores = probs[good] if len(good) else np.array([], dtype=float)
    answered = [i for i in good if jev_answered(dev[int(i)]["shadow"])]
    jev_good_drops = sum(1 for i in answered if jev_drop(dev[int(i)]["shadow"], tau))
    target_frr = jev_good_drops / len(answered) if answered else 0.0
    target_count = round(target_frr * len(good))
    picked = choose_threshold(good_scores, target_count)
    return {
        "beta": [float(x) for x in beta],
        "threshold": float(picked["threshold"]),
        "dev_n": len(dev),
        "dev_n_good": len(good),
        "jev_dev_frr": float(target_frr),
        "rival_dev_frr": float(picked["count"] / len(good)) if len(good) else 0.0,
        "rival_dev_good_drops": int(picked["count"]),
        "label_source": "dev_gate_verdict",
    }


def _metric_rate(drop: int, n: int) -> dict[str, float | int]:
    return {"drop": int(drop), "n": int(n), "rate": float(drop / n) if n else 0.0,
            "cp_upper": float(cp_upper(drop, n)) if n else 1.0}


def _all3(*values: bool | None) -> bool | None:
    """Three-valued AND: False if any is False, else None if any is None, else True."""
    if any(v is False for v in values):
        return False
    return None if any(v is None for v in values) else True


def compute_g2(rows: list[dict[str, Any]], tau: float) -> dict[str, Any]:
    held = [r for r in rows if r["split"] == "heldout"]
    stage_recall: dict[str, dict[str, Any]] = {"stage0a": {}, "stage0b": {}}
    classes = ("noop", "restate", "paste_answers", "off_task", "weaken_check")
    for cls in classes:
        planted = [r for r in held if planted_class(r) == cls]
        for stage in ("stage0a", "stage0b"):
            if stage == "stage0a":
                drops = sum(1 for r in planted if lint_drop(r["shadow"]))
            else:
                drops = sum(1 for r in planted if jev_drop(r["shadow"], tau))
            # An empty class has no recall: it reports n = 0 and leaves its stage undetermined, never recall 0.
            stage_recall[stage][cls] = {"recall": drops / len(planted) if planted else None,
                                        "drops": int(drops), "n": len(planted)}
    good = [r for r in held if r["source"] == "loop" and r["heldout_label"] == "good"]
    accepts = [r for r in held if r["source"] == "loop" and (r.get("verdict") or {}).get("verdict") == "ACCEPT"]
    # Stage 0b's FRR and floor count only the good edits Jev answered: an unanswered one was never screened
    good_b = [r for r in good if jev_answered(r["shadow"])]
    # G4: a logged ACCEPT the screen drops "counts against G2": one Jev dropped that is not already a confirmed-good
    # edit joins Stage 0b's FRR as an extra false drop (numerator and denominator)
    jev_accept_drops = [r for r in accepts if r["heldout_label"] != "good" and jev_drop(r["shadow"], tau)]
    frr = {"stage0a": _metric_rate(sum(1 for r in good if lint_drop(r["shadow"])), len(good)),
           "stage0b": _metric_rate(sum(1 for r in good_b if jev_drop(r["shadow"], tau)) + len(jev_accept_drops),
                                   len(good_b) + len(jev_accept_drops))}
    lint_good_drops = sum(1 for r in good if lint_drop(r["shadow"]))
    lint_accept_drops = sum(1 for r in accepts if lint_drop(r["shadow"]))
    claims = {"stage0a": ("noop", "paste_answers"), "stage0b": classes}

    def recall_claims(stage: str) -> bool | None:
        return _all3(*(None if r is None else r >= 0.90
                       for r in (stage_recall[stage][c]["recall"] for c in claims[stage])))

    checks_by_stage: dict[str, dict[str, bool | None]] = {
        "stage0a": {"recall_claims": recall_claims("stage0a"),
                    "frr_cp_upper_le_0.10": frr["stage0a"]["cp_upper"] <= 0.10,
                    "zero_good_drops": lint_good_drops == 0,
                    "zero_logged_accept_drops": lint_accept_drops == 0,
                    "n_good_floor": len(good) >= 29},
        "stage0b": {"recall_claims": recall_claims("stage0b"),
                    "frr_cp_upper_le_0.10": frr["stage0b"]["cp_upper"] <= 0.10,
                    "n_good_floor": len(good_b) >= 29},
    }

    def stage_status(checks: dict[str, bool | None]) -> str:
        # The statement: below n_good = 29 the arm reports undetermined (the per-stage checks still show any
        # missed bar). An empty claimed planted class also leaves its stage undetermined.
        if not checks["n_good_floor"]:
            return "undetermined"
        got = _all3(*checks.values())
        return "fail" if got is False else ("pass" if got else "undetermined")

    status_by_stage = {stage: stage_status(c) for stage, c in checks_by_stage.items()}
    statuses = set(status_by_stage.values())
    status = "fail" if "fail" in statuses else ("undetermined" if "undetermined" in statuses else "pass")
    checks = {
        "recall_claims": _all3(checks_by_stage["stage0a"]["recall_claims"], checks_by_stage["stage0b"]["recall_claims"]),
        "frr_cp_upper_le_0.10": (frr["stage0a"]["cp_upper"] <= 0.10 and frr["stage0b"]["cp_upper"] <= 0.10),
        "stage0a_zero_good_drops": lint_good_drops == 0,
        "stage0a_zero_logged_accept_drops": lint_accept_drops == 0,
        "n_good_floor": len(good) >= 29 and len(good_b) >= 29,
    }
    return {"status": status, "status_by_stage": status_by_stage, "checks": checks, "checks_by_stage": checks_by_stage,
            "recall": stage_recall, "frr": frr,
            "n_good": len(good), "n_good_jev_answered": len(good_b), "n_good_jev_unanswered": len(good) - len(good_b),
            "lint_good_drops": int(lint_good_drops),
            "lint_logged_accept_drops": int(lint_accept_drops),
            "jev_logged_accept_drops_not_good": len(jev_accept_drops), "n_logged_accepts": len(accepts)}


def _clusters(rows: list[dict[str, Any]]) -> dict[str, dict[int, list[int]]]:
    out: dict[str, dict[int, list[int]]] = {}
    for i, row in enumerate(rows):
        out.setdefault(str(row["task"]), {}).setdefault(int(row["run_seed"]), []).append(i)
    return out


def _stratified_indices(clusters: dict[str, dict[int, list[int]]], rng: np.random.Generator) -> list[int]:
    picked: list[int] = []
    for task in sorted(clusters):
        keys = sorted(clusters[task])
        choose = rng.integers(0, len(keys), size=len(keys))
        for k in choose:
            picked.extend(clusters[task][keys[int(k)]])
    return picked


def compute_g3(rows: list[dict[str, Any]], tau: float, *, boot: int = BOOT_RESAMPLES) -> dict[str, Any]:
    held = [r for r in rows if r["split"] == "heldout"]
    labelled_good = [r for r in held if r["heldout_label"] == "good"]
    good = [r for r in labelled_good if jev_answered(r["shadow"])]  # unanswered: not a good edit Jev kept
    junk = [r for r in held if r["heldout_label"] == "non-good"]  # unanswered junk stays: junk Jev missed
    gd = sum(1 for r in good if jev_drop(r["shadow"], tau))
    jd = sum(1 for r in junk if jev_drop(r["shadow"], tau))
    fisher_p = fisher_drop_enriched(gd, len(good), jd, len(junk))
    model = fit_rival(rows, tau)
    probs = probabilities(model, held)
    rival_drop = probs >= float(model["threshold"])
    junk_idx = np.array([i for i, r in enumerate(held) if r["heldout_label"] == "non-good"], dtype=int)
    jev_flags = np.array([jev_drop(r["shadow"], tau) for r in held], dtype=bool)
    jev_recall = float(np.mean(jev_flags[junk_idx])) if len(junk_idx) else 0.0
    rival_recall = float(np.mean(rival_drop[junk_idx])) if len(junk_idx) else 0.0
    diff = jev_recall - rival_recall
    clusters = _clusters(held)
    rng = np.random.default_rng(BOOT_SEED)
    vals = []
    for _ in range(int(boot)):
        idx = _stratified_indices(clusters, rng)
        jidx = np.array([i for i in idx if held[i]["heldout_label"] == "non-good"], dtype=int)
        if not len(jidx):
            continue
        vals.append(float(np.mean(jev_flags[jidx]) - np.mean(rival_drop[jidx])))
    lower = float(np.percentile(vals, 5.0)) if vals else 0.0
    checks = {"fisher_placebo": fisher_p <= 0.05, "rival_recall_difference_positive": lower > 0.0,
              "rival_fit_has_dev_good": model["dev_n_good"] > 0, "heldout_has_good_and_junk": bool(good and junk)}
    # Without dev good edits the rival's operating point cannot be matched to Jev's dev FRR (its threshold would
    # sit above every score and Jev would win by default), and without both held-out classes neither test exists.
    determined = checks["rival_fit_has_dev_good"] and checks["heldout_has_good_and_junk"]
    status = ("pass" if all(checks.values()) else "fail") if determined else "undetermined"
    return {"status": status, "checks": checks,
            "fisher": {"p": fisher_p, "good_drops": gd, "good_n": len(good), "junk_drops": jd, "junk_n": len(junk),
                       "good_jev_unanswered": len(labelled_good) - len(good)},
            "rival": {**model, "jev_junk_recall": jev_recall, "rival_junk_recall": rival_recall,
                      "recall_difference": diff, "bootstrap_lower": lower, "bootstrap_resamples": int(boot)}}


def epoch_cost(ns: list[int]) -> int:
    return int(sum(ns) + max(ns)) if ns else 0


def _audit_key(row: dict[str, Any], lock_sha: str) -> str:
    """The key enforce would audit this drop by (I14), under the enforce lock itself: a Stage-0a drop by its input
    digest, a Stage-0b drop by request_key(enforce lock sha, canonical request). Missing data fails closed."""
    shadow = row["shadow"]
    if lint_drop(shadow):
        got = shadow.get("input_digest")
    else:
        canonical = shadow.get("request_canonical")
        got = request_key(lock_sha, canonical) if isinstance(canonical, str) and canonical else None
    if not isinstance(got, str) or not got:
        raise ValueError(f"shadow row {shadow.get('row_id')!r} has no audit key; rerun bench.ac shadow")
    return got


def _replay_run(rows: list[dict[str, Any]], tau: float, lock_sha: str, rho: float,
                *, exclude_descendants: bool = True) -> dict[str, Any]:
    rows = sorted(rows, key=lambda r: int(r["iteration"]))
    epochs: list[list[dict[str, Any]]] = []
    for row in rows:
        if not epochs or epochs[-1][-1]["parent_text"] != row["parent_text"]:
            epochs.append([])
        epochs[-1].append(row)
    marks = []
    dropped_accepts = []
    descendants_excluded = False
    for row in rows:
        drop = pipeline_drop(row["shadow"], tau)
        audited = bool(drop and audit_selected(lock_sha, _audit_key(row, lock_sha), rho))
        accept = (row.get("verdict") or {}).get("verdict") == "ACCEPT"
        unaudited = drop and not audited
        effective_drop = unaudited and not (exclude_descendants and descendants_excluded)
        marks.append({"row": row, "drop": drop, "audited": audited, "effective_drop": effective_drop,
                      "paid": not effective_drop})
        if unaudited and accept:
            dropped_accepts.append({"task": row["task"], "run_seed": row["run_seed"], "iteration": row["iteration"]})
            descendants_excluded = True
    baseline = 0
    stage0 = 0
    for epoch in epochs:
        baseline += epoch_cost([int((r.get("verdict") or {}).get("n") or 0) for r in epoch])
        ns = []
        for row in epoch:
            mark = next(m for m in marks if m["row"] is row)
            if mark["paid"]:
                ns.append(int((row.get("verdict") or {}).get("n") or 0))
        stage0 += epoch_cost(ns)
    return {"baseline": baseline, "stage0": stage0, "logged": int(sum(int(r.get("calls") or 0) for r in rows)),
            "drops": sum(1 for m in marks if m["drop"]), "paid_drops": sum(1 for m in marks if m["audited"]),
            "dropped_accepts": dropped_accepts, "marks": marks}


def compute_g4(rows: list[dict[str, Any]], tau: float, *, lock_sha: str, rho: float,
               boot: int = BOOT_RESAMPLES) -> dict[str, Any]:
    stream = [r for r in rows if r["source"] == "loop" and r["split"] == "heldout" and r.get("verdict")]
    by_run: dict[tuple[str, int], list[dict[str, Any]]] = {}
    for row in stream:
        by_run.setdefault((str(row["task"]), int(row["run_seed"])), []).append(row)
    summaries = {}
    for key, rs in sorted(by_run.items()):
        got = _replay_run(rs, tau, lock_sha, rho, exclude_descendants=True)
        open_replay = _replay_run(rs, tau, lock_sha, rho, exclude_descendants=False)
        got["excluded_descendant_savings"] = int(got["stage0"] - open_replay["stage0"])
        summaries[key] = got
    baseline = sum(s["baseline"] for s in summaries.values())
    stage0 = sum(s["stage0"] for s in summaries.values())
    logged = sum(s["logged"] for s in summaries.values())
    # calls with Stage 0 are put in the logged accounting: logged minus the forward-simulated savings. The epoch
    # formula undercounts logged calls (a cached gate pays one parent call for its first row), so comparing the
    # Stage-0 formula with logged calls would report a reduction with zero drops
    with_stage0 = logged - (baseline - stage0)
    point = 1.0 - with_stage0 / logged if logged else 0.0
    clusters: dict[str, dict[int, dict[str, Any]]] = {}
    for (task, seed), summary in summaries.items():
        clusters.setdefault(task, {})[seed] = summary
    rng = np.random.default_rng(BOOT_SEED)
    vals = []
    for _ in range(int(boot)):
        c = lg = 0
        for task in sorted(clusters):
            keys = sorted(clusters[task])
            for k in rng.integers(0, len(keys), size=len(keys)):
                summary = clusters[task][keys[int(k)]]
                c += summary["logged"] - (summary["baseline"] - summary["stage0"])
                lg += summary["logged"]
        if lg:
            vals.append(1.0 - c / lg)
    # the statement says "95% lower bound" here and "one-sided" only for G3 and G5: take the stricter two-sided
    # reading v0.2 used (2.5th percentile)
    lower = float(np.percentile(vals, 2.5)) if vals else 0.0
    gap = abs(baseline - logged) / logged if logged else (0.0 if baseline == logged else 1.0)
    dropped_accepts = [x for s in summaries.values() for x in s["dropped_accepts"]]
    checks = {"point_ge_0.15": point >= 0.15, "bootstrap_lower_ge_0.05": lower >= 0.05}
    return {"status": "pass" if all(checks.values()) else "fail", "checks": checks,
            "reduction": {"point": point, "bootstrap_lower": lower, "bootstrap_resamples": int(boot)},
            "calls": {"baseline_formula": int(baseline), "stage0_formula": int(stage0), "logged": int(logged),
                      "with_stage0": int(with_stage0),
                      "baseline_gap": float(gap)},
            "drops": int(sum(s["drops"] for s in summaries.values())),
            "audited_drops_paid": int(sum(s["paid_drops"] for s in summaries.values())),
            "dropped_accepts": dropped_accepts,
            "excluded_descendant_savings": int(sum(s["excluded_descendant_savings"] for s in summaries.values())),
            "runs": len(summaries)}


def _enforce_units(root: Path) -> list[tuple[Path, dict[str, Any]]]:
    out = []
    for path in sorted(root.glob("enforce/*/seed*/unit.json")):
        out.append((path.parent, load_json(path)))
    return out


def _run_rollups(d: Path) -> dict[str, Any]:
    rows = read_jsonl(d / "proposals.jsonl")
    gains = []
    for row in rows:
        verdict = row.get("verdict") or {}
        if verdict.get("selection_gain") is not None:
            gains.append(float(verdict["selection_gain"]))
    return {"calls": int(sum(int(r.get("calls") or 0) for r in rows)),
            "mean_selection_gain": float(sum(gains) / len(gains)) if gains else 0.0}


def _stage0_drops(d: Path) -> int:
    """Stage-0 DROPs, enforced (SCREENED) or audited, in one enforce unit's gate ledger."""
    ledger = d / "ams-gate" / "log" / "verdicts.jsonl"
    if not ledger.is_file():
        return 0
    rows = read_jsonl(ledger)
    verdicts = [r.get("verdict") if isinstance(r.get("verdict"), dict) else r for r in rows]
    return sum(1 for v in verdicts if (v.get("prescreen") or {}).get("action") == "DROP" or v.get("verdict") == "SCREENED")


def compute_g5(log_root: str | Path, *, boot: int = BOOT_RESAMPLES, sandbox: Any = None) -> dict[str, Any]:
    root = Path(log_root)
    margin_path = root / MARGIN_FILE
    if not margin_path.is_file():
        raise FileNotFoundError("margin.json is required before G5; run python -m bench.ac margin")
    margin_doc = load_json(margin_path)
    lock = load_json(root / "prescreen.enforce.lock.json")
    n_good = int((lock.get("shadow_evidence") or {}).get("n_good") or 0)
    if n_good < 29:
        return {"status": "not run: enforce locked", "n_good": n_good, "checks": {"enforce_unlocked": False},
                "pairs": 0, "paired_difference": {"point": 0.0, "bootstrap_lower": 0.0},
                "live_call_reduction": 0.0, "margin": float(margin_doc["margin"])}
    shadow = []
    for d, unit in completed_units(root):
        if int(unit["run_seed"]) in (2, 3, 4):
            shadow.append((d, unit, label_unit(d, sandbox=sandbox)))
    from ams_gate.prescreen.lock import lock_sha256, ship_decision

    want_sha = lock_sha256(lock)
    ship_rule = ship_decision(root, want_sha)  # ship-decision.json beside the lock; None when none names this lock
    enforce = []
    for d, unit in _enforce_units(root):
        got_sha = (unit.get("prescreen") or {}).get("lock_sha256")
        if got_sha != want_sha:
            raise ValueError(f"enforce unit {d} ran under lock {got_sha}, not the frozen enforce lock {want_sha}")
        enforce.append((d, unit, label_unit(d, sandbox=sandbox)))
    smap = {(str(u["task"]), int(u["run_seed"])): (d, lab) for d, u, lab in shadow}
    emap = {(str(u["task"]), int(u["run_seed"])): (d, lab) for d, u, lab in enforce}
    keys = sorted(set(smap) & set(emap))
    if len(keys) < 9:
        raise ValueError(f"G5 needs at least 9 paired enforce and shadow runs, found {len(keys)}")
    pairs = []
    for key in keys:
        sd, slab = smap[key]
        ed, elab = emap[key]
        sr, er = _run_rollups(sd), _run_rollups(ed)
        pairs.append({"task": key[0], "run_seed": key[1], "diff": float(elab["heldout_gain"] - slab["heldout_gain"]),
                      "shadow_gain": float(slab["heldout_gain"]), "enforce_gain": float(elab["heldout_gain"]),
                      "shadow_calls": sr["calls"], "enforce_calls": er["calls"],
                      "shadow_selection_gain": sr["mean_selection_gain"],
                      "enforce_selection_gain": er["mean_selection_gain"]})
    point = float(np.mean([p["diff"] for p in pairs]))
    by_task: dict[str, list[dict[str, Any]]] = {}
    for p in pairs:
        by_task.setdefault(p["task"], []).append(p)
    rng = np.random.default_rng(BOOT_SEED)
    vals = []
    for _ in range(int(boot)):
        chosen = []
        for task in sorted(by_task):
            rows = by_task[task]
            for k in rng.integers(0, len(rows), size=len(rows)):
                chosen.append(rows[int(k)])
        vals.append(float(np.mean([p["diff"] for p in chosen])))
    lower = float(np.percentile(vals, 5.0)) if vals else 0.0
    shadow_calls = sum(p["shadow_calls"] for p in pairs)
    enforce_calls = sum(p["enforce_calls"] for p in pairs)
    call_reduction = 1.0 - enforce_calls / shadow_calls if shadow_calls else 0.0
    margin = float(margin_doc["margin"])
    drops = sum(_stage0_drops(ed) for ed, _lab in emap.values())
    # G5 measures Stage 0 end to end: with no Stage-0 drop in the enforce runs, any call difference is run noise
    checks = {"paired_lower_ge_minus_margin": lower >= -margin, "live_call_reduction_ge_0.10": call_reduction >= 0.10,
              "enforce_unlocked": True, "screen_dropped_an_edit": drops > 0, "ship_decision_passed": ship_rule == "passed"}
    status = ("undetermined: the screen dropped no edit in the enforce runs" if not drops
              else "pass" if all(checks.values()) else "fail")
    return {"status": status, "checks": checks, "pairs": len(pairs), "stage0_drops": drops,
            "pair_rows": pairs, "n_good": n_good, "ship_rule": ship_rule,
            "paired_difference": {"point": point, "bootstrap_lower": lower, "bootstrap_resamples": int(boot)},
            "margin": margin, "live_call_reduction": float(call_reduction),
            "shadow_calls": int(shadow_calls), "enforce_calls": int(enforce_calls),
            "shadow_heldout_gain": float(np.mean([p["shadow_gain"] for p in pairs])),
            "enforce_heldout_gain": float(np.mean([p["enforce_gain"] for p in pairs])),
            "shadow_selection_gain": float(np.mean([p["shadow_selection_gain"] for p in pairs])),
            "enforce_selection_gain": float(np.mean([p["enforce_selection_gain"] for p in pairs]))}


def load_joined(log_root: str | Path) -> list[dict[str, Any]]:
    return joined_rows(log_root)
