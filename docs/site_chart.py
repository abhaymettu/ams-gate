"""Draw the 17 edits GEPA kept, each with its re-tested gain and the gate's verdict, for the website.

    python3 docs/site_chart.py     # reads results/R1.json, writes docs/assets/site-edits.svg
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
edits = sorted(json.loads((ROOT / "results/R1.json").read_text())["config"]["candidates"], key=lambda e: -e["gain"])
kept = [e for e in edits if e["verdict"] == "ACCEPT"]
missed = [e for e in edits if e["verdict"] == "NOISE" and e["class"] == "replicate"]
assert (len(edits), len(kept), len(missed), {e["verdict"] for e in edits}) == (17, 5, 4, {"ACCEPT", "NOISE"})

W, STEP, L, R, TOP = 640, 25, 24, 24, 56
H = TOP + STEP * len(edits) + 126
lo, hi = -0.2, 0.4
assert all(lo < e["gain"] - e["se"] and e["gain"] + e["se"] < hi for e in edits)
fx = lambda v: L + (W - L - R) * (v - lo) / (hi - lo)
base = TOP + STEP * len(edits)
out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
       'aria-label="Accuracy gain of 17 kept edits on fresh cases, plus or minus one standard error, by gate verdict" '
       'font-family="Georgia, \'Times New Roman\', serif" fill="#1a1a1a" font-size="21">', f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
       f'<text x="{L}" y="28" font-size="22">17 edits the optimizer kept, re-tested on fresh cases</text>']
for v in (-0.2, 0, 0.2, 0.4):
    out.append(f'<path d="M{fx(v):.1f} {TOP - 12} V{base}" stroke="{"#8a8a8a" if v == 0 else "#dddddd"}" stroke-width="{2 if v == 0 else 1}"/>'
               f'<text x="{fx(v):.1f}" y="{base + 24}" text-anchor="{"start" if v == lo else "end" if v == hi else "middle"}">{f"{v:+.1f}" if v else "no gain"}</text>')
for i, e in enumerate(edits):
    y, x, ok = TOP + STEP * i, fx(e["gain"]), e["verdict"] == "ACCEPT"
    colour = "#0072B2" if ok else "#D55E00"
    if e in missed:
        out.append(f'<text x="{fx(e["gain"] + e["se"]) + 12:.1f}" y="{y + 6}" font-size="18">missed gain</text>')
    out.append(f'<path d="M{fx(e["gain"] - e["se"]):.1f} {y} H{fx(e["gain"] + e["se"]):.1f}" stroke="{colour}" stroke-width="3"/>'
               f'<circle cx="{x:.1f}" cy="{y}" r="7" fill="{colour if ok else "#ffffff"}" stroke="{colour}" stroke-width="3"/>')
y = base + 58
out += [f'<circle cx="{L + 8}" cy="{y}" r="7" fill="#0072B2" stroke="#0072B2" stroke-width="3"/><text x="{L + 26}" y="{y + 7}">gate accepts ({len(kept)})</text>',
        f'<circle cx="{L + 228}" cy="{y}" r="7" fill="#ffffff" stroke="#D55E00" stroke-width="3"/><text x="{L + 246}" y="{y + 7}">gate calls it noise ({len(edits) - len(kept)})</text>',
        f'<text x="{L}" y="{y + 34}" font-size="19" fill="#555555">Change in accuracy. Bars are one standard error.</text>',
        f'<text x="{L}" y="{y + 60}" font-size="19" fill="#555555">Missed gain: called noise, but more than one standard error up.</text>', "</svg>"]
(ROOT / "docs/assets/site-edits.svg").write_text("\n".join(out) + "\n")
