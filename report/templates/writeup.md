# ams-gate

`ams-gate` is an accept step for self-improving agent loops. It keeps an edit only when the edit's gain replicates
on fresh cases and seeds that the optimizer never saw, and it reports how much of the selected gain was noise.

## The problem

A loop that keeps the best observed score selects on measurement error. The kept gain is biased upward, which is
the winner's curse, and the loop stores that inflated score as the bar for every later candidate. The Agent
Management Science post by Lattimer, Chong, Nandi, Li, Soylu, Yu, Sun, Manning, Karunakaran and Shi reports that of
150 optimizer edits that beat their parent on τ²-Bench, 22% still led by one standard error on re-evaluation,
71% were noise and 7% were worse. Their logs are not public; that figure is quoted, not checked.

## Method

The gate re-scores parent and child on (case, seed) pairs disjoint from every selection run. Selection runs never
decide. They supply `selection_gain`, printed beside the fresh `paired_gain`, so the shrinkage is visible.

The paired gain carries a case-clustered standard error and an asymptotic confidence sequence (Waudby-Smith,
Arbour, Sinha, Kennedy and Ramdas). The gate looks after every batch of pairs and stops at the first decision:
ACCEPT when the lower bound clears the minimum gain, REJECT when the upper bound falls below it, NOISE when the
budget runs out. A finite-sample betting bound for bounded scores (Waudby-Smith and Ramdas) is the specified
alternative.

Kelley's formula shrinks the observed gain toward a prior estimated from the loop's own history, weighted by
reliability. The shrunk gain is reported; the bound alone decides. A G-study over a pilot (candidate, case and seed
components, after Brennan) sizes the confirmation run before it starts.

An edit also states its rule and the strongest rival rule that fits its evidence. The gate flips the one fact on
which the two disagree and asks an oracle which answer is right, and flips a fact neither rule uses as a placebo.
An accepted edit whose probe fails, or whose placebo moves the output as much as the real flip, becomes
UNDISCRIMINATED.

## Results

Each arm was pre-registered in `bench/STATEMENT.md` before it ran, and each results file records that file's hash.
Every number on this page is rendered from `results/*.json`. Intervals are Wilson 95% for rates and mean plus or
minus 1.96 SE over runs for means.

{{summary}}

{{#arm N0}}
Under the null, {{N0@config.gates_per_cell}} gates per cell, in both modes and with normal and Bernoulli scores,
gave the false-accept rates below. N0 result: {{N0@status}}.

{{table:N0:*.false_accept_rate}}
{{/arm}}

{{#arm K1}}
With planted effects, `ams-gate plan` predicted a sequential stopping point of
{{K1:plan.predicted_sequential_pairs}} pairs against an observed median of
{{K1:plan.empirical_median_accept_pairs}}, a relative error of {{K1:plan.relative_error|pct}}. K1 result:
{{K1@status}}, {{K1@checks}}.
{{/arm}}

{{#arm S1}}
In {{S1@config.runs}} simulated greedy runs, the gate changed false keeps per run by
{{S1:diff.ams-gate_minus_naive.false_keeps}} {{S1:diff.ams-gate_minus_naive.false_keeps|ci}} and final true score
by {{S1:diff.ams-gate_minus_naive.final_true}} {{S1:diff.ams-gate_minus_naive.final_true|ci}} relative to the
naive loop. Against a naive loop with its minibatch enlarged to the same eval budget, the final true score
difference was {{S1:diff.ams-gate_minus_naive_matched.final_true}}
{{S1:diff.ams-gate_minus_naive_matched.final_true|ci}} and the false-keep difference
{{S1:diff.ams-gate_minus_naive_matched.false_keeps}} {{S1:diff.ams-gate_minus_naive_matched.false_keeps|ci}}.
{{/arm}}

{{#arm CF1}}
On {{CF1@n}} rule edits written by Claude Haiku 5.5 for {{CF1@config.tasks}} checkout tasks, accepting every edit
that passed its visible examples let {{CF1:undetected_wrong_naive|pctci}} through wrong. The flip probe cut that
to {{CF1:undetected_wrong_flip|pctci}} and caught {{CF1:detection_flip|pctci}} of the wrong edits; the placebo
flip caught {{CF1:detection_placebo_flip|pctci}}.
{{/arm}}

{{#arm R1}}
R1 re-scored every candidate GEPA accepted against its parent on held-out cases and fresh seed labels and sorted
each into replicate, noise or worse by one case-clustered SE, the AMS criterion, on a different task and model.
Of {{R1@n}} accepted naive candidates on BBH `{{R1@config.task}}`, {{R1:share.replicate|pctci}} replicated,
{{R1:share.noise|pctci}} were noise and {{R1:share.worse|pctci}} were worse. Run offline on the same candidates, the
gate accepted {{R1:gate.ACCEPT}} and called {{R1:gate.NOISE}} noise.

{{table:R1}}
{{/arm}}

{{#arm R2}}
R2 ran GEPA with its own acceptance and with `ams-gate` on its accept step, same task, splits and budget.
Over {{R2:naive.heldout_gain|n}} runs per arm, the held-out gain over the seed instruction was
{{R2:naive.heldout_gain}} {{R2:naive.heldout_gain|ci}} for naive GEPA and {{R2:ams-gate.heldout_gain}}
{{R2:ams-gate.heldout_gain|ci}} with the gate, a difference inside the noise. The gate kept
{{R2:ams-gate.edits_kept}} edits per run against {{R2:naive.edits_kept}} and spent {{R2:ams-gate.gate_calls}}
executor calls per run to confirm them.

{{table:R2}}
{{/arm}}

{{#arm H1}}
The deterministic Harness² demo ran with the gate on its adopt step. Result: {{H1@status}}.
{{/arm}}

## Limits

The sequential bound is asymptotic. Its error control rests on a central limit approximation and was checked by
simulation, not proved at small n. A loop that gates every generation on the same confirmation pool reuses that
pool, and repeated looks at one holdout leak, as Dwork et al. and Blum and Hardt describe; the gate does not budget
that leakage. Hu and Tang show inflation accumulating across generations on a reused set. The gate also spends
evals a naive loop does not: exact update audits (Chen and Li) reuse the parent's cached selection outcomes and
certify an upgrade with fewer fresh items, while `ams-gate` discards selection data. The counterfactual probe needs
an edit that states a rule and a rival, plus an oracle; a probe that cannot separate the rules leaves the verdict
unchanged. R1 replicates the AMS protocol; it does not check the AMS figure.

## Use

```sh
uv tool install git+https://github.com/abhaymettu/ams-gate
ams-gate selftest
ams-gate run --eval-cmd 'python eval.py {candidate} {case} {seed}' --cases confirm.txt --parent v1 --child v2
```

The repository's `INSTALL.md` holds a prompt that installs the gate on a repo's accept step through Claude Code,
Codex, OpenCode or Cursor.
