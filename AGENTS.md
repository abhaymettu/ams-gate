# AGENTS.md

Start with the [runnable example](README.md#try-it) or the [integration guide](INSTALL.md).

Two readers use this file. Working on this repo: read the sections below. Installing `ams-gate` into another repo:
skip to the block at the end, which is the text `ams-gate init` writes.

## Map

| Path | Holds |
|---|---|
| `ams_gate/gate.py` | `gate()`: fresh disjoint pairs; v0.1 sequential and fixed modes, and `mode="auto"` (the default) |
| `ams_gate/auto/` | the auto engine: type routing (EXACT, BET-FIXED, T), futility, planner, parent-score cache, `gate_many`, ledger |
| `ams_gate/stats/` | case-clustered SE, confidence sequence, betting bound, Kelley shrinkage, G-study and D-study |
| `ams_gate/stats/judge_cal.py`, `reliability.py`, `core.py` | `judge-cal` (Rogan-Gladen, PPI++, panel diagnostics), `pass@k` and `pass^k`, Wilcoxon TOST and Hodges-Lehmann interval, Holm and Benjamini-Hochberg |
| `ams_gate/integrations/family.py` | adoption budgets, case or seed identities, optional SQLite journal, `Family.compare` for a fixed candidate set |
| `ams_gate/counterfactual/` | flip-one-fact probe, placebo flip, `discriminate()`, the checkout reference domain |
| `ams_gate/integrations/` | GEPA, Harness² and hill-climb hooks; each changes only the host's accept step |
| `ams_gate/install/` | `doctor`, `init`, `verify`, `uninstall`, and the entry-file text below |
| `ams_gate/prescreen/` | optional Stage-0 drop-only prescreen for prompt, code and spec edits: local lint (0a), the Jev client (0b) with scrubber, answer store, spend cap and circuit, the frozen lock, the audit kill switch |
| `ams_gate/golden/` | golden vectors that `ams-gate selftest` runs |
| `bench/` | `STATEMENT.md` (v0.2 pre-registration, frozen; `STATEMENT-v0.1.md` for v0.1.0) and one module per arm: N0 K1 S1 CF1 R1 R2 H1, v0.2 N0v2 K1v2 S1v2 G2 CF2 R2v2 H1v2; `parity.py` replays logged arms on the current tree |
| `bench/STATEMENT-V03.md`, `bench/ac/`, `bench/g1.py`, `bench/s0.py`, `bench/g8.py` | v0.3 pre-registration (frozen); the agent-code loop AC (units, labels, planted junk, shadow, freeze, enforce, margin); arms S0G1, S0G2 to S0G5, S0G8 |
| `results/` | `<ARM>.json` per arm, plus raw logs; the only source of reported numbers |
| `report/` | `render.py` (README, docs/BENCHMARKS.md, site/writeup.md from `templates/`) and `figures.py` (docs/assets) |
| `tests/` | unit, invariant and composition tests; claim IDs (`C25`) map to `.design-gate/CLAIMS.lock.md` |
| `DESIGN.md`, `DESIGN-V02.md`, `DESIGN-V03.md`, `KERNEL/` | v0.1 design, v0.2 design (auto mode), v0.3 design (Stage-0 prescreen, I10 to I14), contracts (S1 to S8), invariants (I1 to I9) |

## Commands

From a full clone with tags, use uv and Python 3.12 for both host integrations. The first setup may download
dependencies, including pinned Harness² from GitHub. The checks use fixtures and local replay. A successful
run ends with `make verify: ok`. Missed benchmark targets remain visible even when verification passes.

```sh
UV_PYTHON=3.12 make verify                    # ruff, tests, selftest, mutants, renders, figures, parity
.venv/bin/ams-gate selftest                  # all golden vectors pass, exit 0
.venv/bin/ams-gate judge-cal --help          # calibration JSON inputs and modes
.venv/bin/python -m pytest -q                 # tests only
.venv/bin/python -m ruff check --exclude bench/design_time ams_gate tests bench report scripts
.venv/bin/python -m report.render             # re-render README.md, docs/BENCHMARKS.md, site/writeup.md
.venv/bin/python -m report.render --check --require-all
.venv/bin/python -m report.figures            # redraw docs/assets/*.png (needs Chrome or Chromium; $CHROME)
.venv/bin/python -m report.figures --check
```

`make venv` creates `.venv` with `uv`. Arms run with `python -m bench.<arm>` (R1 and R2: `python -m bench.r1r2 all`);
the LLM arms call a live model and are not part of `make verify`.
Set `HEAVY_CORES=2` to limit the shared simulation pool to two workers. To replay the Fisher test from the
recorded corpus, run `.venv/bin/python -m bench.s0 g3 --out /tmp/ams-g3`. A missed benchmark bar exits 1.

## Invariants

- **Numbers come only from `results/*.json`.** `README.md`, `docs/BENCHMARKS.md` and `site/writeup.md` are
  generated: edit `report/templates/`, then re-render. A numeral typed into a template fails `--check` unless it sits
  inside a phrase of `report/allowed_numerals.txt` (versions, years, citation IDs, each with a reason).
- **Figures are stamped.** Each PNG in `docs/assets/` carries the sha256 of the page it was drawn from. After a
  results or `report/figures.py` change, redraw and commit the PNGs.
- **Pre-registration is frozen.** Never edit `bench/STATEMENT*.md` or a pass bar to fit a result. Each results file
  records the statement's sha256; a missed bar is reported as missed.
- **Selection never decides.** No verdict uses a (case, seed) from a selection run, and fresh seeds are disjoint
  from selection seeds (I1, I2).
- **Error control holds under every look.** Changes to `ams_gate/stats/` must keep the null false-accept rate within
  `alpha` in both modes (I4, Monte Carlo tests). Kelley shrinkage is reported and never decides.
- **The probe is independent of the gate.** The counterfactual stage only downgrades an ACCEPT to UNDISCRIMINATED;
  it never turns a REJECT or NOISE into an ACCEPT.
- **Verdict schema is stable.** Every verdict carries `verdict`, `n`, `paired_gain`, `se`, `ci_low`, `ci_high`,
  `reliability`, `shrunk_gain`, `stop_reason`, `fresh_seeds`, `selection_gain` (I3); v0.1 modes keep the v0.1.0 key
  set exactly. CLI exit codes: ACCEPT 0, REJECT 10, NOISE 11, UNDISCRIMINATED 12, FUTILE 13, KEEP_SAMPLING 14,
  ERROR 15, SCREENED 16.
- **The type is declared, never inferred.** `bool` scores, a typed-dict eval return, an adapter's `outcome=`, or
  `.ams-gate/config.json` pick the route; undeclared numbers go to T. A score outside the type ends the gate ERROR.
- **The cache is EXACT-only and in contract.** Parent scores are reused only on the EXACT route, from the parent's
  own stream, in hooked loops with one-bit feedback and rotation on ACCEPT (DESIGN-V02 section 6, I7).
- **Adoption attempts share a budget.** Use one `Family` for a decision. Reserve before scoring, including
  retries. Journal it across processes. Fresh seeds alone only retest fixed tasks. See `tests/test_confirmation_family.py`.
- **Integrations touch only the accept step,** and unpatching restores the host exactly (I5).
- **Stage 0 only drops, and fails open.** A screen reads `PreScreenInput` alone, never rows, cache or ledger (I10);
  it returns PASS or DROP, never an accept signal (I12); every error, timeout, missing key or missing egress flag is
  PASS with a status (I13). With `--prescreen none` the gate is byte-identical to v0.2.0 (G0).
- **Egress is per invocation.** Stage 0b sends text only with `--allow-egress typesafe` (or `allow_egress=` in
  Python); never add an environment-variable opt-in. `TYPESAFE_API_KEY` is read from the environment and never
  written to `.ams-gate/`, a verdict, a ledger or a log.
- **Checks make no network calls after setup.** Jev answers replay from the store in `tests/fixtures/jev/` and `results/logs/AC/`.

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
