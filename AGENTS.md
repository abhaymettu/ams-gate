# AGENTS.md

Two readers use this file. Working on this repo: read the sections below. Installing `ams-gate` into another repo:
skip to the block at the end, which is the text `ams-gate init` writes.

## Map

| Path | Holds |
|---|---|
| `ams_gate/gate.py` | `gate()`: fresh disjoint pairs, sequential or fixed bound, the `Verdict` |
| `ams_gate/stats/` | case-clustered SE, confidence sequence, betting bound, Kelley shrinkage, G-study and D-study |
| `ams_gate/counterfactual/` | flip-one-fact probe, placebo flip, `discriminate()`, the checkout reference domain |
| `ams_gate/integrations/` | GEPA, Harness² and hill-climb hooks; each changes only the host's accept step |
| `ams_gate/install/` | `doctor`, `init`, `verify`, `uninstall`, and the entry-file text below |
| `ams_gate/golden/` | golden vectors that `ams-gate selftest` runs |
| `bench/` | `STATEMENT.md` (pre-registration, frozen) and one module per arm: N0 K1 S1 CF1 R1 R2 H1 |
| `results/` | `<ARM>.json` per arm, plus raw logs; the only source of reported numbers |
| `report/` | `render.py` (README, docs/BENCHMARKS.md, site/writeup.md from `templates/`) and `figures.py` (docs/assets) |
| `tests/` | unit, invariant and composition tests; claim IDs (`C25`) map to `.design-gate/CLAIMS.lock.md` |
| `DESIGN.md`, `KERNEL/` | design, contracts (S1 to S8), invariants (I1 to I6) |

## Commands

```sh
make verify                                   # the CI gate: venv, ruff, pytest, selftest, numbers, figures
.venv/bin/python -m pytest -q                 # tests only
.venv/bin/python -m ruff check ams_gate tests bench report scripts
.venv/bin/python -m report.render             # re-render README.md, docs/BENCHMARKS.md, site/writeup.md
.venv/bin/python -m report.render --check --require-all
.venv/bin/python -m report.figures            # redraw docs/assets/*.png (needs Chrome or Chromium; $CHROME)
.venv/bin/python -m report.figures --check
```

`make venv` creates `.venv` with `uv`. Arms run with `python -m bench.<arm>` (R1 and R2: `python -m bench.r1r2 all`);
the LLM arms call a live model and are not part of `make verify`.

## Invariants

- **Numbers come only from `results/*.json`.** `README.md`, `docs/BENCHMARKS.md` and `site/writeup.md` are
  generated: edit `report/templates/`, then re-render. A numeral typed into a template fails `--check` unless it sits
  inside a phrase of `report/allowed_numerals.txt` (versions, years, citation IDs, each with a reason).
- **Figures are stamped.** Each PNG in `docs/assets/` carries the sha256 of the page it was drawn from. After a
  results or `report/figures.py` change, redraw and commit the PNGs.
- **Pre-registration is frozen.** Never edit `bench/STATEMENT.md` or a pass bar to fit a result. Each results file
  records the statement's sha256; a missed bar is reported as missed.
- **Selection never decides.** No verdict uses a (case, seed) from a selection run, and fresh seeds are disjoint
  from selection seeds (I1, I2).
- **Error control holds under every look.** Changes to `ams_gate/stats/` must keep the null false-accept rate within
  `alpha` in both modes (I4, Monte Carlo tests). Kelley shrinkage is reported and never decides.
- **The probe is independent of the gate.** The counterfactual stage only downgrades an ACCEPT to UNDISCRIMINATED;
  it never turns a REJECT or NOISE into an ACCEPT.
- **Verdict schema is stable.** Every verdict carries `verdict`, `n`, `paired_gain`, `se`, `ci_low`, `ci_high`,
  `reliability`, `shrunk_gain`, `stop_reason`, `fresh_seeds`, `selection_gain` (I3). CLI exit codes: ACCEPT 0,
  REJECT 10, NOISE 11, UNDISCRIMINATED 12.
- **Integrations touch only the accept step,** and unpatching restores the host exactly (I5).

## Edit boundaries

- Do not hand-edit `README.md`, `docs/BENCHMARKS.md`, `site/writeup.md`, `docs/assets/*.png` or `results/*.json`.
- A change to `DESIGN.md` or `KERNEL/` changes the locked claims; keep the tests that name them passing.
- No em dashes in code, docs or templates. Python 3.10+, numpy is the only runtime dependency.

<!-- ams-gate:begin -->
## ams-gate: keep only the gains that replicate

1. Run `ams-gate doctor .` (missing? `uv tool install git+https://github.com/abhaymettu/ams-gate`) and read the plan it prints.
2. At each accept step it names, apply the one-line patch it prints there and change nothing else.
3. Run `ams-gate selftest`; it must exit 0.
4. Run this repo's own tests.
5. If any step fails, revert your patch.
<!-- ams-gate:end -->
