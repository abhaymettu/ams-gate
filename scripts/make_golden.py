"""Write ams_gate/golden/*.json: exact constructions (no RNG), so each expected verdict can be checked by hand.

null_edit: 200 confirm pairs, d alternates +0.2/-0.2 (mean exactly 0 at every even t): never ACCEPT.
plus3se_fixed: 100 pairs, d = 0.03 +- 0.1 alternating: se 0.1 / sqrt(99) (CR1), gain 2.985 se; fixed mode: ACCEPT.
plus4se_seq: 100 pairs, d = 0.04 +- 0.1; sequential mode: ACCEPT by t = 100.
selection_only: 30 selection pairs with d = +0.5 (seed 0), then 200 confirm pairs with d = +-0.1 (seed 1000) and
  min_gain 0.05: REJECT. Pooling selection with confirm data would not REJECT, so the vector catches an I1 breach.
"""

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "ams_gate" / "golden"


def rows(n, gain, spread, seed, split, base_off=0):
    out = []
    for i in range(n):
        case = f"case-{i + base_off:03d}"
        parent = round(0.3 + 0.4 * (i % 5) / 4, 6)
        d = gain + (spread if i % 2 == 0 else -spread)
        out.append({"candidate": "parent", "case": case, "seed": seed, "split": split, "score": parent})
        out.append({"candidate": "child", "case": case, "seed": seed, "split": split, "score": round(parent + d, 6)})
    return out


def cfg(mode, max_pairs, min_gain=0.0):
    return {"mode": mode, "alpha": 0.05, "min_gain": min_gain, "max_pairs": max_pairs, "batch": 10, "min_pairs": 20}


VECTORS = {
    "null_edit": {"config": cfg("sequential", 200), "records": rows(200, 0.0, 0.2, 1000, "confirm"),
                  "expect": ["REJECT", "NOISE"], "expect_fields": {}},
    "plus3se_fixed": {"config": cfg("fixed", 100), "records": rows(100, 0.03, 0.1, 1000, "confirm"),
                      "expect": ["ACCEPT"], "expect_fields": {"paired_gain": 0.03, "se": 0.1 / 99**0.5, "n": 100}},
    "plus4se_seq": {"config": cfg("sequential", 100), "records": rows(100, 0.04, 0.1, 1000, "confirm"),
                    "expect": ["ACCEPT"], "expect_fields": {}},
    "selection_only": {"config": cfg("sequential", 200, 0.05),
                       "records": [{**r, "score": r["score"]} for r in rows(30, 0.5, 0.0, 0, "selection")]
                       + rows(200, 0.0, 0.1, 1000, "confirm"),
                       "expect": ["REJECT"],
                       "expect_fields": {"selection_gain": 0.5, "fresh_seeds": [1000], "selection_seeds": [0]}},
}

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, v in VECTORS.items():
        doc = {"name": name, "parent": "parent", "child": "child", **v}
        (OUT / f"{name}.json").write_text(json.dumps(doc, indent=1) + "\n")
        print(OUT / f"{name}.json")
