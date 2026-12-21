# ams-gate

When a self-improving agent loop keeps an edit because its score went up, how often did the edit help? `ams-gate` is an
accept step that re-tests each edit on fresh cases and seeds the optimizer never saw. It keeps an edit only when the
gain replicates, and it shows the selected and fresh gains side by side.

Of 17 candidates GEPA accepted on BBH `dyck_languages`, run offline, the gate accepted 5 and
called 12 noise. Inside live GEPA loops the v0.2 gate kept fewer edits and met its cost bar, but its
held-out gain bar was missed, as the results below show.

## Why the best score misleads

A loop that keeps the best observed score selects on measurement error. The kept gain is biased upward, which is the
winner's curse, and the loop stores that inflated score as the bar for every later candidate.

The Agent Management Science post by Lattimer, Chong, Nandi, Li, Soylu, Yu, Sun, Manning, Karunakaran and Shi reports
that of 150 optimizer edits that beat their parent on τ²-Bench, 22% still led by one standard error on re-evaluation,
71% were noise and 7% were worse. Their logs are not public; that figure is quoted, not checked.

## How the gate decides

The gate re-scores parent and child on (case, seed) pairs disjoint from every selection run. Selection runs never
decide. They supply `selection_gain`, printed beside the fresh `paired_gain`, so the shrinkage is visible.

The paired gain carries a case-clustered standard error and an asymptotic confidence sequence (Waudby-Smith, Arbour,
Sinha, Kennedy and Ramdas). The gate looks after every batch of pairs and stops at the first decision:

- **ACCEPT** when the lower bound clears the minimum gain.
- **REJECT** when the upper bound falls below it.
- **NOISE** when the budget runs out.

A finite-sample betting bound for bounded scores (Waudby-Smith and Ramdas) is the specified alternative.

Kelley's formula shrinks the observed gain toward a prior estimated from the loop's own history, weighted by
reliability. The shrunk gain is reported; the bound alone decides. A G-study over a pilot (candidate, case and seed
components, after Brennan) sizes the confirmation run before it starts.

v0.2 makes the auto gate the default: an exact fixed-horizon test for binary scores, a betting e-process for bounded
ones, futility stops for null edits, and a parent-score cache.

## The flip probe

An edit also states its rule and the strongest rival rule that fits its evidence. The gate flips the one fact on which
the two disagree and asks an oracle which answer is right. It also flips a fact neither rule uses as a placebo.

An accepted edit whose probe fails, or whose placebo moves the output as much as the real flip, becomes UNDISCRIMINATED.

## What I ran

Each arm was pre-registered in `bench/STATEMENT.md` before it ran, and each results file records that file's hash.
Every number on this page is rendered from `results/*.json`. Intervals are Wilson 95% for rates and mean plus or minus
1.96 SE over runs for means.

| arm | tests | n | result | sub-checks | statement hash |
|---|---|---|---|---|---|
| N0 | null calibration | 40,000 | pass | 4 of 4 sub-checks passed | matches |
| K1 | known answer | 256,000 | fail | 37 of 38 sub-checks passed; failed: `plan` | matches |
| S1 | greedy optimizer simulation | 1000 | pass | 2 of 2 sub-checks passed | matches |
| CF1 | counterfactual discriminator | 120 | pass | none recorded | matches |
| R1 | AMS Finding 3 protocol, replicated | 17 | reported | none recorded | matches |
| R2 | GEPA naive versus GEPA gated | 6 | reported | none recorded | matches |
| H1 | Harness² demo with the gate | 1 | pass | none recorded | matches |
| N0v2 | null calibration, auto mode | 190,000 | pass | 19 of 19 sub-checks passed | matches |
| K1v2 | planner calibration and estimates | 4000 | pass | 45 of 45 sub-checks passed | matches |
| S1v2 | greedy optimizer simulation, auto mode | 1000 | fail | 7 of 8 sub-checks passed; failed: `continuous.S1-P2` | matches |
| G2 | G-study and D-study recovery | 1000 | pass | 41 of 41 sub-checks passed | matches |
| CF2 | counterfactual flip probe, second domain | 120 | pass | 3 of 3 sub-checks passed | matches |
| R2v2 | live loops, cost and held-out gain | 12 | fail | 1 of 2 sub-checks passed; failed: `R2-P2` | matches |
| H1v2 | Harness² demo on fixed tasks | 1 | pass | 2 of 2 sub-checks passed | matches |
| AC | agent-code loop, the Stage-0 corpus | 480 | reported | none recorded | matches |
| S0G1 | Stage-0 null calibration with screens | 510,129 | pass | 64 of 64 sub-checks passed | matches |
| S0G2 | Stage-0 known answer | 601 | fail | 4 of 5 sub-checks passed; failed: `recall_claims` | matches |
| S0G3 | Stage-0 rival and placebo | 601 | fail | 3 of 4 sub-checks passed; failed: `rival_recall_difference_positive` | matches |
| S0G4 | Stage-0 eval-call reduction | 601 | fail | 0 of 2 sub-checks passed; failed: `bootstrap_lower_ge_0.05`, `point_ge_0.15` | matches |
| S0G5 | Stage-0 end-to-end held-out gain | 9 | reported | 3 of 5 sub-checks passed; failed: `screen_dropped_an_edit`, `ship_decision_passed` | matches |
| S0G8 | Stage-0 audit and kill switch | 2000 | pass | 3 of 3 sub-checks passed | matches |

## False accepts under the null

Under the null, 10,000 gates per cell, in both modes and with normal and Bernoulli scores,
gave the false-accept rates below. N0 result: pass.

| metric | value | interval | n |
|---|---|---|---|
| `fixed.bernoulli.false_accept_rate` | 0.046 | [0.042, 0.050] | 10,000 |
| `fixed.normal.false_accept_rate` | 0.049 | [0.045, 0.053] | 10,000 |
| `sequential.bernoulli.false_accept_rate` | 0.013 | [0.011, 0.015] | 10,000 |
| `sequential.normal.false_accept_rate` | 0.010 | [0.008, 0.012] | 10,000 |

## The planner missed

With planted effects, `ams-gate plan` predicted a sequential stopping point of
166 pairs against an observed median of
110, a relative error of 50.9%. K1 result:
fail, 37 of 38 sub-checks passed; failed: `plan`.

## Against a naive greedy loop

In 1000 simulated greedy runs, the gate changed false keeps per run by
-4.93 [-5.06, -4.79] and final true score
by 0.063 [0.058, 0.068] relative to the
naive loop.

Against a naive loop with its minibatch enlarged to the same eval budget, the final true score
difference was -0.114
[-0.122, -0.106] and the false-keep difference
-9.94 [-10.22, -9.65].

## Catching wrong rules

On 120 rule edits written by Claude Haiku 5.5 for 40 checkout tasks, accepting every edit
that passed its visible examples let 74.2% [65.7%, 81.2%] through wrong. The flip probe cut that
to 33.3% [25.5%, 42.2%] and caught 55.1% [44.7%, 65.0%] of the wrong edits. The placebo
flip caught 6.7% [3.1%, 13.9%].

## Re-scoring what GEPA accepted

R1 re-scored every candidate GEPA accepted against its parent on held-out cases and fresh seed labels. It sorted each
into replicate, noise or worse by one case-clustered SE, the AMS criterion, on a different task and model.

Of 17 accepted naive candidates on BBH `dyck_languages`, 52.9% [31.0%, 73.8%] replicated,
35.3% [17.3%, 58.7%] were noise and 11.8% [3.3%, 34.3%] were worse. Run offline on the same candidates, the
gate accepted 5 and called 12 noise.

| metric | value | interval | n |
|---|---|---|---|
| `gate.ACCEPT` | 5 | none | 17 |
| `gate.NOISE` | 12 | none | 17 |
| `gate.REJECT` | 0 | none | 17 |
| `mean_gain` | 0.073 | [0.017, 0.129] | 17 |
| `share.noise` | 0.353 | [0.173, 0.587] | 17 |
| `share.replicate` | 0.529 | [0.310, 0.738] | 17 |
| `share.worse` | 0.118 | [0.033, 0.343] | 17 |

## The gate inside GEPA

R2 ran GEPA with its own acceptance and with `ams-gate` on its accept step, same task, splits and budget.
Over 3 runs per arm, the held-out gain over the seed instruction was
0.244 [0.192, 0.297] for naive GEPA and 0.252
[0.242, 0.263] with the gate, a difference inside the noise.

The gate kept
2.33 edits per run against 5.67 and spent 1353.3
executor calls per run to confirm them.

| metric | value | interval | n |
|---|---|---|---|
| `ams-gate.best_test_score` | 0.908 | [0.895, 0.920] | 3 |
| `ams-gate.edits_kept` | 2.33 | [1.03, 3.64] | 3 |
| `ams-gate.gate_calls` | 1353.3 | [1025.1, 1681.6] | 3 |
| `ams-gate.gate_pairs` | 676.7 | [512.6, 840.8] | 3 |
| `ams-gate.gepa_metric_calls` | 300 | [300, 300] | 3 |
| `ams-gate.heldout_gain` | 0.252 | [0.242, 0.263] | 3 |
| `naive.best_test_score` | 0.900 | [0.870, 0.930] | 3 |
| `naive.edits_kept` | 5.67 | [5.01, 6.32] | 3 |
| `naive.gate_calls` | 0 | [0, 0] | 3 |
| `naive.gate_pairs` | 0 | [0, 0] | 3 |
| `naive.gepa_metric_calls` | 318 | [305.8, 330.2] | 3 |
| `naive.heldout_gain` | 0.244 | [0.192, 0.297] | 3 |
| `seed_instruction.test_score` | 0.656 | [0.633, 0.678] | 3 |

The deterministic Harness² demo ran with the gate on its adopt step. Result: pass.

## v0.2 arms

v0.2 makes the auto gate the default. Pre-registered arms, each reported met or missed:

| arm | tests | result | sub-checks |
|---|---|---|---|
| N0v2 | null calibration, auto mode | pass | 19 of 19 sub-checks passed |
| K1v2 | planner calibration and estimates | pass | 45 of 45 sub-checks passed |
| S1v2 | greedy optimizer simulation, auto mode | fail | 7 of 8 sub-checks passed; failed: `continuous.S1-P2` |
| G2 | G-study and D-study recovery | pass | 41 of 41 sub-checks passed |
| CF2 | counterfactual flip probe, second domain | pass | 3 of 3 sub-checks passed |
| R2v2 | live GEPA loops, cost and held-out gain | fail | 1 of 2 sub-checks passed; failed: `R2-P2` |
| H1v2 | Harness² demo on fixed tasks | pass | 2 of 2 sub-checks passed |

## v0.2 inside live GEPA loops

R2v2 ran naive GEPA and GEPA with the v0.2 hook on Claude Haiku 5.5 and a local Llama-3.1-8B-Instruct (Q4_K_M), three
BBH tasks per model. The plan was three runs per arm. Even after the pre-registered cut order, the remaining runs did
not fit the deadline, so the run stopped with every cell at 1
run per arm. Each cut is logged in the results file.

On Haiku `dyck_languages` the v0.2 hook spent 795 gate calls per
run, against 1353.3 for the v0.1 gate in R2. Pooled over
6 paired cells, held-out gain with the hook minus naive was
0.108, one-sided interval [-0.031, +inf). The bar
required the lower end to clear a small negative margin, and it fell just short. R2v2 result: fail, 1 of 2 sub-checks passed; failed: `R2-P2`.

| metric | value | interval | n |
|---|---|---|---|
| `P2.heldout_gain_v02_minus_naive` | 0.108 | [-0.031, +inf) | 6 |
| `claude-haiku-5-5.boolean_expressions.naive.heldout_gain` | 0.352 | none | 1 |
| `claude-haiku-5-5.boolean_expressions.v0.2.heldout_gain` | 0.410 | none | 1 |
| `claude-haiku-5-5.causal_judgement.naive.heldout_gain` | 0.048 | none | 1 |
| `claude-haiku-5-5.causal_judgement.v0.2.heldout_gain` | 0.143 | none | 1 |
| `claude-haiku-5-5.dyck_languages.naive.heldout_gain` | 0.224 | none | 1 |
| `claude-haiku-5-5.dyck_languages.v0.2.heldout_gain` | 0.314 | none | 1 |
| `llama-3.1-8b-instruct-q4_k_m.boolean_expressions.naive.heldout_gain` | -0.505 | none | 1 |
| `llama-3.1-8b-instruct-q4_k_m.boolean_expressions.v0.2.heldout_gain` | 0 | none | 1 |
| `llama-3.1-8b-instruct-q4_k_m.causal_judgement.naive.heldout_gain` | 0.095 | none | 1 |
| `llama-3.1-8b-instruct-q4_k_m.causal_judgement.v0.2.heldout_gain` | 0 | none | 1 |
| `llama-3.1-8b-instruct-q4_k_m.formal_fallacies.naive.heldout_gain` | 0.005 | none | 1 |
| `llama-3.1-8b-instruct-q4_k_m.formal_fallacies.v0.2.heldout_gain` | 0 | none | 1 |

The Harness² demo reran on fixed tasks with the current hook. It used 59 evaluation calls per adoption attempt on average in the primary run.

## Limits

The sequential bound is asymptotic. Its error control rests on a central limit approximation and was checked by
simulation, not proved at small n.

A loop that gates every generation on the same confirmation pool reuses that pool, and repeated looks at one holdout
leak, as Dwork et al. and Blum and Hardt describe. Hu and Tang show inflation accumulating across generations on a reused
set. For new searches, use a shared `Family` to divide the error budget across attempts and reserve fresh cases.
A new seed on the same tasks only tests repeatability on those tasks.

The gate also spends evals a naive loop does not. Exact update audits (Chen and Li) reuse the parent's cached selection
outcomes and certify an upgrade with fewer fresh items, while `ams-gate` discards selection data.

The counterfactual probe needs an edit that states a rule and a rival, plus an oracle. A probe that cannot separate the
rules now downgrades an ACCEPT to UNDISCRIMINATED. R1 follows the AMS protocol on a different task and model.

## Use

```sh
uv tool install git+https://github.com/abhaymettu/ams-gate
ams-gate selftest
ams-gate run --eval-cmd 'python eval.py {candidate} {case} {seed}' --cases confirm.txt --parent v1 --child v2
```

The repository's `INSTALL.md` holds a prompt that installs the gate on a repo's accept step through Claude Code,
Codex, OpenCode or Cursor.
