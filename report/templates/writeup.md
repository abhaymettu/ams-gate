# ams-gate: did the agent get better, or did it get lucky?

When a self-improving agent loop keeps an edit because its score went up, how often did the edit help? `ams-gate` is an
accept step that re-tests each edit on fresh cases and seeds the optimizer never saw. It keeps an edit only when the
gain replicates, and it shows the selected and fresh gains side by side.

I ran it offline on {{R1@n}} candidates GEPA had accepted on BBH `{{R1@config.task}}`. It accepted {{R1/ACCEPT.*}}, and all
{{R1/ACCEPT.replicate}} held up on held-out cases. It also missed {{R1/NOISE.replicate}} of the {{R1/*.replicate}} edits that held up. It
turned away {{R1/NOISE.worse}} of the {{R1/*.worse}} edits that made things worse. Inside live GEPA loops the v0.2 gate kept fewer edits and met its cost
bar, and it missed its bar for held-out gain.

## Why the best score misleads

A loop that keeps the best observed score selects on measurement error. The kept gain is biased upward, which is the
winner's curse, and the loop stores that inflated score as the bar for every later candidate.

The Agent Management Science post by Lattimer, Chong, Nandi, Li, Soylu, Yu, Sun, Manning, Karunakaran and Shi reports
that of 150 optimizer edits that beat their parent on τ²-Bench, 22% still led by one standard error on re-evaluation,
71% were noise and 7% were worse. Their logs are not public, so that figure is quoted and unchecked. It comes
from a different task and sample, so it says nothing about how well this gate works.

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

Each arm ran under one of three written plans: `bench/STATEMENT-v0.1.md`, `bench/STATEMENT.md` for v0.2 and
`bench/STATEMENT-V03.md`. Each results file records the hash of its plan, and all of them match. A hash shows which plan it
was and not when it was written. The v0.3 plan was committed before any of its results. For v0.1 and v0.2 the plan and the
results entered the public history together, so there you have only my word that the plan came first.

Every number on this page is rendered from `results/*.json`. Intervals are Wilson 95% for rates and mean plus or minus
1.96 SE over runs for means.

The [benchmark record](docs/BENCHMARKS.md) lists every arm with its checks and metrics. Six arms failed.
Three of them are on this page: the planner, the simulated optimizer and the live GEPA loops. The other three tested a
cheaper pre-screen in front of the gate. A seventh arm, the pre-screen's end-to-end run, has no overall verdict:
{{S0G5@checks}}. The pre-screen missed its bar for saving evaluation calls, so I don't claim it.

## False accepts under the null

{{#arm N0}}
Under the null, {{N0@config.gates_per_cell}} gates per cell, in both modes and with normal and Bernoulli scores,
gave these false-accept rates. N0 result: {{N0@status}}.

| when the gate looks | scores | false accepts |
|---|---|---|
| once, at the end | Bernoulli | {{N0:fixed.bernoulli.false_accept_rate|pctci}} |
| once, at the end | normal | {{N0:fixed.normal.false_accept_rate|pctci}} |
| after every batch | Bernoulli | {{N0:sequential.bernoulli.false_accept_rate|pctci}} |
| after every batch | normal | {{N0:sequential.normal.false_accept_rate|pctci}} |
{{/arm}}

## The planner missed

{{#arm K1}}
With planted effects, `ams-gate plan` predicted a sequential stopping point of
{{K1:plan.predicted_sequential_pairs}} pairs against an observed median of
{{K1:plan.empirical_median_accept_pairs}}, a relative error of {{K1:plan.relative_error|pct}}. K1 result:
{{K1@status}}, {{K1@checks}}.
{{/arm}}

## Against a naive greedy loop

{{#arm S1}}
In {{S1@config.runs}} simulated greedy runs, the gate changed false keeps per run by
{{S1:diff.ams-gate_minus_naive.false_keeps}} {{S1:diff.ams-gate_minus_naive.false_keeps|ci}} and final true score
by {{S1:diff.ams-gate_minus_naive.final_true}} {{S1:diff.ams-gate_minus_naive.final_true|ci}} relative to the
naive loop.

**That gain reverses at equal cost.** The gate spends extra evaluations. When the naive loop got the same budget as a bigger
minibatch, the gate still kept fewer false edits
({{S1:diff.ams-gate_minus_naive_matched.false_keeps}} {{S1:diff.ams-gate_minus_naive_matched.false_keeps|ci}}), but its
final true score came out lower than the naive loop's, a difference of {{S1:diff.ams-gate_minus_naive_matched.final_true}}
{{S1:diff.ams-gate_minus_naive_matched.final_true|ci}}.
{{/arm}}

## Catching wrong rules

{{#arm CF1}}
On {{CF1@n}} rule edits written by Claude Haiku 5.5 for {{CF1@config.tasks}} checkout tasks, accepting every edit
that passed its visible examples let {{CF1:undetected_wrong_naive|pctci}} through wrong. The flip probe cut that
to {{CF1:undetected_wrong_flip|pctci}} and caught {{CF1:detection_flip|pctci}} of the wrong edits. The placebo
flip caught {{CF1:detection_placebo_flip|pctci}}.
{{/arm}}

## Re-scoring what GEPA accepted

{{#arm R1}}
R1 re-scored every candidate GEPA accepted against its parent on held-out cases and fresh seed labels. It sorted each
into replicate, noise or worse by one case-clustered SE, the AMS criterion, on a different task and model.

Of {{R1@n}} accepted naive candidates on BBH `{{R1@config.task}}`, {{R1:share.replicate|pctci}} replicated,
{{R1:share.noise|pctci}} were noise and {{R1:share.worse|pctci}} were worse. Here is what the gate said about the same
candidates, run offline:

{{gate_vs_heldout}}

So nothing it accepted was noise, and it missed {{R1/NOISE.replicate}} of {{R1/*.replicate}} real gains. A strict gate on a small
budget gives up gains it can't yet tell from luck.
{{/arm}}

## The gate inside GEPA

{{#arm R2}}
R2 ran GEPA with its own acceptance and with `ams-gate` on its accept step, same task, splits and budget.
Over {{R2:naive.heldout_gain|n}} runs per arm, the held-out gain over the seed instruction was
{{R2:naive.heldout_gain}} {{R2:naive.heldout_gain|ci}} for naive GEPA and {{R2:ams-gate.heldout_gain}}
{{R2:ams-gate.heldout_gain|ci}} with the gate, a difference inside the noise.

The gate kept
{{R2:ams-gate.edits_kept}} edits per run against {{R2:naive.edits_kept}} and spent {{R2:ams-gate.gate_calls}}
executor calls per run to confirm them.
{{/arm}}

{{#arm H1}}
The deterministic Harness² demo ran with the gate on its adopt step. Result: {{H1@status}}.
{{/arm}}

## v0.2 arms

v0.2 makes the auto gate the default. Pre-registered arms, each reported met or missed:

| what the arm tests | result | detail |
|---|---|---|
| false accepts under the null | {{N0v2@status}} | {{N0v2@checks}} |
| planner and its estimates | {{K1v2@status}} | {{K1v2@checks}} |
| simulated greedy optimizer | {{S1v2@status}} | {{S1v2@checks}} |
| recovery of known variance components | {{G2@status}} | {{G2@checks}} |
| flip probe on a second domain | {{CF2@status}} | {{CF2@checks}} |
| live GEPA loops | {{R2v2@status}} | {{R2v2@checks}} |
| Harness² demo on fixed tasks | {{H1v2@status}} | {{H1v2@checks}} |

## v0.2 inside live GEPA loops

{{#arm R2v2}}
R2v2 ran naive GEPA and GEPA with the v0.2 hook on Claude Haiku 5.5 and a local Llama-3.1-8B-Instruct (Q4_K_M), three
BBH tasks per model. The plan was three runs per arm. Even after the pre-registered cut order, the remaining runs did
not fit the deadline, so the run stopped with every cell at {{R2v2:claude-haiku-5-5.dyck_languages.v0.2.heldout_gain|n}}
run per arm. Each cut is logged in the results file.

On Haiku `dyck_languages` the v0.2 hook spent {{R2v2:claude-haiku-5-5.dyck_languages.v0.2.gate_calls}} gate calls per
run, against {{R2:ams-gate.gate_calls}} for the v0.1 gate in R2. Pooled over
{{R2v2:P2.heldout_gain_v02_minus_naive|n}} paired cells, held-out gain with the hook minus naive was
{{R2v2:P2.heldout_gain_v02_minus_naive}}, one-sided interval {{R2v2:P2.heldout_gain_v02_minus_naive|ci}}. The lower
end was {{R2v2:P2.heldout_gain_v02_minus_naive|low}} against a bar of -0.03, so it missed. R2v2 result: {{R2v2@status}}, {{R2v2@checks}}.
{{/arm}}

{{#arm H1v2}}
The Harness² demo reran on fixed tasks with the current hook. It used {{H1v2:mean_calls}} evaluation calls per adoption attempt on average in the primary run.
{{/arm}}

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
