# Invariants

One list item per invariant, each naming the test that enforces it.

- I1: no verdict uses a selection-run (seed, case); a (case, seed) in both splits raises | test: tests/test_invariants.py::test_i1_selection_never_decides
- I2: fresh confirmation seeds are disjoint from selection seeds (live mode; offline mode per (case, seed)) and recorded in the verdict | test: tests/test_invariants.py::test_i2_fresh_seeds_disjoint_and_recorded
- I3: every verdict carries n, paired_gain, se, reliability, shrunk_gain (Kelley), stop_reason and verdict in ACCEPT, REJECT, NOISE, UNDISCRIMINATED | test: tests/test_invariants.py::test_i3_verdict_carries_every_field, tests/test_invariants.py::test_golden_vectors
- I4: null false-accept rate stays within declared alpha (Monte Carlo, sequential and fixed, normal and Bernoulli; betting on bounded scores) | test: tests/test_invariants.py::test_i4_null_false_accept_within_alpha, tests/test_invariants.py::test_i4_betting_null_false_accept_within_alpha
- I5: host integrations (gepa, harness2) change only the host's accept step, and unpatch restores it | test: tests/test_invariants.py::test_i5_integrations_change_only_accept_step
- I6: every number in README.md, docs/BENCHMARKS.md, site/writeup.md and the docs/assets/ figures renders from pinned results/*.json, byte for byte | test: tests/test_invariants.py::test_i6_readme_numbers_from_results, tests/test_invariants.py::test_i6_figures_from_results
