# Contracts

One owner per seam (the Lead during the epic). Workers never edit hub files, contracts or the composition suite; they
ask for a change in their RESULT.md. Types: `ams_gate/contracts.py`. Method: `DESIGN.md`.

Composition suite: tests/composition

## Seams

- S1: seam types EvalRecord, Verdict, VarianceComponents, Plan, CounterfactualSpec, CounterfactualResult, InstallManifest | owner: lead | files: ams_gate/contracts.py
- S2: CLI dispatch, `ams-gate <cmd>` calls `cli_<cmd>(argv) -> int` in the module named in COMMANDS | owner: lead | files: ams_gate/cli.py
- S3: golden vectors | owner: lead | files: ams_gate/golden/null_edit.json, ams_gate/golden/plus3se_fixed.json, ams_gate/golden/plus4se_seq.json, ams_gate/golden/selection_only.json
- S4: gate, prior_from, plan | owner: P1 | files: ams_gate/gate.py, ams_gate/stats/
- S4b: betting bound (mode="betting", D2.5b) | owner: P6 | files: ams_gate/stats/betting.py, tests/test_betting.py, plus its `BOUNDS` entry in ams_gate/stats/bounds.py, the `bounds` kwarg plumbing in ams_gate/gate.py, and `max_cases` in ams_gate/stats/gstudy.py
- S5: counterfactual and placebo, checkout domain, CF1 runner | owner: P2 | files: ams_gate/counterfactual/, bench/cf1.py, results/CF1.json, results/logs/CF1/
- S6: host hooks, installer, H1 runner | owner: P3 | files: ams_gate/integrations/, ams_gate/install/, AGENTS.md, INSTALL.md, skills/ams_gate/SKILL.md, bench/h1.py, results/H1.json, results/logs/H1/, results/logs/install/
- S7: bench arms N0 K1 S1 R1 R2, shared bench helpers, results JSON | owner: P4 | files: bench/n0.py, bench/k1.py, bench/s1.py, bench/r1r2/, results/N0.json, results/K1.json, results/S1.json, results/R1.json, results/R2.json, results/logs/R1/, results/logs/R2/
- S8: report rendering | owner: P5 | files: report/, README.md, docs/, site/

## Hub files

- pyproject.toml | owner: lead
- Makefile | owner: lead
- .github/workflows/ci.yml | owner: lead
- DESIGN.md | owner: lead
- ams_gate/__init__.py | owner: lead
- tests/test_invariants.py | owner: lead
- scripts/make_golden.py | owner: lead
- bench/STATEMENT.md | owner: lead
- bench/common.py | owner: lead

## S4 API (P1)

```python
from ams_gate import gate, prior_from, plan   # exported by ams_gate/__init__.py (eager imports)

gate(evaluate=None, *, parent="parent", child="child", cases=None, seeds=None, records=None, selection=(),
     mode="sequential", alpha=0.05, min_gain=0.0, max_pairs=200, batch=10, min_pairs=20,
     prior=None, plan=None, bounds=None) -> Verdict
```

- Live mode: `evaluate(candidate: str, case: str, seed: int) -> float`, called parent then child per pair; `cases`
  required; `seeds` optional (default: consecutive ints above the largest selection seed, else from 0).
- Offline mode: `records` (EvalRecord list): split `selection` joins `selection`, split `confirm` is the fresh data in
  record order, other splits ignored. `evals == 0`.
- Raises `ValueError` on: both or neither of `evaluate`/`records`; a (case, seed) in selection and fresh data; caller
  `seeds` overlapping selection seeds; alpha outside (0, 0.5); min_pairs > max_pairs; fewer fresh pairs than
  min_pairs in offline mode; mode "betting" without `bounds`, a score outside `bounds`, a repeated case in offline
  data, or fewer cases than min_pairs in live mode.
- `prior=(mu0, tau2)`; `prior_from(gains, ses) -> (mu0, tau2)` per D2.6.
- `plan(records, *, min_effect, alpha=0.05, power=0.8, max_cases=None) -> Plan` per D3; raises on unbalanced or
  one-candidate data, or when no design under `max_cases` meets the target.
- CLI `ams-gate run`: `--records F.jsonl` or `--eval-cmd 'CMD {candidate} {case} {seed}'` (stdout last line = score)
  with `--cases F` (one case per line); `--parent --child --selection F.jsonl --mode --alpha --min-gain
  --max-pairs --batch --min-pairs --bounds LO,HI --timeout S` (`--timeout` defaults to 600 seconds per live eval call,
  finite positive seconds, exit 2 if invalid; a timed-out call counts as a failed eval); prints `Verdict.to_json()`
  (standard JSON: an unbounded `ci_low`/`ci_high` is null); exit codes in `ams_gate/cli.py` RUN_EXIT.
- CLI `ams-gate plan --pilot F.jsonl --min-effect X [--alpha --power --max-cases N]`: prints Plan JSON.

## S5 API (P2)

- `flip_test(spec: CounterfactualSpec, agent: Callable[[dict], Any], oracle: Callable[[dict], Any] | None = None,
  rule_fn=None, rival_fn=None) -> CounterfactualResult`; oracle falls back to `spec.oracle_cmd` (case JSON on stdin).
- `discriminate(verdict: Verdict, cf: CounterfactualResult | list[CounterfactualResult]) -> Verdict` per D4.3:
  returns a non-ACCEPT verdict unchanged; ACCEPT becomes UNDISCRIMINATED with `no_discriminating_probe` when no
  probe discriminates (fail closed), else with `flip_failed` when any probe that discriminates fails its flip, else
  with `placebo_matched` when any discriminating probe has `placebo_passed` True; every numeric field is kept.
- `placebo_gate(evaluate_edit, evaluate_placebo, **gate_kwargs) -> Verdict`: the gate with child = edit, parent =
  placebo.

## S6 API (P3)

- `ams_gate.integrations.<host>` for host in gepa, harness2: `UPSTREAM_MODULES: list[str]`, `ACCEPT_STEP: str`
  (`"<module>.<attr>"` or `"<module>.<Class>.<method>"`, the one key I5 allows to change), `patch(**gate_kwargs)`,
  `unpatch()`, both idempotent.
- `ams_gate.integrations.hillclimb.confirm_win(evaluate, cases, selection, **gate_kwargs) -> Verdict`.
- `ams_gate.install`: `cli_doctor`, `cli_init`, `cli_verify`, `cli_selftest`, `cli_uninstall`; manifest at
  `<root>/.ams-gate/manifest.json` as `InstallManifest.to_dict()`; backups under `<root>/.ams-gate/backup/<ts>/`.
- `cli_selftest([])` exits 0 only when every golden vector's verdict is in its `expect` list.

## S7 results JSON (P4 writes, P5 reads)

`results/<ARM>.json`, one per arm (N0, K1, S1, CF1, R1, R2, H1), each written through
`bench.common.write_result(arm, ...)` (lead hub; `wilson`, `rate_metric`, `metric` helpers there too):

```json
{"arm": "N0", "statement_sha256": "<sha256 of bench/STATEMENT.md>", "git_commit": "<sha>",
 "command": "<exact command>", "config": {}, "seeds": [], "n": 0,
 "metrics": {"<name>": {"value": 0.0, "ci_low": null, "ci_high": null, "n": 0}},
 "pass_bar": "<text from STATEMENT.md>", "passed": true, "logs": "results/logs/N0/ or null"}
```

A metric with no interval carries nulls. `passed` is null for arms reported whatever the sign (R1, R2).

## S8 report (P5)

`python -m report.render` writes README.md, docs/BENCHMARKS.md and site/writeup.md from `report/templates/*.md` and
`results/*.json`; `--check` exits 1 when any of them differs from a fresh render or a template holds a numeral outside
`report/allowed_numerals.txt` (versions, years, citation numbers, each with a reason).
`python -m report.figures` draws the README figures in `docs/assets/` from `results/*.json` and stamps each PNG
with the sha256 of its source; `--check` exits 1 when a PNG is missing or its stamp differs from a fresh build.

## Golden vectors (S3)

| file | data | config | expect |
|---|---|---|---|
| null_edit | 200 confirm pairs, d alternates +0.2, -0.2 | sequential, max 200 | REJECT or NOISE |
| plus3se_fixed | 100 pairs, d = 0.03 +- 0.1, se 0.01 | fixed, max 100 | ACCEPT, gain 0.03, se 0.01 |
| plus4se_seq | 100 pairs, d = 0.04 +- 0.1 | sequential, max 100 | ACCEPT |
| selection_only | 30 selection pairs d = +0.5 seed 0; 200 confirm pairs d = +-0.1 seed 1000 | sequential, min_gain 0.05 | REJECT, selection_gain 0.5 |
