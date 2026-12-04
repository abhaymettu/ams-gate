"""Draw the README figures in docs/assets/ from results/*.json (CONTRACTS S8, invariant I6).

    python -m report.figures           build every figure and render it to PNG with headless Chrome at 2x
    python -m report.figures --check   exit 1 when a PNG is missing or its source stamp differs from a fresh build

Each figure is an HTML page built here from results/*.json; numbers pass through report.render's formatters. Every
PNG carries a tEXt chunk with the sha256 of the page it was drawn from, so --check binds the committed images to the
results without a browser. Each figure has a light and a dark variant for GitHub's two themes. Chrome is found via
$CHROME, then the usual install paths. Exit 0 ok, 1 drift, 2 build or render error.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from html import escape
from pathlib import Path

from report.render import RESULTS, ROOT, RenderError, num, pct

ASSETS = ROOT / "docs" / "assets"
STAMP_KEY = b"ams-gate-source-sha256"
PNG_SIG = b"\x89PNG\r\n\x1a\n"

# GitHub's light and dark canvases, text inks and borders; series colours are Okabe-Ito steps validated for
# colour-vision deficiency on each surface. Stage 1 and the gated series wear blue, stage 2 and the naive series
# vermillion, and shape repeats every colour distinction (hatched versus solid, dashed versus solid, text labels).
THEMES = {
    "light": {"ink": "#1f2328", "muted": "#59636e", "line": "#d1d9e0", "panel": "#f6f8fa", "canvas": "#ffffff",
              "blue": "#0072B2", "verm": "#D55E00", "blue_soft": "#e6f1f8", "verm_soft": "#fbeee6"},
    "dark": {"ink": "#f0f6fc", "muted": "#9198a1", "line": "#3d444d", "panel": "#151b23", "canvas": "#0d1117",
             "blue": "#3B97D3", "verm": "#E07B39", "blue_soft": "#0f2638", "verm_soft": "#2d1a10"},
}

BASE_CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body { width: %(w)dpx; height: %(h)dpx; overflow: hidden; background: transparent; }
body { font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", system-ui, sans-serif;
       color: %(ink)s; -webkit-font-smoothing: antialiased; font-feature-settings: "tnum" 1; }
code, .mono { font-family: ui-monospace, "SF Mono", SFMono-Regular, Menlo, monospace; font-size: 0.92em; }
.eyebrow { font-size: 11.5px; font-weight: 650; letter-spacing: 0.09em; text-transform: uppercase; color: %(muted)s; }
"""


def page(width: int, height: int, theme: str, css: str, body: str) -> str:
    t = THEMES[theme]
    style = (BASE_CSS % {"w": width, "h": height, **t}) + (css % t)
    return (f'<!DOCTYPE html><html><head><meta charset="utf-8"><style>{style}</style></head>'
            f"<body>{body}</body></html>\n")


ARCH_W, ARCH_H = 960, 448

ARCH_CSS = """
.wrap { position: relative; width: 960px; height: 448px; padding: 8px 4px; }
.row { display: grid; grid-template-columns: 138px 40px 300px 40px 282px 40px 112px; align-items: stretch; }
.card { border: 1.5px solid %(line)s; border-radius: 14px; background: %(panel)s; padding: 16px 16px 14px; }
.card h3 { font-size: 18px; font-weight: 680; letter-spacing: -0.01em; margin: 6px 0 10px; line-height: 1.2; }
.card p { font-size: 14px; line-height: 1.45; color: %(muted)s; }
.input { align-self: start; }
.stage1 { border-color: %(blue)s; }
.stage2 { border-color: %(verm)s; }
.stage1 .eyebrow { color: %(blue)s; } .stage2 .eyebrow { color: %(verm)s; }
ul { list-style: none; }
li { font-size: 14px; line-height: 1.4; padding-left: 14px; position: relative; margin-bottom: 7px; }
li::before { content: ""; position: absolute; left: 0; top: 0.58em; width: 5px; height: 5px; border-radius: 50%%;
             background: %(muted)s; }
.shrink { margin-top: 12px; border: 1.5px dashed %(muted)s; border-radius: 10px; padding: 9px 11px;
          font-size: 13px; line-height: 1.4; color: %(muted)s; }
.shrink b { color: %(ink)s; font-weight: 620; }
.drops { margin-top: 14px; padding-top: 12px; border-top: 1px solid %(line)s; }
.drops .eyebrow { margin-bottom: 8px; display: block; }
.chip { display: flex; align-items: baseline; gap: 8px; font-size: 13px; color: %(muted)s; margin-bottom: 6px;
        line-height: 1.35; }
.chip .tag { flex: none; font-family: ui-monospace, "SF Mono", Menlo, monospace; font-size: 11.5px; font-weight: 650;
             letter-spacing: 0.02em; border: 1.5px solid %(muted)s; color: %(ink)s; border-radius: 6px;
             padding: 2px 6px 1px; }
.arrow { display: flex; align-items: flex-start; justify-content: center; padding-top: 52px; }
.out { display: flex; flex-direction: column; align-items: center; padding-top: 34px; text-align: center; }
.accept { font-family: ui-monospace, "SF Mono", Menlo, monospace; font-size: 13px; font-weight: 700;
          letter-spacing: 0.03em; color: %(canvas)s; background: %(ink)s; border-radius: 8px; padding: 9px 9px 8px; }
.out p { font-size: 12.5px; line-height: 1.4; color: %(muted)s; margin-top: 10px; }
.legend { position: absolute; left: 4px; right: 4px; bottom: 8px; display: flex; gap: 26px; align-items: center;
          font-size: 13px; color: %(muted)s; }
.legend span { display: inline-flex; align-items: center; gap: 8px; }
.sw-solid { width: 26px; height: 0; border-top: 2px solid %(muted)s; }
.sw-dash { width: 22px; height: 14px; border: 1.5px dashed %(muted)s; border-radius: 4px; }
.sw-out { font-family: ui-monospace, "SF Mono", Menlo, monospace; font-size: 10.5px; font-weight: 650;
          border: 1.5px solid %(muted)s; color: %(ink)s; border-radius: 5px; padding: 1px 5px; }
.sw-fill { font-family: ui-monospace, "SF Mono", Menlo, monospace; font-size: 10.5px; font-weight: 700;
           background: %(ink)s; color: %(canvas)s; border-radius: 5px; padding: 2px 6px; }
"""


def arrow(color: str) -> str:
    return (f'<div class="arrow"><svg width="40" height="14" viewBox="0 0 40 14" aria-hidden="true">'
            f'<path d="M2 7 H32" stroke="{color}" stroke-width="2" stroke-linecap="round"/>'
            f'<path d="M30 2.5 L37 7 L30 11.5" fill="none" stroke="{color}" stroke-width="2" '
            f'stroke-linecap="round" stroke-linejoin="round"/></svg></div>')


def architecture(theme: str) -> str:
    t = THEMES[theme]
    body = f"""<div class="wrap"><div class="row">
<div class="card input"><span class="eyebrow">Input</span><h3>Candidate edit</h3>
<p>A child that beat its parent on the optimizer's own runs.</p></div>
{arrow(t["muted"])}
<div class="card stage1"><span class="eyebrow">Stage 1 &middot; Does it replicate?</span>
<h3>Fresh-pair sequential gate</h3>
<ul><li>Re-score parent and child on (case, seed) pairs the optimizer never saw.</li>
<li>Check an always-valid confidence sequence after every batch.</li>
<li>Stop at the first decision.</li></ul>
<div class="shrink"><b>Kelley shrinkage</b> pulls the gain toward the loop's history. Reported as
<code>shrunk_gain</code>, never decides.</div>
<div class="drops"><span class="eyebrow">Dropped</span>
<div class="chip"><span class="tag">REJECT</span>upper bound below min_gain</div>
<div class="chip"><span class="tag">NOISE</span>budget spent, no decision</div></div></div>
{arrow(t["muted"])}
<div class="card stage2"><span class="eyebrow">Stage 2 &middot; Right reason?</span>
<h3>Counterfactual flip probe</h3>
<ul><li>The edit names its rule and the strongest rival rule.</li>
<li>Flip the one fact the two disagree on; an oracle says which is right.</li>
<li>Placebo: flip a fact neither rule uses.</li></ul>
<div class="drops"><span class="eyebrow">Dropped</span>
<div class="chip"><span class="tag">UNDISCRIMINATED</span></div>
<div class="chip">probe fails, or the placebo moves the output as much</div></div></div>
{arrow(t["muted"])}
<div class="out"><span class="accept">ACCEPT</span><p>Kept. New best is the parent score plus the fresh gain.</p></div>
</div>
<div class="legend"><span><i class="sw-solid"></i>Solid: decides</span>
<span><i class="sw-dash"></i>Dashed: reported only</span>
<span><i class="sw-out">NOISE</i>Outlined: edit dropped</span>
<span><i class="sw-fill">ACCEPT</i>Filled: edit kept</span></div></div>"""
    return page(ARCH_W, ARCH_H, theme, ARCH_CSS, body)


RES_W, RES_H = 960, 218

RES_CSS = """
.wrap { width: 960px; height: 218px; padding: 6px 4px; display: flex; flex-direction: column; }
.panels { display: grid; grid-template-columns: repeat(3, 1fr); gap: 28px; }
.panel { border-top: 1.5px solid %(line)s; padding-top: 14px; }
.panel h3 { font-size: 16px; font-weight: 680; letter-spacing: -0.01em; }
.panel .sub { font-size: 12.5px; color: %(muted)s; margin: 3px 0 14px; line-height: 1.35; }
.bar-row { margin-bottom: 12px; }
.bar-label { font-size: 13px; color: %(ink)s; margin-bottom: 5px; display: flex; justify-content: space-between; }
.bar-label .v { font-weight: 650; }
.bar-label .ci { color: %(muted)s; font-weight: 400; margin-left: 6px; }
svg { display: block; overflow: visible; }
.legend { display: flex; gap: 26px; font-size: 13px; color: %(muted)s; align-items: center; margin-top: 10px; }
.legend span { display: inline-flex; align-items: center; gap: 8px; }
"""

TRACK_W = 280


def bar(value: float, lo: float | None, hi: float | None, top: float, color: str, hatched: bool, muted: str) -> str:
    """One horizontal bar on a 0..top axis with its interval whisker; hatched marks the naive accept step."""
    def x(v: float) -> float:
        return max(0.0, min(TRACK_W, v / top * TRACK_W))

    fill = f"url(#hatch-{color[1:]})" if hatched else color
    w = max(x(value), 4.0)
    edge = f' stroke="{color}" stroke-width="1.5"' if hatched else ""
    whisker = "" if lo is None or hi is None else (
        f'<path d="M{x(lo):.2f} 9 H{x(hi):.2f} M{x(lo):.2f} 4 V14 M{x(hi):.2f} 4 V14" stroke="{muted}" '
        'stroke-width="1.6" stroke-linecap="round" fill="none"/>')
    return (f'<svg width="{TRACK_W}" height="18" viewBox="0 0 {TRACK_W} 18">'
            f'<defs><pattern id="hatch-{color[1:]}" width="6" height="6" patternUnits="userSpaceOnUse" '
            f'patternTransform="rotate(45)"><rect width="6" height="6" fill="{color}" fill-opacity="0.18"/>'
            f'<line x1="0" y1="0" x2="0" y2="6" stroke="{color}" stroke-width="2.6"/></pattern></defs>'
            f'<rect x="0" y="2" width="{w:.2f}" height="14" rx="4" fill="{fill}"{edge}/>'
            f'{whisker}</svg>')


def metric(results: dict, arm: str, name: str) -> dict:
    if arm not in results:
        raise RenderError(f"figure needs results/{arm}.json")
    if name not in results[arm]["metrics"]:
        raise RenderError(f"{arm}:{name}: no such metric in results/{arm}.json")
    return results[arm]["metrics"][name]


def panel(title: str, sub: str, rows: list[tuple[str, dict, bool]], fmt, t: dict) -> str:
    top = max(m["ci_high"] if m["ci_high"] is not None else m["value"] for _, m, _ in rows) * 1.04
    if not top > 0:
        raise RenderError(f"panel {title!r}: no positive value to scale its bars")
    out = [f'<div class="panel"><h3>{escape(title)}</h3><p class="sub">{escape(sub)}</p>']
    for label, m, naive in rows:
        color = t["verm"] if naive else t["blue"]
        ci = f"[{fmt(m['ci_low'])}, {fmt(m['ci_high'])}]" if m["ci_low"] is not None else ""
        out.append(f'<div class="bar-row"><div class="bar-label"><span>{escape(label)}</span>'
                   f'<span><span class="v">{fmt(m["value"])}</span><span class="ci">{ci}</span></span></div>'
                   f'{bar(m["value"], m["ci_low"], m["ci_high"], top, color, naive, t["muted"])}</div>')
    return "".join(out) + "</div>"


def results_summary(theme: str, results: dict) -> str:
    t = THEMES[theme]
    kept_n, kept_g = metric(results, "R2", "naive.edits_kept"), metric(results, "R2", "ams-gate.edits_kept")
    gain_n, gain_g = metric(results, "R2", "naive.heldout_gain"), metric(results, "R2", "ams-gate.heldout_gain")
    wrong_n, wrong_g = (metric(results, "CF1", "undetected_wrong_naive"),
                        metric(results, "CF1", "undetected_wrong_flip"))
    runs, edits = num(kept_n["n"]), num(wrong_n["n"])
    panels = [
        panel("Edits kept per GEPA run", f"Mean over {runs} runs per arm, same task and budget.",
              [("GEPA naive", kept_n, True), ("GEPA + ams-gate", kept_g, False)], num, t),
        panel("Held-out gain over the seed", "Test-split score gain of the final prompt.",
              [("GEPA naive", gain_n, True), ("GEPA + ams-gate", gain_g, False)], num, t),
        panel("Wrong rule edits let through", f"Share of {edits} model-written rule edits.",
              [("Examples pass", wrong_n, True), ("+ flip probe", wrong_g, False)], pct, t),
    ]
    sw, solid, whisker = _swatches(t)
    body = (f'<div class="wrap"><div class="panels">{"".join(panels)}</div>'
            f'<div class="legend"><span>{sw}Hatched: naive accept step</span><span>{solid}Solid: with ams-gate</span>'
            f'<span>{whisker}95% interval</span></div></div>')
    return page(RES_W, RES_H, theme, RES_CSS, body)


def _swatches(t: dict) -> tuple[str, str, str]:
    """Legend swatches: hatched baseline, solid ams-gate, 95% whisker."""
    sw = ('<svg width="24" height="12"><defs><pattern id="lg" width="6" height="6" patternUnits="userSpaceOnUse" '
          f'patternTransform="rotate(45)"><rect width="6" height="6" fill="{t["verm"]}" fill-opacity="0.18"/>'
          f'<line x1="0" y1="0" x2="0" y2="6" stroke="{t["verm"]}" stroke-width="2.6"/></pattern></defs>'
          f'<rect x="1" y="1" width="22" height="10" rx="3" fill="url(#lg)" stroke="{t["verm"]}" '
          'stroke-width="1.5"/></svg>')
    solid = f'<svg width="24" height="12"><rect x="1" y="1" width="22" height="10" rx="3" fill="{t["blue"]}"/></svg>'
    whisker = (f'<svg width="24" height="12"><path d="M3 6 H21 M3 2 V10 M21 2 V10" stroke="{t["muted"]}" '
               'stroke-width="1.6" stroke-linecap="round" fill="none"/></svg>')
    return sw, solid, whisker


V02_ARMS = ("N0v2", "S1v2", "R2v2")  # the v0.2 figure is built once all three results files exist
V02_CELL = "claude-haiku-5-5.dyck_languages"


def v02_summary(theme: str, results: dict) -> str:
    """v0.2 results: null false-ACCEPT per route, gate calls per gate, held-out gain (hatched: the baseline)."""
    t = THEMES[theme]
    bar_v = float(results["N0v2"]["config"]["bar"])
    k = int(results["R2v2"]["metrics"][f"{V02_CELL}.v0.2.heldout_gain"]["n"])
    runs = "mean of " + num(k) + " runs" if k > 1 else num(k) + " run"
    panels = [
        panel("False ACCEPT under the null", f"Auto mode, one cell per route; bar {num(bar_v)}.",
              [("EXACT, binary (B1)", metric(results, "N0v2", "B1.false_accept_rate"), False),
               ("BET-FIXED, skewed (U3)", metric(results, "N0v2", "U3.false_accept_rate"), False),
               ("EXACT + cache (L1)", metric(results, "N0v2", "L1.false_accept_per_gated"), False)], pct, t),
        panel("Gate calls per gate", "Greedy loop simulation, binary scores.",
              [("v0.1 gate", metric(results, "S1v2", "binary.v0.1.gate_calls_per_gate"), True),
               ("v0.2 gate", metric(results, "S1v2", "binary.v0.2.gate_calls_per_gate"), False)], num, t),
        panel("Held-out gain over the seed", f"GEPA, Haiku, dyck_languages, {runs} per arm.",
              [("GEPA naive", metric(results, "R2v2", f"{V02_CELL}.naive.heldout_gain"), True),
               ("GEPA + v0.2 hook", metric(results, "R2v2", f"{V02_CELL}.v0.2.heldout_gain"), False)], num, t),
    ]
    sw, solid, whisker = _swatches(t)
    body = (f'<div class="wrap"><div class="panels">{"".join(panels)}</div>'
            f'<div class="legend"><span>{sw}Hatched: baseline (v0.1 gate or naive accept step)</span>'
            f'<span>{solid}Solid: ams-gate v0.2</span><span>{whisker}95% interval</span></div></div>')
    return page(RES_W, RES_H, theme, RES_CSS, body)


def load_results() -> dict[str, dict]:
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(RESULTS.glob("*.json"))}


def build(results: dict) -> dict[str, tuple[str, int, int]]:
    """Every figure: asset file name -> (page source, css width, css height)."""
    out = {}
    for theme in THEMES:
        out[f"architecture-{theme}.png"] = (architecture(theme), ARCH_W, ARCH_H)
        out[f"results-summary-{theme}.png"] = (results_summary(theme, results), RES_W, RES_H)
        if "R2v2" in results:  # the README shows this figure once R2v2 exists, so its inputs must all be there
            missing = [a for a in V02_ARMS if a not in results]
            if missing:
                raise SystemExit(f"results-v02 figure: R2v2 exists but {', '.join(missing)} not yet run")
            out[f"results-v02-{theme}.png"] = (v02_summary(theme, results), RES_W, RES_H)
    return out


def sha(source: str) -> str:
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def chunks(data: bytes):
    if not data.startswith(PNG_SIG):
        raise RenderError("not a PNG")
    i = len(PNG_SIG)
    while i < len(data):
        (length,) = struct.unpack(">I", data[i:i + 4])
        yield data[i + 4:i + 8], data[i + 8:i + 8 + length], i, i + 12 + length
        i += 12 + length


def stamp(png: bytes, digest: str) -> bytes:
    """Insert a tEXt chunk carrying the source digest right after IHDR."""
    kind, _, _, end = next(chunks(png))
    if kind != b"IHDR":
        raise RenderError("PNG without a leading IHDR")
    body = b"tEXt" + STAMP_KEY + b"\0" + digest.encode()
    chunk = struct.pack(">I", len(body) - 4) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
    return png[:end] + chunk + png[end:]


def read_stamp(png: bytes) -> str | None:
    for kind, data, _, _ in chunks(png):
        if kind == b"tEXt" and data.startswith(STAMP_KEY + b"\0"):
            return data[len(STAMP_KEY) + 1:].decode()
    return None


def chrome() -> str:
    for c in (os.environ.get("CHROME"), "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
              shutil.which("google-chrome"), shutil.which("chromium"), shutil.which("chromium-browser")):
        if c and Path(c).exists():
            return c
    raise RenderError("no Chrome found; set $CHROME to a Chrome or Chromium binary")


def render_png(source: str, width: int, height: int) -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        html, png = Path(tmp) / "figure.html", Path(tmp) / "figure.png"
        html.write_text(source, encoding="utf-8")
        cmd = [chrome(), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2",
               f"--window-size={width},{height}", "--default-background-color=00000000",
               f"--user-data-dir={tmp}/profile", f"--screenshot={png}", html.as_uri()]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False)
        if r.returncode != 0 or not png.is_file():
            raise RenderError(f"Chrome failed to render: {r.stderr.strip()[-400:]}")
        return png.read_bytes()


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv not in ([], ["--check"]):
        print("usage: python -m report.figures [--check]", file=sys.stderr)
        return 2
    check = argv == ["--check"]
    report: dict = {"ok": False, "mode": "check" if check else "write", "figures": {}}
    try:
        figures = build(load_results())
        for name, (source, width, height) in figures.items():
            path, digest = ASSETS / name, sha(source)
            current = read_stamp(path.read_bytes()) if path.is_file() else None
            if check:
                report["figures"][name] = ("matches" if current == digest else
                                           "missing" if not path.is_file() else "drift")
            elif current == digest:
                report["figures"][name] = "unchanged"
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(stamp(render_png(source, width, height), digest))
                report["figures"][name] = "written"
    except (RenderError, OSError, KeyError, TypeError, ValueError, subprocess.TimeoutExpired) as e:
        report["error"] = str(e)
        print(f"report.figures: error: {e}", file=sys.stderr)
        print(json.dumps(report))
        return 2
    report["ok"] = all(v in ("matches", "unchanged", "written") for v in report["figures"].values())
    for k, v in report["figures"].items():
        print(f"  docs/assets/{k}: {v}", file=sys.stderr)
    if not report["ok"]:
        print("  redraw with `python -m report.figures`", file=sys.stderr)
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
