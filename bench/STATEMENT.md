# Pre-registration: ams-gate evidence arms

Frozen by the Lead before any arm runs. Every `results/<ARM>.json` records the sha256 of this file
(`statement_sha256`). A pass bar is never edited after an arm starts; an edit to this file changes the hash and every
arm reruns. A failed bar is reported as failed.

## Common

- Gate defaults unless an arm says otherwise: `mode="sequential"`, `alpha=0.05` per side, `min_gain=0`,
  `max_pairs=200`, `batch=10`, `min_pairs=20`.
- Intervals: Wilson 95% for proportions; mean +- 1.96 SE over independent runs for means; exact McNemar for paired
  binary outcomes. Monte Carlo SE for a rate `a` over `N` draws: `sqrt(a (1 - a) / N)`.
- Simulation RNG: numpy `default_rng`, seed listed in each results file; seeds of a pilot are never reused.
- LLM executor: Claude Haiku 5.5 through `claude -p --model claude-haiku-5-5`, single turn, no tools, default
  sampling. A "seed" for an LLM call is a replicate label; sampling noise is real. Every call is logged to
  `results/logs/<ARM>/*.jsonl` (prompt hash, case id, seed label, output, score).
- Quota floor: before CF1, R1 and R2 the runner reads `~/.local/state/quota-watch/latest.txt`; if either Claude
  account shows under 15% of its week left, R2 drops to 2 runs per arm first, then R1 re-scores fewer candidates. The
  results file states the `n` it got.
- Time floor: the same scaling applies, in the same order, when R2 plus the R1 re-score projects to finish after 07:30
  PT on 2026-12-03 at the measured call throughput; R1 then re-scores candidates in acceptance order and stops.
- Executor flags: `claude -p --model claude-haiku-5-5 --output-format json --max-turns 1 --tools "" --setting-sources
  ""`; up to 8 calls in flight.

## N0: null calibration

10,000 null gates per cell. Cells: mode {sequential, fixed} x scores {normal: paired case effect N(0,1) shared by
parent and child plus independent N(0,1) noise per score; Bernoulli: independent Bernoulli(0.5) per score}; 200
cases, `max_pairs=200`. Metric: false-accept rate (verdict ACCEPT). Also reported: REJECT rate and mean pairs used.
Pass: every cell's false-accept rate `<= 0.05 + 2 sqrt(0.05 x 0.95 / 10000)`.

## K1: known answer

Paired differences `d ~ N(k sigma / sqrt(200), sigma^2)` for planted `k` in {0, 0.5, 1, ..., 4} fixed-n standard errors
at n = 200, `sigma` in {0.5, 1, 2}; 4,000 gates per cell.
- Fixed mode pass: in every cell `|empirical ACCEPT rate - (1 - Phi(z_0.95 - k))| <= 3 MC SE + 0.01` (the 0.01 covers
  the Student-t versus normal gap at n = 200).
- Sequential mode, reported in every cell: ACCEPT rate and mean and median pairs used. Pass: at `k >= 3`, mean pairs
  used `<= 0.8 x 200` (at least 20% of evals saved) in every `sigma`.
- Plan check: `ams-gate plan` on a simulated balanced pilot (5 candidates, 40 cases, 2 seeds, components known) with
  `min_effect` equal to the k = 3 effect; pass: `predicted_sequential_pairs` within 35% of the empirical median
  stopping pairs of ACCEPTed sequential gates at that effect and `sigma = 1`.
- Betting mode (amended before any arm ran, 2026-12-02 20:00 PT): bounded scores, parent Bernoulli(0.5) per
  (case, seed), child Bernoulli(0.5 + k x 0.5 / sqrt(200)) drawn independently on the same (case, seed), k in {0, 1, 2, 3, 4};
  `mode="betting"`, `bounds=(0, 1)`, 4,000 gates per k; also `mode="sequential"` on the same data. Pass: at k = 0 the
  betting ACCEPT rate is within alpha plus 3 MC SE. Reported whatever the sign: ACCEPT rate and mean pairs used for
  both modes at every k.

## S1: greedy optimizer simulation

1,000 independent runs x 200 proposed edits. True effect of each edit: 0 with probability 0.85; Uniform(0.01, 0.06)
with probability 0.10; Uniform(-0.06, -0.01) with probability 0.05. Score noise: per (case, seed) paired difference
sd 0.25. Each edit is a child of the current incumbent.
- `naive`: score the child on a fresh minibatch of 20 train cases; keep it when its minibatch mean exceeds the stored
  incumbent score; stored score = that selection mean (as GEPA and hill-climb loops do).
- `ams-gate`: same selection step; on a selection win, `gate` child vs incumbent on fresh confirm pairs (defaults); keep
  only on ACCEPT; stored score = incumbent's stored score + fresh `paired_gain`.
- `naive_matched`: `naive` with its minibatch size raised so its mean total evals per run equal `ams-gate`'s, size fixed
  from a 50-run pilot (pilot seeds not reused).
Metrics per arm, mean over runs with 95% CI: false keeps (kept edits with true effect <= 0), final true score (sum of
true effects of kept edits), bar inflation (stored incumbent score minus true incumbent score at the end), evals spent.
Pass: `ams-gate` versus `naive`, paired by run seed: fewer false keeps and higher final true score, each 95% CI of the
mean paired difference excluding 0. `ams-gate` versus `naive_matched`: reported whatever the sign.

## CF1: counterfactual discriminator on a checkout domain

40 checkout tasks from a seeded generator (task seeds 0 to 39). Each task: a hidden discount rule over five order
facts (`member`, `total_over`, `coupon`, `first_order`, `bulk`), a conjunction or disjunction of two facts; 8 visible
example orders chosen so at least one rival rule fits every visible example. Proposer: Haiku 5.5 writes
`def applies(order) -> bool`, states its rule and the strongest rival as Python expressions over the facts. 3 seeds
per task: 120 edits. Hidden test: all 32 fact combinations; an edit is wrong when it disagrees with the hidden rule on
any of them. Arms, applied to the same 120 edits:
- `naive`: accept when the edit passes the visible examples.
- `flip`: `naive` and the flip-one-fact probe passes (base = a visible example; flip the one fact where the stated rule
  and rival disagree; the hidden rule is the oracle). A probe that cannot discriminate leaves the edit accepted
  (`discriminate` semantics).
- `placebo_flip`: `naive` and a probe flipping one fact neither stated rule uses passes.
Metric: undetected-wrong rate = accepted and wrong / 120, Wilson CI, per arm; plus detection rate among wrong edits.
Pass: `flip` undetected-wrong below `naive` (exact McNemar p < 0.05 on the 120 paired outcomes), and the `placebo_flip`
reduction smaller than the `flip` reduction.

## R1: replication of the AMS Finding 3 protocol (reported whatever it shows)

Task choice: BIG-Bench Hard tasks in this order: `logical_deduction_seven_objects`,
`tracking_shuffled_objects_seven_objects`, `temporal_sequences`, `date_understanding`, `word_sorting`,
`dyck_languages`. Seed instruction: "Answer the question. Reply with only the final answer." Direct answer, exact-match
scoring after whitespace and case normalisation. Pilot: 30 examples per task, seed label 0; pick the first task whose
pilot accuracy is in [0.30, 0.70]. Pilot examples are excluded from every split. Remaining examples, shuffled with
seed 20261202: train 50, val 30, confirm 70, test 70 (fewer if the task has fewer examples; stated).
Optimizer: GEPA 0.1.4 `optimize`, task LM and reflection LM Haiku 5.5, `max_metric_calls=300`, `use_merge=False`,
other options default, run seeds 1, 2, 3.
Re-score: every candidate GEPA accepted in the `naive` R2 runs (and runs 4 to 6 if fewer than 40 accepted, quota
permitting) is scored against its parent on the 70 test cases x 3 fresh seed labels (210 pairs). Classification by
the case-clustered SE of the paired gain: replicate `>= +1 SE`, worse `<= -1 SE`, else noise. Report the three shares
with Wilson CIs and `n`, beside the AMS published 22% / 71% / remainder, which is not checked (their Finding 3 logs
are not public). Also report the ams-gate gate's verdict on each re-score.

## R2: GEPA naive versus GEPA with ams-gate (reported whatever the sign)

Same task, splits, LMs, `max_metric_calls` and run seeds as R1; 3 runs per arm. `naive`: GEPA's default acceptance.
`ams-gate`: GEPA's acceptance replaced by the ams-gate gate on the confirm split (fresh seed labels, defaults with
`max_pairs=70`). Per arm, mean over runs with CI: final held-out gain (GEPA's best candidate minus the seed instruction
on the 70 test cases x 3 seeds), edits kept, evals spent (GEPA metric calls plus gate calls, reported separately).

## H1: Harness² demo with the gate

`harness2-demo` (deterministic, no credentials) from `google-research/harness2` with the ams-gate hook on its adopt
step. Pass: the demo's own checks pass with the hook installed, and the gate's verdicts are logged in
`results/H1.json`.
