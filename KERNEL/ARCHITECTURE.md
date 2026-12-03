# Architecture

Method and formulas: `DESIGN.md` (sections cited as D2.5 etc.). This file: components, flow, decisions.

## Components

- `ams_gate/contracts.py` (lead): seam types. `ams_gate/cli.py` (lead): dispatch to `cli_<cmd>` in each module.
- `ams_gate/golden/` (lead): golden vectors, shipped in the wheel so `ams-gate selftest` runs anywhere.
- P1 `ams_gate/gate.py`, `ams_gate/stats/`: gate (D2), Kelley shrinkage (D2.6), G/D-study (D3).
- P2 `ams_gate/counterfactual/`: flip-one-fact, placebo, `discriminate` (D4); checkout reference domain.
- P3 `ams_gate/integrations/`, `ams_gate/install/`, `AGENTS.md`, `INSTALL.md`, `skills/ams_gate/`: hooks and installer (D5).
- P4 `bench/`, `results/`: STATEMENT.md and arms N0 K1 S1 CF1 R1 R2 H1 (D6).
- P5 `report/`, `README.md`, `docs/`, `site/`: rendered from `results/*.json` only (I6).

## Data flow

host loop -> candidate wins on selection data -> `gate(evaluate, cases, selection=...)` -> fresh disjoint pairs
(I1, I2) -> confidence sequence decides (I4) -> `Verdict` (I3) -> optional `discriminate(verdict, cf)` -> host keeps
child only on ACCEPT and stores the fresh `paired_gain` as its best.

bench arm -> `results/<ARM>.json` (schema in CONTRACTS.md) -> `report.render` -> README.md, docs/BENCHMARKS.md, site/writeup.md;
`report.figures` -> docs/assets/*.png.

## Decisions

- 2026-12-02 19:30 Shape A (the gate) per PROPOSAL 3.3; name `ams-gate`.
- 2026-12-02 19:30 Decide with an alpha-level bound, not "gain >= k SE": I4 needs a declared error rate. k = 1 fixed-n
  equals alpha 0.159 one-sided; R1 reports the AMS 1 SE criterion separately for comparison.
- 2026-12-02 19:30 Sequential bound = asymptotic CS (Waudby-Smith et al. 2024): always-valid under peeking, needs
  only a variance estimate; case-clustered SE so repeated cases across seeds stay honest.
- 2026-12-02 19:30 Shrinkage reports, never decides: keeps I4 a clean frequentist guarantee.
- 2026-12-02 19:30 Seeds nested in cases (p x (s:c)): an LLM seed label means nothing across cases.
- 2026-12-02 19:30 Golden vectors are exact constructions, no RNG: expected verdicts check by hand.
