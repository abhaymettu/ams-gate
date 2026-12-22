# ams-gate: did the agent get better, or did it get lucky?

When a self-improving agent loop keeps an edit because its score went up, how often did the edit help? `ams-gate` is an
accept step that re-tests each edit on fresh cases and seeds the optimizer never saw. It keeps an edit only when the
gain replicates, and it shows the selected and fresh gains side by side.

I ran it offline on 17 candidates GEPA had accepted on BBH `dyck_languages`. It accepted 5, and all
5 held up on held-out cases. It also missed 4 of the 9 edits that held up. It
turned away 2 of the 2 edits that made things worse. Inside live GEPA loops the v0.2 gate kept fewer edits and met its cost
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
3 of 5 sub-checks passed; failed: `screen_dropped_an_edit`, `ship_decision_passed`. The pre-screen missed its bar for saving evaluation calls, so I don't claim it.

## False accepts under the null

Under the null, 10,000 gates per cell, in both modes and with normal and Bernoulli scores,
gave these false-accept rates. N0 result: pass.

| when the gate looks | scores | false accepts |
|---|---|---|
| once, at the end | Bernoulli | 4.6% [4.2%, 5.0%] |
| once, at the end | normal | 4.9% [4.5%, 5.3%] |
| after every batch | Bernoulli | 1.3% [1.1%, 1.5%] |
| after every batch | normal | 1.0% [0.8%, 1.2%] |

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

**That gain reverses at equal cost.** The gate spends extra evaluations. When the naive loop got the same budget as a bigger
minibatch, the gate still kept fewer false edits
(-9.94 [-10.22, -9.65]), but its
final true score came out lower than the naive loop's, a difference of -0.114
[-0.122, -0.106].

## Catching wrong rules

On 120 rule edits written by Claude Haiku 5.5 for 40 checkout tasks, accepting every edit
that passed its visible examples let 74.2% [65.7%, 81.2%] through wrong. The flip probe cut that
to 33.3% [25.5%, 42.2%] and caught 55.1% [44.7%, 65.0%] of the wrong edits. The placebo
flip caught 6.7% [3.1%, 13.9%].

## Re-scoring what GEPA accepted

R1 re-scored every candidate GEPA accepted against its parent on held-out cases and fresh seed labels. It sorted each
into replicate, noise or worse by one case-clustered SE, the AMS criterion, on a different task and model.

Of 17 accepted naive candidates on BBH `dyck_languages`, 52.9% [31.0%, 73.8%] replicated,
35.3% [17.3%, 58.7%] were noise and 11.8% [3.3%, 34.3%] were worse. Here is what the gate said about the same
candidates, run offline:

| offline gate | replicated | noise | worse | total |
|---|---|---|---|---|
| ACCEPT | 5 | 0 | 0 | 5 |
| NOISE | 4 | 6 | 2 | 12 |

So nothing it accepted was noise, and it missed 4 of 9 real gains. A strict gate on a small
budget gives up gains it can't yet tell from luck.

## The gate inside GEPA

R2 ran GEPA with its own acceptance and with `ams-gate` on its accept step, same task, splits and budget.
Over 3 runs per arm, the held-out gain over the seed instruction was
0.244 [0.192, 0.297] for naive GEPA and 0.252
[0.242, 0.263] with the gate, a difference inside the noise.

The gate kept
2.33 edits per run against 5.67 and spent 1353.3
executor calls per run to confirm them.

The deterministic Harness² demo ran with the gate on its adopt step. Result: pass.

## v0.2 arms

v0.2 makes the auto gate the default. Pre-registered arms, each reported met or missed:

| what the arm tests | result | detail |
|---|---|---|
| false accepts under the null | pass | 19 of 19 sub-checks passed |
| planner and its estimates | pass | 45 of 45 sub-checks passed |
| simulated greedy optimizer | fail | 7 of 8 sub-checks passed; failed: `continuous.S1-P2` |
| recovery of known variance components | pass | 41 of 41 sub-checks passed |
| flip probe on a second domain | pass | 3 of 3 sub-checks passed |
| live GEPA loops | fail | 1 of 2 sub-checks passed; failed: `R2-P2` |
| Harness² demo on fixed tasks | pass | 2 of 2 sub-checks passed |

## v0.2 inside live GEPA loops

R2v2 ran naive GEPA and GEPA with the v0.2 hook on Claude Haiku 5.5 and a local Llama-3.1-8B-Instruct (Q4_K_M), three
BBH tasks per model. The plan was three runs per arm. Even after the pre-registered cut order, the remaining runs did
not fit the deadline, so the run stopped with every cell at 1
run per arm. Each cut is logged in the results file.

On Haiku `dyck_languages` the v0.2 hook spent 795 gate calls per
run, against 1353.3 for the v0.1 gate in R2. Pooled over
6 paired cells, held-out gain with the hook minus naive was
0.108, one-sided interval [-0.031, +inf). The lower
end was -0.0311476 against a bar of -0.03, so it missed. R2v2 result: fail, 1 of 2 sub-checks passed; failed: `R2-P2`.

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
