# Pre-registration: ams-gate v0.2.0 evidence arms

The build lane copies this file to `bench/STATEMENT.md` (replacing v0.1.0's, which stays in git history and is
hashed into the v0.1.0 results) **before any v0.2.0 arm runs**. Every `results/<ARM>.json` records
`statement_sha256`, `code_tree` (the tree hashes of `ams_gate/` and `bench/`) and `dirty: false`. A pass bar is never
edited after an arm starts. An edit to this file changes the hash, and every arm reruns. A missed bar is reported as
missed. Method references are to `DESIGN-V02.md` (sections given as SPEC n).

## Common

- Gate defaults unless an arm says otherwise: `mode="auto"`, `alpha = 0.05`, `alpha_f = 0.20`, `min_gain = 0`,
  `power = 0.8`, `max_pairs = 200`, a look after every completed pair, the parent cache on.
- Intervals: Wilson 95% for proportions; mean +- 1.96 SE over independent runs for means; exact McNemar for paired
  binary outcomes; percentile bootstrap over runs (10,000 resamples, seed 7) for ratios. Monte Carlo SE of a rate a
  over N draws: `sqrt(a (1 - a) / N)`.
- Simulation RNG: numpy `default_rng([arm_seed, cell_index, gate_index])`. Arm seeds: N0-v2 301, K1-v2 302, S1-v2 303,
  G2 304, planner predictions 305. A pilot's seeds are never reused.
- Parity (SPEC 13): simulation arms rerun in full on the exit tree. Live arms pass a same-code replay from their logs
  with 0 changed verdicts and 0 undetermined.
- LLM executor: as v0.1.0 (`claude -p --model claude-haiku-5-5 --output-format json --max-turns 1 --tools ""
  --setting-sources ""`, up to 8 calls in flight, empty cwd). Local model: the first of Qwen3-8B-Instruct Q4_K_M or
  Llama-3.1-8B-Instruct Q4_K_M present on the Mac M4 Pro, served by `llama-server` under
  `heavy-slot run --model -- ...` (one at a time, never detached, `--cache-ram 0`), temperature 0.7, sha256 of the
  GGUF recorded. A "seed" is a replicate label and is passed as the server's sampling seed.
- Quota and time floors: before CF2 and R2-v2 the runner reads `~/.local/state/quota-watch/latest.txt`. If either
  Claude account shows under 15% of its week left, or if R2-v2 projects to finish past its deadline (set by the
  build lane in `results/floors.jsonl` before launch), cuts apply in this order: (1) Haiku cells other than
  `dyck_languages` drop to 2 runs per arm; (2) the third Haiku task is dropped; (3) local-model cells drop to 2 runs
  per arm. The Haiku x `dyck_languages` cell never runs fewer than 3 runs per arm. The results file states the n it
  got.

Bounded non-binary scores route to BET-FIXED (SPEC 4.5). This was decided before any arm, after the referee measured
T at 0.0660 on U3.

## N0-v2: null calibration

10,000 gates per cell, rows iid (SPEC 4.2), `max_pairs = 200`, `min_effect` fixed per cell at the planner's MDE for
that cell's law (computed once from the known law and recorded), so cells do not depend on cold starts. One extra
cell (B1-cold) runs zero-config with a cold start (SPEC 7.4).

| Cell | Law under the null (Delta = 0) | Route | Guarantee |
|---|---|---|---|
| B1 | parent, child iid Bernoulli(0.5) | EXACT | finite |
| B1-cold | B1, zero-config cold start | EXACT | finite |
| B2 | sparse discordance: parent Bernoulli(0.9); child = parent w.p. 0.97, else 1 - parent | EXACT | finite |
| B3 | discordance d = 0.40, repair share 1/2 (Chen and Li's witness rate) | EXACT | finite |
| U1 | parent, child iid Beta(0.5, 3), bounds (0, 1) | BET-FIXED | finite |
| U2 | child Beta(0.5, 3), parent constant 1/7 (right-skewed d) | BET-FIXED | finite |
| U3 | parent Beta(0.5, 3), child constant 1/7 (left-skewed d) | BET-FIXED | finite |
| F1 | finite confirm pool M = 70, n = 70, deterministic cases, parent and child Bernoulli(0.5) per case | EXACT | finite |
| K5 | bounded, 40 cases x 5 seeds, case-level difference fixed per case, null at the futility side: Delta = min_effect | BET-FIXED futility | finite |
| L1 | cache on: 10 null siblings per parent stream, gated until the first ACCEPT, bit-only feedback (n = 70, EXACT) | EXACT + cache | tested |
| L2 | cache on: GEPA-like pool of 4 parents; next parent uniform among pool members; rotation on ACCEPT | EXACT + cache | tested |
| L3 | L1 with a case-heterogeneous law: per-case P and C correctness rates in {0.15, 0.85} | EXACT + cache | tested |
| C1 | parent = u_c + e1, child = u_c + e2, iid N(0, 1) (v0.1.0 N0 normal) | T | asymptotic |
| C2 | d = t(3) / sqrt(3) | T | asymptotic |
| C3 | d = L - e^{1/2}, L lognormal(0, 1) (right skew) | T | asymptotic |
| C4 | d = e^{1/2} - L (left skew) | T | asymptotic |

Metrics per cell: false-ACCEPT rate, REJECT, FUTILE and NOISE rates, mean pairs, mean calls.

Pass:

- B1, B1-cold, B2, B3, F1, U1, U2, U3, C1, C2: false-ACCEPT `<= 0.05436`.
- K5: false-FUTILE `<= 0.208`.
- L1, L2, L3: false ACCEPTs over gated null siblings, divided by gated null siblings, `<= 0.05436`, and
  `Pr(A_j | gated)` for j >= 2 `<= 0.05436`. This is the tested part of SPEC 6.
- C3, C4: reported whatever they show. Each measured rate is printed in the T route's contract warning (SPEC 5.2) by
  the renderer. The referee measured C4 at 0.0947 with the design-time T.
- Reported, no bar: the referee's out-of-contract policy (retry siblings only after a near-miss `paired_gain`), so the
  contract's boundary is on record.

**False-futility sub-arm.** Cells B1 and C1 shifted to `Delta = min_effect`, 10,000 gates each. Pass: FUTILE rate
`<= 0.20 + 2 sqrt(0.2 x 0.8 / 10000) = 0.208` (finite for B1, asymptotic for C1). B1-cold's FUTILE rate at
`Delta = mde` is reported.

## K1-v2: planner calibration and estimates

The v0.1.0 miss (166 predicted vs a median of 110 for ACCEPTed sequential gates) came from comparing a mean-path
crossing time with a first-passage median conditioned on ACCEPT (SPEC 7.1). K1-v2 tests the replacement predictor on
distributions, not on a grid-jumpy median.

**K1-v2a, predictor exactness (known law).** Laws: binary three-point law with d = 0.5, and normal paired differences
with sd 1. `Delta` in {0, 0.5, 1, 1.5} x MDE at n = 200. 4,000 gates per cell (empirical, seed 302); `predict` with
R = 2,000 (seed 305). Pass in every cell:

- `|P_pred(ACCEPT) - P_emp(ACCEPT)| <= 3 sqrt(p (1 - p) (1/4000 + 1/2000)) + 0.01`, with p the empirical rate;
- `|E_pred[pairs] - E_emp[pairs]| <= 3 (combined MC SE) + 0.02 E_emp[pairs]`;
- `sup_t |CDF_pred(pairs <= t) - CDF_emp(pairs <= t)| <= 0.05`;
- `|P_pred(FUTILE) - P_emp(FUTILE)| <= 3 sqrt(p (1 - p) (1/4000 + 1/2000)) + 0.01`.

**K1-v2b, end to end from a pilot.** v0.1.0's pilot design (5 candidates, 40 cases, 2 seeds; components
`p 0.02, c 0.5, s:c 0.05, pc 0.1, ps:c,e 0.4`), 200 independent pilots, `min_effect` = the effect equal to 3
fixed-n SEs at n = 200 (as v0.1.0). For each pilot: plan, predict, then 1,000 gates at `Delta = min_effect` on the
true law. Pass: the median over pilots of `|P_pred(ACCEPT) - P_emp(ACCEPT)| <= 0.06`; the median of
`|E_pred[pairs] / E_emp[pairs] - 1| <= 0.10`; the mean achieved power `>= 0.74`.

**K1-v2c, `stored_gain`.** Among ACCEPTs in the K1-v2a cells with `Delta` in {1, 1.5} x MDE (both routes): pass when
`P(stored_gain >= Delta | ACCEPT)` lies in `[0.45, 0.55]` widened by 3 MC SE. Reported beside it: the same share
and the mean bias for the raw `paired_gain`.

**K1-v2d, exact power.** EXACT without futility, n in {50, 100, 200}, `Delta` in {0.5, 1, 1.5} x MDE, d = 0.5,
4,000 gates per cell. Pass: `|pi_n (Chen and Li eq. 8) - empirical| <= 3 MC SE + 0.005`.

**K1-v2e, documentation row.** v0.1.0's statistic (median stopping pairs among ACCEPTs at k = 3, sigma = 1) next to
the v0.2.0 predictor's conditional median for the same procedure. Reported, no bar.

## S1-v2: greedy optimizer simulation

Two scoring laws, each 1,000 independent runs x 200 proposed edits. Each edit is a child of the current incumbent.
True effects: 0 w.p. 0.85; Uniform(0.01, 0.06) w.p. 0.10; Uniform(-0.06, -0.01) w.p. 0.05 (continuous, as v0.1.0).
Binary uses the same mixture scaled by 4/3 (Uniform(0.0133, 0.08) and Uniform(-0.08, -0.0133)).

- Continuous: per-pair paired difference sd 0.25 (v0.1.0 S1 law).
- Binary: incumbent accuracy starts at 0.60. On row (case u, seed), with u ~ U(0, 1), the parent is correct iff
  `u < p_P`, and the child is correct iff `u' < p_C`, where `p_C = min(0.99, max(0.01, p_P + effect))` and
  `u' = u` w.p. 0.7, else a fresh U(0, 1). A kept edit's true effect is `p_C - p_P` after clamping. Confirm pool:
  500 distinct cases per incumbent stream.

Arms (same proposals and seeds within a run):

- `naive`: a selection minibatch of 20 train rows; keep when the minibatch mean beats the stored incumbent score;
  store the selection mean (v0.1.0).
- `v0.1`: the v0.1.0 gate (sequential defaults, `max_pairs = 200`) on selection winners; store incumbent + paired_gain.
- `v0.2`: the v0.2.0 gate, zero-config (history planner, MDE futility, cache on) on selection winners; store
  incumbent + `stored_gain`.
- `v0.2-nocache`: `v0.2` with the cache off.
- `naive_matched`: `naive` with the minibatch raised so its mean total calls per run equal `v0.2`'s, the size fixed
  from a 50-run pilot (pilot seeds not reused).

Metrics per arm (mean over runs, 95% CI): false keeps (kept edits with true effect <= 0), final true score (sum of
the true effects of kept edits), bar inflation (stored minus true incumbent score at the end), selection calls, gate
pairs, gate calls (a cached parent score costs 0 calls), total calls.

Pass, separately for each scoring law:

- S1-P1 `v0.2` vs `naive`, paired by run seed: fewer false keeps and higher final true score, each 95% CI of the
  mean paired difference excluding 0.
- S1-P2 `v0.2` vs `v0.1`: the ratio of mean gate calls **per gate** has an upper 95% bootstrap bound `<= 0.60`.
  (Total gate calls are reported, not barred: v0.2 recovers power and its unbiased stored score admits more
  candidates to the gate, so total calls can rise while calls per decision fall. The referee measured a per-gate
  ratio of 0.347 and a total ratio of 1.085.)
- S1-P3 `v0.2` vs `v0.1`: the lower 95% bound of the mean paired difference in final true score
  `>= -0.10 x` the `v0.1` mean final true score (non-inferiority).
- S1-P4 `v0.2` calibration: false ACCEPTs among gated null edits (true effect exactly 0), pooled over runs,
  `<= 0.05 + 2 MC SE`. (v0.1.0's null rate is 0.010, so a per-run comparison against v0.1 would penalize v0.2 for
  spending its nominal alpha. The difference is reported.)

Reported whatever the sign: total gate calls, calls per unit of final true score, `v0.2` vs `v0.2-nocache` (the
cache's share of the savings), `v0.2` vs `naive_matched`, and bar inflation for every arm.

## G2: G-study and D-study recovery

Known variance components, balanced pilots. 1,000 replicate pilots per design (seed 304).

| Design | Facets | Truth |
|---|---|---|
| D1 | `p x (s:c)`, 5 candidates, 40 cases, 2 seeds | v0.1.0 K1 pilot components |
| D2 | `p x j x (s:c)`, 5 candidates, 3 judges, 30 cases, 2 seeds | p 0.02, j 0.05, c 0.4, s:c 0.05, pj 0.01, pc 0.08, jc 0.03, ps:c 0.1, pjc 0.02, pjs:c,e 0.3 |
| D3 | strata h = 1..4, `p x (s:c)` within each, 5 candidates, 30 cases per stratum, 2 seeds | as D1, except pc,h in {0.02, 0.05, 0.10, 0.40} |

Pass:

- G2-P1: every component's raw (unclipped) estimate has mean within 3 MC SE of the truth (D1, D2, D3 per stratum).
- G2-P2: for D3 with equal stratum weights and target SE 0.03: allocate from each pilot, then simulate 2,000 fresh
  D-study gains at the allocated sizes. The median over pilots of `realized SE / target` lies in [0.90, 1.10].
- G2-P3: for D3, the allocated cost is `<=` the cost of proportional allocation at equal achieved SE in `>= 95%` of
  pilots, with a strictly lower median.
- G2-P4: held-out flag (SPEC 10.5), D1 law with the plan set to the true components (no pilot noise), gates run to
  n = 200 without futility, 1,000 windows of 10 gates. With the true components, the flag fires in `<= 5%` of
  windows. With true `pc` and `ps:c,e` both 2.0x the plan's (SE ratio 1.414), it fires in `>= 90%`. The 1.5x shift
  is reported (SE ratio 1.225, just above the 1.2 flag; the referee computed 0.84 at n = 200).

## CF2: counterfactual flip probe

- CF2a, parity: v0.1.0 CF1's 120 logged edits, replayed through the v0.2.0 verdict pipeline (SPEC 11.4), give the
  same per-edit naive, flip and placebo outcomes: 120 of 120.
- CF2b, second domain: a seeded shipping-fee generator, task seeds 100 to 139. Six facts: `express`, `weight_over`,
  `remote`, `member`, `fragile`, `bulk`. The hidden rule is a conjunction or disjunction of two facts. 8 visible
  orders are chosen so that at least one rival rule fits every visible order. The proposer is Haiku 5.5, as CF1, with
  3 seeds per task: 120 edits. The hidden test covers all 64 fact combinations. Arms `naive`, `flip` and
  `placebo_flip` follow CF1's definitions. Pass: `flip` undetected-wrong below `naive` (exact McNemar p < 0.05 on the
  120 paired outcomes), and the `placebo_flip` reduction smaller than the `flip` reduction.

## R2-v2: live loops, cost and held-out gain

**R2-v2a, replay of v0.1.0 R2 logs (no new calls; reported whatever it shows).** For each of the 31 logged gates
(`results/logs/R2/confirm.jsonl`, `gate_verdicts.jsonl`), in run order: run v0.2.0 auto (EXACT, horizon 70 =
v0.1.0's `max_pairs`, zero-config MDE from the run's earlier gates, cold for the first) over the logged rows in logged
order. Report: the verdict cross-table v0.1.0 vs v0.2.0, the pairs used, and virtual parent-cache savings (a parent
call counts as cached when the same parent was scored on the same case in an earlier gate of the run; an upper
bound, since v0.1.0 drew fresh seed labels per gate). Gates whose logged stream ends before v0.2.0 decides are
counted as undetermined, never imputed.

**R2-v2b, live.**

- Cells: models {Haiku 5.5; the local 8B model} x the first 3 BBH tasks, in the order below, whose 30-example
  pilot accuracy (seed label 0) lies in [0.30, 0.70] for that model. Order: R1's six (`logical_deduction_seven_objects`,
  `tracking_shuffled_objects_seven_objects`, `temporal_sequences`, `date_understanding`, `word_sorting`,
  `dyck_languages`), then the other 21 BBH tasks alphabetically: `boolean_expressions`, `causal_judgement`,
  `disambiguation_qa`, `formal_fallacies`, `geometric_shapes`, `hyperbaton`, `logical_deduction_five_objects`,
  `logical_deduction_three_objects`, `movie_recommendation`, `multistep_arithmetic_two`, `navigate`,
  `object_counting`, `penguins_in_a_table`, `reasoning_about_colored_objects`, `ruin_names`,
  `salient_translation_error_detection`, `snarks`, `sports_understanding`, `tracking_shuffled_objects_five_objects`,
  `tracking_shuffled_objects_three_objects`, `web_of_lies`. Haiku reuses v0.1.0's pilots for R1's six
  (`results/logs/R1/pilot.jsonl`: only `dyck_languages`, 0.567, qualifies; the other five scored 0.0 to 0.067), then
  pilots onward. If fewer than 3 tasks qualify across all 27, the cell count is what qualifies, stated.
- Splits and optimizer: as R1 (train 50, val 30, confirm 70, test 70; shuffle seed 20261202), GEPA 0.1.4,
  `max_metric_calls = 300`, `use_merge = False`, run seeds 1, 2, 3.
- Arms: `naive` (GEPA's default acceptance) and `v0.2` (GEPA's acceptance replaced by the v0.2.0 hook on the confirm
  split, zero-config, `max_pairs = 70`, cache on).
- Metrics per arm and cell: held-out gain (the best candidate minus the seed instruction on 70 test cases x 3 seed
  labels), edits kept, GEPA metric calls, gate calls, cached parent calls, the verdict mix; and for kept edits, the
  R1-style replicate / noise / worse classification on the 70 test cases x 3 fresh seed labels (by the case-clustered
  SE: replicate `>= +1 SE`, worse `<= -1 SE`).

Pass:

- R2-P1: in the Haiku x `dyck_languages` cell, the mean gate calls per run of `v0.2` `<= 0.60 x 1,353.3 = 812`
  (v0.1.0 R2's measured `ams-gate.gate_calls`).
- R2-P2: pooled over cells, paired by (cell, run seed), held-out gain `v0.2 - naive` has a one-sided 95% lower bound
  `> -0.03` (non-inferiority).

Reported whatever the sign: per-cell gains with CIs, edits kept, the replicate share among kept edits per arm (Wilson
CIs), and the cache's share of gate calls.

Compute estimate (not a bar): Haiku, 3 cells x 3 runs x (naive about 720 + v0.2 about 1,100 calls) is about 16,400
calls. At v0.1.0's measured 45 to 52 calls per minute that is about 5.5 h. The local cells have the same call count,
and their throughput is measured in the smoke and recorded.

## H1: Harness² demo

Rerun v0.1.0 H1 on the exit tree with the v0.2.0 hook. Pass: the demo's own checks pass with the hook installed, and
the verdicts are logged in `results/H1.json`.

## Not run in v0.2.0 (intentional)

- R1 (v0.1.0 replication of AMS Finding 3) stands as published. R2-v2b's replicate classification of kept edits is
  its v0.2.0 counterpart.
- No AMS log check: their Finding 3 logs are still not public.
- No early-ACCEPT, group-sequential or selection-panel-reuse arm (SPEC 14).
