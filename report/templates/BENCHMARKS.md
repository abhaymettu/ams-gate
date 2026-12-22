# ams-gate benchmarks

The full method, every pre-registered arm with every metric, the limits and the references. The
[README](../README.md) carries the headline results; this page carries the rest.

## Method

- **Fresh disjoint pairs.** Parent and child are re-scored on (case, seed) pairs disjoint from every selection run.
  Selection runs never decide; they report `selection_gain` beside the fresh `paired_gain`, so the shrinkage shows.
- **Always-valid sequential bound.** The paired gain carries a case-clustered SE and an asymptotic confidence
  sequence (Waudby-Smith, Arbour, Sinha, Kennedy and Ramdas). The gate looks after every batch and stops at the first
  decision: ACCEPT when the lower bound clears `min_gain`, REJECT when the upper bound falls below it, NOISE when the
  budget runs out. Looking after every batch keeps the error rate at `alpha`, asymptotically. Fixed mode spends the budget and applies one Student-t
  bound. A finite-sample betting bound for bounded scores (Waudby-Smith and Ramdas) is specified in `DESIGN.md`.
- **Kelley shrinkage.** `reliability = tau2 / (tau2 + se²)` and `shrunk_gain = mu0 + reliability (paired_gain - mu0)`,
  with the prior `(mu0, tau2)` estimated from the loop's own history of gains. Shrinkage is reported and never
  decides; the bound alone decides.
- **G-study and D-study.** `ams-gate plan` decomposes a pilot into candidate, case and seed variance components
  (design `p x (s:c)`, Brennan) and returns the cases and seeds that reach a target power at a minimum effect. In
  v0.2 the horizon is checked by simulating the gate itself (K1-v2); v0.1.0 also printed a predicted sequential
  stopping point, which v0.2 removed.
- **Counterfactual and placebo.** An edit states its rule and the strongest rival rule that fits its evidence. The
  flip-one-fact probe changes the one fact on which the two disagree and asks an oracle which answer is right. A
  placebo flip changes a fact neither rule uses. An ACCEPT whose probe fails, or whose placebo moves the output as
  much as the real flip, becomes UNDISCRIMINATED.

Every verdict carries `verdict`, `n`, `paired_gain`, `se`, `ci_low`, `ci_high`, `reliability`, `shrunk_gain`,
`stop_reason`, `fresh_seeds` and `selection_gain`. Python 3.10+, numpy only unless you opt into Stage 0, MIT.

## Evidence

The v0.1 arms ran under `bench/STATEMENT-v0.1.md`, v0.2 under `bench/STATEMENT.md` and v0.3 under
`bench/STATEMENT-V03.md`; each results file records its plan's sha256, and a bar that was missed is reported as missed. Every number below is rendered from `results/*.json` by
`python -m report.render`. Recorded commands start with `heavy-slot run`, a job queue on the author's machine; leave it
off and run the rest. The strings stay as recorded, because each results file carries the git tree hash of `bench/`. Intervals are Wilson 95% for rates and mean plus or minus 1.96 SE over runs for means.

{{summary}}

### N0: null calibration

{{#arm N0}}
{{N0@config.gates_per_cell}} null gates per cell, {{N0@config.cases}} cases, both modes, normal and Bernoulli
scores. Bar: {{N0@pass_bar}}. Result: {{N0@status}}.

{{table:N0:*.false_accept_rate}}

<details><summary>All N0 metrics</summary>

{{table:N0}}

</details>
{{/arm}}

### K1: known answer

{{#arm K1}}
Planted effects of k fixed-n standard errors at n = {{K1@config.n}}, {{K1@config.gates_per_cell}} gates per cell.
Bar: {{K1@pass_bar}}. Result: {{K1@status}}, {{K1@checks}}.

v0.1.0's plan check compared `ams-gate plan`'s predicted sequential stopping point with the empirical median
stopping point of accepted gates (K1-v2 replaces it): predicted {{K1:plan.predicted_sequential_pairs}} pairs, observed
{{K1:plan.empirical_median_accept_pairs}}, relative error {{K1:plan.relative_error|pct}}.

{{table:K1:sequential.k3.*,sequential.k4.*}}

<details><summary>All K1 metrics</summary>

{{table:K1}}

</details>
{{/arm}}

### S1: greedy optimizer simulation

{{#arm S1}}
{{S1@config.runs}} runs of {{S1@config.edits}} proposed edits each; most edits do nothing, a few help, a few hurt.
`naive` keeps a child whose minibatch mean beats the stored score and stores that selection mean. `ams-gate` gates
each selection win on fresh pairs. `naive_matched` is `naive` with its minibatch enlarged to spend the same evals as
`ams-gate`. Bar: {{S1@pass_bar}}. Result: {{S1@status}}.

Against `naive`, `ams-gate` changed false keeps per run by {{S1:diff.ams-gate_minus_naive.false_keeps}}
{{S1:diff.ams-gate_minus_naive.false_keeps|ci}} and final true score by {{S1:diff.ams-gate_minus_naive.final_true}}
{{S1:diff.ams-gate_minus_naive.final_true|ci}}, at {{S1:diff.ams-gate_minus_naive.evals}} more evals per run.

{{table:S1:naive.*,ams-gate.*,naive_matched.*}}

<details><summary>All S1 metrics</summary>

{{table:S1}}

</details>
{{/arm}}

### CF1: counterfactual discriminator

{{#arm CF1}}
{{CF1@n}} rule edits written by Claude Haiku 5.5 for {{CF1@config.tasks}} checkout tasks, each with a hidden
discount rule and visible examples that a rival rule also fits. An edit is wrong when it disagrees with the hidden
rule on any fact combination. Bar: {{CF1@pass_bar}}. Result: {{CF1@status}}.

Accepting every edit that passes its visible examples let {{CF1:undetected_wrong_naive|pctci}} of edits through
wrong. Adding the flip probe cut that to {{CF1:undetected_wrong_flip|pctci}} and caught
{{CF1:detection_flip|pctci}} of the wrong edits (exact McNemar p = {{CF1:mcnemar_p_flip_vs_naive}}). The placebo
flip caught {{CF1:detection_placebo_flip|pctci}}.

{{table:CF1}}
{{/arm}}

### R1: AMS Finding 3 protocol, replicated

{{#arm R1}}
Every candidate GEPA accepted, re-scored against its parent on held-out cases and fresh seed labels, then sorted
into replicate, noise and worse by one case-clustered SE, the AMS criterion. This is our replication of their
protocol on a different task and model. AMS published 22% still led by one standard error on re-evaluation; their
logs are not public, so that figure is quoted, not checked. Bar: {{R1@pass_bar}}.

{{table:R1}}
{{/arm}}

### R2: GEPA naive versus GEPA gated

{{#arm R2}}
GEPA's own acceptance against GEPA with `ams-gate` on its accept step, same task, splits and budget. Bar:
{{R2@pass_bar}}.

{{table:R2}}
{{/arm}}

### H1: Harness² demo with the gate

{{#arm H1}}
The deterministic Harness² demo with the `ams-gate` hook on its adopt step. Bar: {{H1@pass_bar}}. Result:
{{H1@status}}.

{{table:H1}}
{{/arm}}

## Evidence, v0.2.0 (auto mode)

Arms pre-registered in `bench/STATEMENT.md` (hash in each results file), run on the exit tree with `code_tree` recorded; `make verify` reruns nothing but refuses a simulation result whose code tree differs from the current one and replays the live arms from their logs.

| arm | tests | result | sub-checks |
|---|---|---|---|
| N0v2 | null calibration, auto mode | {{N0v2@status}} | {{N0v2@checks}} |
| K1v2 | planner calibration and estimates | {{K1v2@status}} | {{K1v2@checks}} |
| S1v2 | greedy optimizer simulation, auto mode | {{S1v2@status}} | {{S1v2@checks}} |
| G2 | G-study and D-study recovery | {{G2@status}} | {{G2@checks}} |
| CF2 | counterfactual flip probe, second domain | {{CF2@status}} | {{CF2@checks}} |
| R2v2 | live GEPA loops, cost and held-out gain | {{R2v2@status}} | {{R2v2@checks}} |
| H1v2 | Harness² demo on fixed tasks | {{H1v2@status}} | {{H1v2@checks}} |

### N0v2: null calibration, auto mode

{{#arm N0v2}}
Result: **{{N0v2@status}}**; {{N0v2@checks}}. Pass bar: {{N0v2@pass_bar}}. Command: `{{N0v2@command}}`.

{{table:N0v2:*.false_accept_rate,*.accept_rate,*.futile_rate,*.false_accept_per_gated,*.pr_accept_jge2_given_gated,*.mean_pairs,*.mean_calls,L1.referee_policy.*}}

T route contract warning (DESIGN-V02, the T route): iid rows, finite variance; heavy tails or strong skew can push the
false-futility rate above alpha_f. Measured on skewed nulls: lognormal C3 false ACCEPT
{{N0v2:C3.false_accept_rate|pctci}}, false FUTILE {{N0v2:C3.futile_rate|pctci}}; mirrored C4 false ACCEPT
{{N0v2:C4.false_accept_rate|pctci}}, false FUTILE {{N0v2:C4.futile_rate|pctci}}.
{{/arm}}

### K1v2: planner calibration and estimates

{{#arm K1v2}}
Result: **{{K1v2@status}}**; {{K1v2@checks}}. Pass bar: {{K1v2@pass_bar}}. Command: `{{K1v2@command}}`.

{{table:K1v2:a.*,b.*,c.pooled.*,d.*,e.*}}
{{/arm}}

### S1v2: greedy optimizer simulation, auto mode

{{#arm S1v2}}
Result: **{{S1v2@status}}**; {{S1v2@checks}}. Pass bar: {{S1v2@pass_bar}}. Command: `{{S1v2@command}}`.

With continuous scores the ratio of evaluations per gate was {{S1v2:continuous.P2.gate_calls_per_gate_ratio}}
{{S1v2:continuous.P2.gate_calls_per_gate_ratio|ci}}, missing the cost target. The loop ran the gate
{{S1v2:continuous.v0.2.gates}} times per run on average, up from {{S1v2:continuous.v0.1.gates}}.
Total confirmation calls rose by a factor of {{S1v2:continuous.total_gate_calls_ratio}}.
With binary scores the corresponding total fell to {{S1v2:binary.total_gate_calls_ratio|pct}} of the earlier cost.

{{table:S1v2:*.P1.*,*.P2.*,*.P3.*,*.null_false_accept,*.gate_calls_per_gate,*.total_gate_calls_ratio,*.final_true,*.false_keeps,*.bar_inflation,*.total_calls}}
{{/arm}}

### G2: G-study and D-study recovery

{{#arm G2}}
Result: **{{G2@status}}**; {{G2@checks}}. Pass bar: {{G2@pass_bar}}. Command: `{{G2@command}}`.

{{table:G2}}
{{/arm}}

### CF2: counterfactual flip probe, second domain

{{#arm CF2}}
Result: **{{CF2@status}}**; {{CF2@checks}}. Pass bar: {{CF2@pass_bar}}. Command: `{{CF2@command}}`.

{{table:CF2}}
{{/arm}}

### R2v2: live GEPA loops, cost and held-out gain

{{#arm R2v2}}
Result: **{{R2v2@status}}**; {{R2v2@checks}}. Pass bar: {{R2v2@pass_bar}}. Command: `{{R2v2@command}}`.

{{table:R2v2:*.heldout_gain,*.edits_kept,*.gate_calls,*.cached_parent_calls,*.replicate_share,*.cache_share,P2.*,v2a.*}}
{{/arm}}

### H1v2: Harness² demo on fixed tasks

{{#arm H1v2}}
Result: **{{H1v2@status}}**; {{H1v2@checks}}. Pass bar: {{H1v2@pass_bar}}. Command: `{{H1v2@command}}`.

The demo reruns the current hook on fixed tasks with fresh seeds. Each run shares one error budget across
adoption attempts. The [verdict log](../results/logs/H1v2/verdicts.jsonl) gives the level and evaluation count for each attempt.

{{table:H1v2}}
{{/arm}}

### R2v2: replay of v0.1.0 R2 under auto mode

{{#arm R2v2}}
The logged v0.1.0 R2 gates, re-decided by the v0.2 gate on their own logged rows (no new calls): {{R2v2:v2a.undetermined|n}} gates, {{R2v2:v2a.undetermined|pct}} of them undetermined because the logged stream ended first. Verdict cross-table (v0.1 to v0.2): `{{R2v2@config.v2a.cross}}`.
{{/arm}}

## Evidence, v0.3.0 (Stage-0 prescreen)

Arms pre-registered in `bench/STATEMENT-V03.md` before any of them ran (hash in each results file). G0, G6 and G7 are tests in `make verify`, and the live arms replay from `results/logs/AC/` with Jev answers from the store, so CI makes no network call. The G0 pass-all run covers the R2v2 replay and every v0.2 simulation arm: `bench.passall` reruns each arm with a pass-all screen on every `gate()` call and compares each verdict with the arm's Stage-0-off run (record in `results/logs/G0/passall.json`, checked by `make verify`). The CF2 replay builds no gate, so for CF2 G0 rests on the Stage-0-off golden files.

| arm | tests | result | sub-checks |
|---|---|---|---|
| AC | agent-code loop, the Stage-0 corpus | {{AC@status}} | {{AC@checks}} |
| S0G1 | null calibration with screens | {{S0G1@status}} | {{S0G1@checks}} |
| S0G2 | known answer | {{S0G2@status}} | {{S0G2@checks}} |
| S0G3 | rival and placebo | {{S0G3@status}} | {{S0G3@checks}} |
| S0G4 | eval-call reduction | {{S0G4@status}} | {{S0G4@checks}} |
| S0G5 | end-to-end held-out gain | {{S0G5@status}} | {{S0G5@checks}} |
| S0G8 | audit and kill switch | {{S0G8@status}} | {{S0G8@checks}} |

### AC: agent-code loop, the Stage-0 corpus

{{#arm AC}}
Result: **{{AC@status}}**; {{AC@checks}}. Pass bar: {{AC@pass_bar}}. Command: `{{AC@command}}`.

{{table:AC}}
{{/arm}}

### S0G1: null calibration with screens

{{#arm S0G1}}
Result: **{{S0G1@status}}**; {{S0G1@checks}}. Pass bar: {{S0G1@pass_bar}}. Command: `{{S0G1@command}}`.

{{table:S0G1}}

The `gate_many` cell M1 runs with the kill switch live: half of each screen's drops, chosen by hash, pass to the
gate as audited, their outcomes fold into the e-process at each parent rotation, and a tripped switch passes every
edit. The statement fixes the cache-leak control's peek (each parent's first twenty cached rows) but not its panel
size on L1; V3 uses twenty parents and carries the check, and V3x4 (four parents, where the leak is weaker) is
reported beside it with no check.
{{/arm}}

### S0G2: known answer

{{#arm S0G2}}
Result: **{{S0G2@status}}**; {{S0G2@checks}}. Pass bar: {{S0G2@pass_bar}}. Command: `{{S0G2@command}}`.

{{table:S0G2}}

Stage 0a and Stage 0b are scored independently on the same corpus. Recall is reported only for the planted classes a
stage claims.
The design lists seven junk classes (DESIGN-V03 calibration protocol, corpus: no-op, reworded restatement, deleted instruction,
contradicted instruction, pasted case answers, off-task text, skipped-test diff). The AC corpus is agent code and
plants the five that `bench/STATEMENT-V03.md` registered for it: `noop`, `restate`, `paste_answers`, `off_task` and
`weaken_check`. It has no deleted-instruction or contradicted-instruction rows, so S0G2 says nothing about those two
classes, and `weaken_check` has one row (one held-out parent has a check to remove). Corpus rows carry the held-out
label (good or not); the design's row also carries the confirmed held-out gain, which here stays in each unit's
labels and is not copied into the rows.
{{/arm}}

### S0G3: rival and placebo

{{#arm S0G3}}
Result: **{{S0G3@status}}**; {{S0G3@checks}}. Pass bar: {{S0G3@pass_bar}}. Command: `{{S0G3@command}}`.

{{table:S0G3}}

Planted rows count as held-out non-good. The rival is fitted on dev-run gate verdicts only: an ACCEPT is good,
every other dev proposal is junk. Only {{S0G3@config.rival.dev_n_good}} of the {{S0G3@config.rival.dev_n}} dev proposals were gate ACCEPTs, so the fitted rival's
threshold falls to almost zero and it drops nearly every edit, good ones included: its own false-drop rate on
held-out good edits, outside the bar and measured after the fact, is above the S0G2 bar. The bar compares junk
recall only. Jev lost this test, and the rival is no usable stage either. A first fit on held-out labels was
replaced on review; it failed the same way.
{{/arm}}

### S0G4: eval-call reduction

{{#arm S0G4}}
Result: **{{S0G4@status}}**; {{S0G4@checks}}. Pass bar: {{S0G4@pass_bar}}. Command: `{{S0G4@command}}`.

{{table:S0G4}}

Answers are stored per lock, so enforce runs do not reuse shadow answers. The audit share in the replay is drawn
with the enforce lock and that lock's own key for the request: an unbiased sample at the lock's audit rate, not the exact
selection an enforce run would make.
{{/arm}}

### S0G5: end-to-end held-out gain

{{#arm S0G5}}
Result: **{{S0G5@status}}**; {{S0G5@checks}}. Pass bar: {{S0G5@pass_bar}}. Command: `{{S0G5@command}}`.

{{table:S0G5}}

The tau freeze refuses when no grid tau keeps every dev good edit; G2 and G5 are then reported as not reachable,
not run.
The screens dropped no edit in the enforce runs, and every enforce run reached its final parent on its first gate.
Any call difference then comes from run-to-run noise (here one shadow run gated far more often than the rest), so
the arm reads undetermined when Stage 0 dropped nothing. That rule was added on review, after the run; under the
statement's bars alone the arm passed. It shows that enforce mode did not hurt held-out gain on these loops, and
nothing about calls saved.
The frozen enforce lock is kept byte for byte as frozen before the enforce runs. The ship decision sits beside it
(`results/logs/AC/ship-decision.json`): ship rule `failed` for that lock's sha, since G2, G3 and G4 failed.
`--prescreen-mode enforce` runs a jev lock only when the state dir holds a passed decision for its sha, so it refuses
this one, and G5 reads the same decision (`ship_decision_passed`), so this arm cannot pass.
`python -m bench.ac replay-enforce` is a bench-only replay of these recorded runs: it rebuilds each screened
proposal's input from the logs, screens it with the run's recorded Jev scores, and checks that every unit names the
lock's sha. The lock records `lint-3`; this tree cannot run `lint-3`, so the replay runs the current lint (`lint-5`)
and says so. It reproduces every recorded screen decision under `lint-5`, not under the lint the runs used (a test
in `make verify`). Each lint change since (`lint-4`, `lint-5`) changed no AC lint label over the whole corpus,
measured when it was made; this tree cannot rerun that count against `lint-3`.
{{/arm}}

### S0G8: audit and kill switch

{{#arm S0G8}}
Result: **{{S0G8@status}}**; {{S0G8@checks}}. Pass bar: {{S0G8@pass_bar}}. Command: `{{S0G8@command}}`.

{{table:S0G8}}
{{/arm}}

## Limits

- The sequential bound is asymptotic: its error control rests on a central limit approximation and is checked by
  simulation (N0, K1), not proved at small n. The betting bound is the finite-sample option for bounded scores.
- Keep confirmation cases separate from selection. Repeated looks at the same holdout leak information
  (Dwork et al., Blum and Hardt). Hu and Tang show inflation across generations. Fresh seeds on a fixed set
  measure repeatability on those tasks. Generalization requires fresh cases.
- A standalone `gate()` spends `alpha` per call. The current [Family](../ams_gate/integrations/family.py)
  divides a single budget across adoption attempts and tracks exposed cases by default. The original loop
  benchmarks predate this option. S1 counts false keeps per run.
- The gate spends evals that a naive loop does not. Exact update audits (Chen and Li) reuse the parent's cached
  selection outcomes to certify an upgrade with fewer fresh items; `ams-gate` discards selection data.
- Kelley shrinkage needs a prior. With no history the prior is estimated from the one contrast, and reliability is
  then a weak correction.
- The counterfactual probe needs an edit that states its rule and a rival, plus an oracle on the flipped case. A
  probe that cannot separate the two rules now downgrades an ACCEPT to UNDISCRIMINATED.
- R1 replicates the AMS protocol on a different benchmark and model; it does not check their published figure.
- Stage 0b sends the edit or its diff, its parent, the task brief and the selection traces to TypeSafe. The scrubber removes
  common secret shapes and is a floor; a secret in an unusual shape can leave the machine. TypeSafe states it does
  not train on requests; retention beyond that is TypeSafe's policy.
- The Stage-0 evidence comes from one agent-code loop with three tasks and one proposer model. A loop whose junk
  looks different can see other drop rates.
- When a diff exists, Jev gets the diff and the parent rather than the whole candidate: the candidate is the parent
  with the diff applied, so the request and its store key still name the edit. With a deny list only the diff goes,
  and the key then covers the diff alone.
- A secret inside the judged text (candidate, parent or diff) counts as a hit that cannot be removed cleanly, since
  redacting it would change the edit Jev judges: the edit passes with nothing sent. The brief and traces are
  scrubbed and sent.
- The path rule misses some absolute paths outside the repo (glued to a flag, after a colon, Windows forms, paths
  with spaces), and under a deny list some valid but unusual diffs (binary, spaced git paths, no final newline) send
  nothing. Both err toward withholding or are covered by the scrubber floor above.
- The following issue links describe the v0.2.0 behavior retained for the v0.3.0 comparison. Some have since
  been fixed. In that comparison, the planner's power simulation runs without the futility stop
  ([#3](https://github.com/abhaymettu/ams-gate/issues/3)); `gate_many` skips rotation when the ACCEPTing child is
  not the selected winner ([#4](https://github.com/abhaymettu/ams-gate/issues/4)); the parent-score cache names an
  evaluator by module and name and never passes a scorer version or executor flags
  ([#5](https://github.com/abhaymettu/ams-gate/issues/5)); hooks and `gate_many` mark gates bit-only while handing
  the host the full Verdict ([#6](https://github.com/abhaymettu/ams-gate/issues/6)); the zero-config
  T-route detectable effect adds `min_gain` to the z times SE term
  ([#7](https://github.com/abhaymettu/ams-gate/issues/7)); offline confirm rows are refused per case rather than per
  (case, seed) ([#8](https://github.com/abhaymettu/ams-gate/issues/8)); a `bool` parent with an undeclared numeric
  child routes EXACT instead of ending ERROR ([#9](https://github.com/abhaymettu/ams-gate/issues/9)); decisions
  use the pooled mean rather than the stratum-weighted composite
  ([#10](https://github.com/abhaymettu/ams-gate/issues/10)); `gate_many` with defaults runs cached but not marked
  hooked, so its cached children log out of contract ([#11](https://github.com/abhaymettu/ams-gate/issues/11));
  offline rows are never type-sniffed, so `bool` or typed-dict scores end ERROR on the default T route
  ([#12](https://github.com/abhaymettu/ams-gate/issues/12)).

## Related work

Kelley's regressed true score supplies the shrinkage. Brennan's generalizability theory supplies the variance
decomposition, applied to agent evaluations by Srinivasan. Waudby-Smith, Arbour, Sinha, Kennedy and Ramdas give the
asymptotic confidence sequence; Waudby-Smith and Ramdas the betting bound. Miller sets out paired and clustered SEs
for model evals. Hu and Tang measure the winner's curse in keep-if-better loops, including GEPA. Chen and Li give
exact update audits after model selection. Dwork et al. and Blum and Hardt bound holdout reuse. GEPA and Harness²
are the two hosts `ams-gate` hooks.

## References

- Agrawal, L. A., et al. (2025). *GEPA: Reflective prompt evolution can outperform reinforcement learning*.
  arXiv:2507.19457.
- Blum, A., and Hardt, M. (2015). *The Ladder: A reliable leaderboard for machine learning competitions*. ICML.
- Brennan, R. L. (2001). *Generalizability Theory*. Springer.
- Chen, Q., and Li, B. (2026). *When the winner's curse protects: Exact update audits after LLM model selection*.
  arXiv:2611.41071.
- Dwork, C., Feldman, V., Hardt, M., Pitassi, T., Reingold, O., and Roth, A. (2015). *The reusable holdout:
  Preserving validity in adaptive data analysis*. Science.
- Hu, L., and Tang, Y. (2026). *The winner's curse in LLM self-improvement loops: Selection noise, lock-in, and acceptance
  rules*. arXiv:2610.09239.
- Kelley, T. L. (1947). *Fundamentals of Statistics*. Harvard University Press.
- Lattimer, B., Chong, D., Nandi, A., Li, X., Soylu, D., Yu, S., Sun, J., Manning, C. D., Karunakaran, A., and
  Shi, W. (2026). *Agent Management Science: The new science of managing agents*. Agent Sciences Research Initiative,
  agent-sciences.org/blog/ams.
- Miller, E. (2024). *Adding error bars to evals: A statistical approach to language model evaluations*.
  arXiv:2411.00640.
- Srinivasan, V. (2026). *Deployment decision reliability: A generalizability-theory framework for sizing long-horizon
  agent evaluations*. arXiv:2608.11323.
- Waudby-Smith, I., Arbour, D., Sinha, R., Kennedy, E. H., and Ramdas, A. *Time-uniform central limit theory and
  asymptotic confidence sequences*. arXiv:2103.06476.
- Waudby-Smith, I., and Ramdas, A. (2024). *Estimating means of bounded random variables by betting*. JRSS-B.
- Xu, R., et al. (2026). *Harness²: Recursive agent harnessing for an open world*. arXiv:2610.14224.
