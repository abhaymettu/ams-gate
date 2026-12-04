# ruff: noqa
"""Design-time probe (no API calls): what could a text-only Stage-0 see in v0.1.0 R2's 31 gates?
Reads results/logs/R2/{gate_verdicts,confirm,candidates,gepa}.jsonl of the public ams-gate repo. Prints a table."""
import json, sys, collections, difflib, re, statistics as st
root = sys.argv[1]
L = lambda f: [json.loads(l) for l in open(f"{root}/{f}")]
ver = [r for r in L("gate_verdicts.jsonl") if r["arm"] == "ams-gate"]
conf = [r for r in L("confirm.jsonl") if r["arm"] == "ams-gate"]
cands = {c["candidate"]: c for c in L("candidates.jsonl")}
gepa = L("gepa.jsonl")
order = {c: float(v["ts"]) for c, v in cands.items()}
secs = [float(r["secs"]) for r in conf]
print(f"confirm evals {len(conf)}, mean secs/eval {st.mean(secs):.2f}, median {st.median(secs):.2f}, total {sum(secs)/3600:.2f} h serial")
by_run = collections.defaultdict(list)
for r in ver: by_run[r["run"]].append(r)
for run in by_run: by_run[run].sort(key=lambda r: r["ts"])
rows = []
for run, vs in by_run.items():
    cr = sorted([c for c in conf if str(c["run"]) == str(run)], key=lambda c: float(c["ts"]))
    prev = 0.0
    for v in vs:
        grp = [c for c in cr if prev < float(c["ts"]) <= v["ts"] + 1]
        prev = v["ts"] + 1
        ids = sorted({c["candidate"] for c in grp if c["candidate"] in cands}, key=lambda c: order[c])
        if len(ids) != 2: rows.append((run, v["verdict"]["verdict"], v["verdict"]["evals"], None)); continue
        par, chi = ids[0], ids[1]
        a, b = cands[par]["text"], cands[chi]["text"]
        sim = difflib.SequenceMatcher(None, a, b).ratio()
        norm = lambda s: re.sub(r"\s+", " ", s).strip().lower()
        # literal leakage: does the child text contain a validation-case target string (len>=6) from gepa val rows?
        targets = {g["target"] for g in gepa if str(g.get("run")) == str(run) and g.get("split") == "val" and len(g.get("target", "")) >= 6}
        leak = sum(1 for t in targets if t in b and t not in a)
        rows.append((run, v["verdict"]["verdict"], v["verdict"]["evals"], dict(sim=sim, len_ratio=len(b)/max(1, len(a)), same_norm=norm(a) == norm(b), leak=leak)))
print("run verdict evals | sim len_ratio same_norm leak")
for r in rows: print(r[0], r[1], r[2], "|", {k: (round(x, 3) if isinstance(x, float) else x) for k, x in (r[3] or {}).items()})
n_ok = [r for r in rows if r[3]]
print("resolved", len(n_ok), "of", len(rows))
alltargets = [g.get("target", "") for g in gepa if g.get("target")]
print(f"target strings in gepa.jsonl: {len(alltargets)}, max length {max(map(len, alltargets))}; targets with len >= 6: {sum(len(x) >= 6 for x in alltargets)}")
print("NOTE: the literal-target rows below test an EMPTY target set on this loop (every target is at most 5 characters): R2 gives no evidence about answer_leak either way.")
for name, f in [("noop (same after whitespace/case norm)", lambda d: d["same_norm"]), ("sim>=0.98", lambda d: d["sim"] >= 0.98), ("literal val-target leak>0", lambda d: d["leak"] > 0)]:
    hit = [r for r in n_ok if f(r[3])]
    print(f"{name}: {len(hit)} gates, verdicts {dict(collections.Counter(r[1] for r in hit))}, evals {sum(r[2] for r in hit)} of {sum(r[2] for r in n_ok)}")
