# Invariants

One list item per invariant, each naming the test that enforces it.

- I1: no verdict uses a selection-run (seed, case); a (case, seed) in both splits raises | test: tests/test_invariants.py::test_i1_selection_never_decides
- I2: fresh confirmation seeds are disjoint from selection seeds (live mode; offline mode per (case, seed)) and recorded in the verdict | test: tests/test_invariants.py::test_i2_fresh_seeds_disjoint_and_recorded
- I3: every verdict carries n, paired_gain, se, reliability, shrunk_gain (Kelley), stop_reason and verdict in ACCEPT, REJECT, NOISE, UNDISCRIMINATED (v0.2 auto adds FUTILE and ERROR) | test: tests/test_invariants.py::test_i3_verdict_carries_every_field, tests/test_invariants.py::test_golden_vectors
- I4: null false-accept rate stays within declared alpha (Monte Carlo, sequential and fixed, normal and Bernoulli; betting on bounded scores) | test: tests/test_invariants.py::test_i4_null_false_accept_within_alpha, tests/test_invariants.py::test_i4_betting_null_false_accept_within_alpha
- I5: host integrations (gepa, harness2) change only the host's accept step, and unpatch restores it | test: tests/test_invariants.py::test_i5_integrations_change_only_accept_step
- I6: every number in README.md, docs/BENCHMARKS.md, site/writeup.md and the docs/assets/ figures renders from pinned results/*.json, byte for byte | test: tests/test_invariants.py::test_i6_readme_numbers_from_results, tests/test_invariants.py::test_i6_figures_from_results
- I7: a cached parent score enters a gate only when its (case, seed) is in no selection record of parent or child, its seed label belongs to the parent's own stream, its eval_config_sha matches, and it was drawn by the stream RNG; the cache runs only on the EXACT route in hooked loops with bit-only feedback and rotates on ACCEPT (DESIGN-V02 6) | test: tests/test_auto_engine.py (c120 to c122 tests), tests/test_fix_round2.py
- I8: every v0.2 and v0.3 results file records code_tree, statement_sha256 and dirty false (frozen v0.1 results files predate code_tree and record statement_sha256 of bench/STATEMENT-v0.1.md); make verify fails when a simulation arm's code_tree differs from the current tree, and live arms replay from logs with 0 changed verdicts (DESIGN-V02 13) | test: tests/test_parity.py
- I9: an auto gate's horizon is fixed before its first confirm row, from data disjoint from the rows it uses (cached parent rows included), and never extended within the gate (DESIGN-V02 3, 7.4) | test: tests/test_auto_engine.py (c101, c124, c127 tests)
