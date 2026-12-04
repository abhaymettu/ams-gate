"""Golden vectors v0.2 (DESIGN-V02 15.2 items 1 to 3), exact rationals, shipped in `ams_gate/golden/v02/`.

`build()` writes them from first principles (math.comb and Fraction, independent of the gate's tables); `check()`
re-derives each value through `ams_gate.auto.exact` and `ams_gate.auto.emix` and lists mismatches. `ams-gate selftest`
runs `check()`.
"""

from __future__ import annotations

import json
import math
from fractions import Fraction
from importlib import resources
from pathlib import Path
from typing import Any

from ams_gate.auto import emix, exact

CUTOFF_MS = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 15)
ALPHA = Fraction(1, 20)
M1 = "553/1000"
SEQUENCES = {"all_ties": ["1/2"] * 10, "all_repairs": ["1"] * 10, "alternating": ["1", "0"] * 5}
CERT_CASES = (  # (n, b, c, rows read): hand-checkable prefixes
    (20, 0, 6, 6),  # ACCEPT impossible: p_acc(14, 6) = P(Bin(20, 1/2) >= 14) = 0.0577 > 0.05
    (20, 6, 0, 6),  # REJECT impossible (the mirror)
    (20, 6, 6, 16),  # NOISE certain: p_acc(10, 6) = P(Bin(16, 1/2) >= 10) > 0.05, and its mirror
    (20, 15, 0, 15),  # ACCEPT certain: p_acc(15, 5) = P(Bin(20, 1/2) >= 15) <= 0.05
    (20, 0, 15, 15),  # REJECT certain (the mirror)
)


def _tail(b: int, c: int) -> Fraction:
    m = b + c
    return Fraction(1) if m == 0 else Fraction(sum(math.comb(m, r) for r in range(b, m + 1)), 2**m)


def _s(x: Fraction) -> str:
    return f"{x.numerator}/{x.denominator}"


def build() -> dict[str, Any]:
    rows = []
    for m in CUTOFF_MS:
        k = next((k for k in range(m + 1) if _tail(k, m - k) <= ALPHA), m + 1)
        rows.append({"m": m, "k": k, "a": _s(_tail(k, m - k) if k <= m else Fraction(0))})
    certs = []
    for n, b, c, t in CERT_CASES:
        f = n - t
        acc_c, acc_i = _tail(b, c + f) <= ALPHA, _tail(b + f, c) > ALPHA
        rej_c, rej_i = _tail(c, b + f) <= ALPHA, _tail(c + f, b) > ALPHA
        action = "ACCEPT" if acc_c else "REJECT" if rej_c else "NOISE" if (acc_i and rej_i) else None
        certs.append({"n": n, "alpha": _s(ALPHA), "t": t, "b": b, "c": c, "f": f,
                      "p_acc_worst": _s(_tail(b, c + f)), "p_acc_best": _s(_tail(b + f, c)),
                      "accept_certain": acc_c, "accept_impossible": acc_i, "reject_certain": rej_c,
                      "reject_impossible": rej_i, "action": action})
    fut = []
    m1 = Fraction(M1)
    for name, xs in SEQUENCES.items():
        total = Fraction(0)
        for rho in emix.RHO_EXACT:
            lam = rho / (1 - m1)
            w = Fraction(1)
            for x in xs:
                w *= 1 - lam * (Fraction(x) - m1)
            total += w
        fut.append({"name": name, "m1": M1, "xs": xs, "F": _s(total / 8), "F_float": float(total / 8)})
    return {"mcnemar_cutoffs.json": {"alpha": _s(ALPHA), "source": "Chen and Li 2026, Table A.3", "rows": rows},
            "certificates.json": {"source": "DESIGN-V02 4.3, 15.2 item 2", "cases": certs},
            "futility.json": {"source": "DESIGN-V02 4.4, 15.2 item 3", "rho": [str(r) for r in emix.RHO_EXACT],
                              "sequences": fut}}


def write(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for name, doc in build().items():
        (dest / name).write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def load() -> dict[str, Any]:
    base = resources.files("ams_gate") / "golden" / "v02"
    return {name: json.loads((base / name).read_text(encoding="utf-8")) for name in build()}


def check(docs: dict[str, Any] | None = None) -> list[str]:
    """Mismatches between the frozen vectors and the shipped code (empty when all agree)."""
    docs = docs if docs is not None else load()
    bad: list[str] = []
    cut = docs["mcnemar_cutoffs.json"]
    for r in cut["rows"]:
        if exact.k_alpha(r["m"], Fraction(cut["alpha"])) != r["k"] or exact.null_size(r["m"], Fraction(cut["alpha"])) != Fraction(r["a"]):
            bad.append(f"mcnemar_cutoffs m={r['m']}")
    for c in docs["certificates.json"]["cases"]:
        got = exact.certificate(c["b"], c["c"], c["f"], Fraction(c["alpha"]))
        if got != c["action"] or exact.p_acc_exact(c["b"] + c["f"], c["c"]) != Fraction(c["p_acc_best"]):
            bad.append(f"certificates b={c['b']} c={c['c']} f={c['f']}")
    for s in docs["futility.json"]["sequences"]:
        if emix.exact_value(s["xs"], s["m1"], -1) != Fraction(s["F"]):
            bad.append(f"futility {s['name']} (exact)")
        lw = emix.init()
        for x in s["xs"]:
            lw = emix.update(lw, float(Fraction(x)), float(Fraction(s["m1"])), -1)
        if abs(math.exp(float(emix.value(lw))) - s["F_float"]) > 1e-9 * max(1.0, s["F_float"]):
            bad.append(f"futility {s['name']} (log-space process)")
    g = gstudy_doc()
    if g is not None:
        import numpy as np

        from ams_gate.stats import gtheory

        vc = gtheory.to_variance_components(gtheory.gstudy(np.array(g["x"])))
        for k, v in g["components_raw"].items():
            if abs(vc.raw[k] - v) > 1e-12:
                bad.append(f"gstudy_pxsc raw {k}")
        for k, v in g["components"].items():
            if abs(getattr(vc, k) - v) > 1e-12:
                bad.append(f"gstudy_pxsc {k}")
    else:
        bad.append("gstudy_pxsc.json missing")
    return bad


def gstudy_doc() -> dict[str, Any] | None:
    """The fourth v0.2 vector (DESIGN-V02 15.2): the v0.1.0 K1 pilot cube and its p x (s:c) components. Frozen data,
    not rebuilt by write()."""
    try:
        return json.loads((resources.files("ams_gate") / "golden" / "v02" / "gstudy_pxsc.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


if __name__ == "__main__":  # python -m ams_gate.auto.golden: rewrite the vectors
    write(Path(__file__).resolve().parent.parent / "golden" / "v02")
