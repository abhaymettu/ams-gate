"""Replays for R2-v2: (a) v0.1.0 R2's logged gates through mode auto (no calls), (b) the live arm's own gates from
their logs (bench.parity, DESIGN-V02 13: 0 changed, 0 undetermined).

(a) For each of the 31 gates in results/logs/R2/gate_verdicts.jsonl, in run order: the gate's seed label (unique per
gate) picks its parent and child rows from confirm.jsonl; rows enter in the v0.1 hook's order (confirm split order,
results/logs/R1/task.json); the v0.2 gate is EXACT with horizon 70, its plan fitted from the run's earlier gates
(pooled discordance, `planner.make_plan`; cold for the first gate of a run: futility off). A gate whose logged rows
end before v0.2 decides is undetermined, never imputed. Virtual cache savings: a parent row counts as cached when the
same parent was scored on the same case in an earlier gate of the run (an upper bound: v0.1.0 drew fresh labels).
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from ams_gate.auto import planner
from ams_gate.auto.engine import Core, Gate, GateMeta
from ams_gate.contracts import EvalRecord, Row
from bench import common
from bench.r1r2.executor import read_jsonl

R2 = common.RESULTS / "logs" / "R2"
HORIZON = 70


def confirm_order(root: Path = common.ROOT) -> list[str]:
    return json.loads((root / "results" / "logs" / "R1" / "task.json").read_text(encoding="utf-8"))["splits"]["confirm"]


def run_gate(rows: list[tuple[str, int, float, float]], *, horizon: int, min_effect: float | None,
             known: dict[tuple[str, int], float] | None = None, schedule: list[Row] | None = None,
             alpha: float = 0.05, alpha_f: float = 0.20) -> tuple[str, int]:
    """(status, rows used) of the v0.2 EXACT core over logged rows (case, seed, parent, child) in order; status
    KEEP_SAMPLING when the rows end first."""
    core = Core("EXACT", horizon, 1, alpha=alpha, alpha_f=alpha_f, min_effect=min_effect)
    sched = list(schedule or [Row(c, s) for c, s, _, _ in rows])
    pad = horizon - len(sched)
    sched += [Row(f"__unread{i}", -1 - i) for i in range(max(0, pad))]
    g = Gate(core, schedule=sched, meta=GateMeta(outcome="binary", type_source="user"), known_parent=known or {})
    recs = [r for c, s, p, ch in rows for r in (EvalRecord("parent", c, s, "confirm", p),
                                                 EvalRecord("child", c, s, "confirm", ch))]
    st = g.step(recs)
    return st.status, st.t


def v2a(root: Path = common.ROOT) -> dict[str, Any]:
    logs = root / "results" / "logs" / "R2"
    order = {c: i for i, c in enumerate(confirm_order(root))}
    by_label: dict[tuple[int, int], dict[str, dict[str, float]]] = {}
    for r in read_jsonl(logs / "confirm.jsonl"):
        by_label.setdefault((r["run"], r["seed"]), {}).setdefault(r["candidate"], {})[r["case"]] = r["score"]
    docs = {r: json.loads((logs / f"ams-gate-run{r}.json").read_text(encoding="utf-8")) for r in (1, 2, 3)
            if (logs / f"ams-gate-run{r}.json").is_file()}
    hist: dict[int, list[tuple[str, int, int]]] = {}  # run -> (parent, discordant, rows) of earlier v0.2 gates
    frozen: dict[tuple[int, str], float | None] = {}  # (run, parent) -> min_effect, frozen at the parent's first gate
    seen: dict[int, set[tuple[str, str]]] = {}  # run -> (parent, case) a v0.2 gate scored (its stopped prefix)
    table: Counter = Counter()
    gates = []
    for g in read_jsonl(logs / "gate_verdicts.jsonl"):
        run, v = g["run"], g["verdict"]
        label = 1_000_000 * run + v["fresh_seeds"][0] + g.get("label_offset", 0)
        cands = by_label[(run, label)]
        pidx = int(g["label"].split("parent ")[1])
        parent = docs[run]["candidates"][pidx]
        child = next(c for c in cands if c != parent)
        cases = sorted(set(cands[parent]) & set(cands[child]), key=order.__getitem__)
        rows = [(c, label, cands[parent][c], cands[child][c]) for c in cases]
        earlier = hist.setdefault(run, [])
        if (run, parent) not in frozen:  # DESIGN-V02 7.4, I9: earlier parents only, frozen for every sibling
            prior = [(x, n) for q, x, n in earlier if q != parent]
            disc, nrows = sum(x for x, _ in prior), sum(n for _, n in prior)
            frozen[(run, parent)] = (planner.make_plan("EXACT", max_pairs=HORIZON, pool=HORIZON,
                                                       d_hat=disc / nrows).min_effect if nrows and disc else None)
        me = frozen[(run, parent)]
        status, used = run_gate(rows, horizon=HORIZON, min_effect=me)
        v02 = status if status != "KEEP_SAMPLING" else "undetermined"
        sn = seen.setdefault(run, set())
        cached = sum((parent, c) in sn for c, _, _, _ in rows[:used])
        sn.update((parent, c) for c, _, _, _ in rows[:used])  # only the rows the v0.2 gate scored are cached
        if v02 == "ACCEPT":  # rotation (6): the parent's stream starts over after an ACCEPT of its child
            sn.difference_update({k for k in sn if k[0] == parent})
        earlier.append((parent, sum(p != ch for _, _, p, ch in rows[:used]), used))
        table[(v["verdict"], v02)] += 1
        gates.append({"run": run, "v01": v["verdict"], "v01_pairs": v["n"], "v02": v02, "v02_pairs": used,
                      "logged_rows": len(rows), "min_effect": me, "virtual_cached_parent": cached})
    decided = [g for g in gates if g["v02"] != "undetermined"]  # undetermined gates are never imputed (STATEMENT)
    return {"gates": gates, "n": len(gates), "cross": {f"{a}->{b}": k for (a, b), k in sorted(table.items())},
            "undetermined": len(gates) - len(decided),
            "pairs_v01": sum(g["v01_pairs"] for g in gates),
            "pairs_v01_decided": sum(g["v01_pairs"] for g in decided),
            "pairs_v02": sum(g["v02_pairs"] for g in decided),
            "virtual_cached_parent": sum(g["virtual_cached_parent"] for g in decided),
            "calls_v01": sum(2 * g["v01_pairs"] for g in gates)}


def replay_units(log_root: Path) -> dict[str, Any]:
    """Every live v0.2 gate of R2-v2b from its verdicts.jsonl (schedule, known parent scores, rows used)."""
    changed = undetermined = n = 0
    diffs = []
    for path in sorted(log_root.glob("*/*/v0.2-run*/verdicts.jsonl")):
        for g in read_jsonl(path):
            v = g["verdict"]
            sched = [Row(c, s, k is not None) for c, s, k in g["schedule"]]
            known = {(c, s): k for c, s, k in g["schedule"] if k is not None}
            rows = [tuple(r) for r in g["rows"]]
            status, used = run_gate(rows, horizon=v["horizon"], min_effect=v["min_effect"], known=known,
                                    schedule=sched, alpha=v["alpha"], alpha_f=v["alpha_f"])
            n += 1
            if status == "KEEP_SAMPLING":
                undetermined += 1
            elif (status, used) != (v["verdict"], v["n"]):
                changed += 1
                diffs.append({"log": str(path.relative_to(log_root)), "logged": [v["verdict"], v["n"]],
                              "now": [status, used]})
    return {"n": n, "changed": changed, "undetermined": undetermined, "diffs": diffs[:10]}


def replay_doc(doc: dict, root: Path = common.ROOT) -> dict[str, Any]:
    """bench.parity hook: replay the live gates named by results/R2v2.json's logs."""
    return replay_units(root / doc["logs"])
