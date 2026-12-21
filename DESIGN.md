# ams-gate: design

Keep only the gains that replicate. `ams-gate` is the accept step for self-improving agent loops (GEPA, Harness²,
hill-climb, any shell eval loop). Given a parent, a child and an eval, it re-tests the pair on fresh (case, seed) pairs
the optimizer never saw, and returns a `Verdict`. Python 3.10+, stdlib + numpy, MIT.

Contracts (field lists, owners, golden vectors) live in `KERNEL/CONTRACTS.md`; code in `ams_gate/contracts.py`. This file
holds the method. Every claim here is checked by a test named in `.design-gate/CLAIMS.lock.md`.

## 1. Why

An optimizer that keeps the candidate with the best observed score is selecting on measurement error. The kept gain
is biased upward (the winner's curse; regression to the mean), and a stored best equal to the selection score raises
the bar for every later candidate. Psychometrics has the fix: decide on fresh data, report reliability, shrink the
observed gain toward the prior mean by Kelley's formula, and plan the number of cases and seeds from a G-study.

## 2. Gate

2.1 Input: `evaluate(candidate, case, seed) -> float` (live mode) or a list of `EvalRecord` (offline mode). Optional
`selection` records: the runs that picked the child. Selection records never enter a decision (I1). They give
`selection_gain` only, so the shrinkage `paired_gain / selection_gain` is visible.

2.2 Fresh pairs. Fresh seeds are disjoint from every selection seed and recorded in `Verdict.fresh_seeds` (I2); a caller seed
list that overlaps raises `ValueError`. Live mode schedules pairs case-major: every case once with the first fresh
seed (cases not in `selection` first, then the rest), then every case again with the next fresh seed, and so on. A
(case, seed) pair that occurs in `selection` is skipped. Offline mode reads the records with `split == "confirm"` in
file order and raises on any (case, seed) that also occurs with `split == "selection"`. Offline mode enforces I1 per (case, seed):
a deterministic eval may reuse a selection seed label on cases it never selected on; `fresh_seeds` records the
labels it used either way.

2.3 Paired gain. For pair i, `d_i = score(child) - score(parent)` on the same (case, seed). `paired_gain` is the mean
of d. `se` is the case-clustered standard error with the CR1 small-sample factor: with `C` distinct cases,
`se^2 = C / (C - 1) * sum_c (sum_{i in c} (d_i - mean))^2 / n^2`, which equals `sd/sqrt(n)` (ddof 1) when no case
repeats and stays honest when cases repeat across seeds. With fewer than 2 cases `se` is undefined and the gate refuses.
Rounding floor: a computed `se` at or below `64 * eps * max|d|` (eps the float64 machine epsilon) is float residue of
`d - mean`, not variance a float can resolve, and `se` is 0 (tied pairs, 2.5).

2.4 Decision, `min_gain` (default 0) and one-sided error `alpha` (default 0.05) per side:
- `ACCEPT`, `stop_reason` `lcb_above_min_gain`, when the lower bound exceeds `min_gain`;
- `REJECT`, `stop_reason` `ucb_below_min_gain`, when the upper bound falls below `min_gain`;
- `NOISE`, `stop_reason` `budget_exhausted`, when `max_pairs` is spent and neither holds.
The same strings apply in both modes; fixed mode decides once, at `max_pairs`.
`UNDISCRIMINATED` comes only from the counterfactual layer (section 4).

2.5 Bounds. `mode="sequential"` (the v0.1 default; v0.2 defaults to `mode="auto"`, section 8): the asymptotic confidence sequence of Waudby-Smith, Arbour, Sinha, Kennedy and
Ramdas (arXiv 2103.06476), two-sided at level `1 - 2 alpha`:
`mean_t +- se_t * sqrt(t) * sqrt( 2 (t r^2 + 1) / (t^2 r^2) * log( sqrt(t r^2 + 1) / (2 alpha) ) )`,
with `r^2 = (-2 log(2 alpha) + log(-2 log(2 alpha) + 1)) / t_star` and `t_star = max_pairs`. The gate looks after
every `batch` pairs (default 10) once `t >= min_pairs` (default 20), and stops at the first decision. `mode="fixed"`:
spend the horizon `n_max = min(max_pairs, fresh pairs available)`, then one Student-t bound with `C - 1` degrees of freedom (C distinct cases) at `alpha` per side (t quantile computed
in-house, no scipy). Fixed-mode power is analytic: `P(ACCEPT) = 1 - Phi(z_{1-alpha} - (delta - min_gain)/SE)`.
The sequential boundary is mapped to Student-t with `C - 1` degrees of freedom at the same tail probability, so
few sampled cases widen it. The horizon `n_max` depends only on counts (cases, seeds, offline rows), never on a score, so it is
fixed before the first pair is read; sequential mode looks up to the same `n_max`. A look with `se == 0` (all pairs tied) has bound `(-inf, inf)` in both modes: no decision,
and at `n_max` the verdict is `NOISE`. Deterministic 0/1 evals should use `mode="betting"` with `bounds`.

2.5b Betting bound. `mode="betting"` needs `bounds=(lo, hi)`, the range of one score (a `ValueError` without it, or
when any score falls outside it). Betting mode uses each case at most once (live mode: its first fresh seed; offline mode
raises on a repeated case), so pairs are case draws. Each paired difference lies in `[-(hi - lo), hi - lo]` and is rescaled to
`x_i = (d_i + R) / (2 R)` in [0, 1], `R = hi - lo`. The bound is the hedged-capital confidence sequence of
Waudby-Smith and Ramdas (JRSS-B 2024, Section 4.4, Theorem 3) with its tighter convex-combination form: for each
candidate mean m on a uniform grid of 1,001 points in [0, 1] including both endpoints (step 0.001), wealth
`M_t(m) = 0.5 prod (1 + lam+_i(m) (x_i - m)) + 0.5 prod (1 - lam-_i(m) (x_i - m))`, with
`lam+_i(m) = min(lt_i, c / m)` and `lam-_i(m) = min(lt_i, c / (1 - m))`, `c = 0.5`, and the predictable plug-in
`lt_i = sqrt(2 log(1 / alpha) / (sigma2_{i-1} i log(i + 1)))`, where `sigma2_{i-1}` uses only earlier pairs through
the running regularized estimates `mu_i = (0.5 + sum x) / (i + 1)`, `sigma2_i = (0.25 + sum_{j <= i} (x_j - mu_j)^2) / (i + 1)`
(the paper's defaults). The two-sided set at level `1 - 2 alpha` is `{m : M_t(m) < 1 / (2 alpha)}`, intersected with
the sets at every earlier look (the running intersection stays valid); its sup and inf, mapped back by
`d = 2 R m - R`, are `ci_high` and `ci_low`. It is a finite-sample, anytime-valid bound for any bounded scores (no
normal approximation, no `t_star`), so it holds at every look; the gate looks on the same `batch` and `min_pairs`
schedule as sequential mode and uses the same decision rule (2.4). `se` is still the clustered SE of 2.3 (it feeds
reliability only). Validity follows Theorem 3, which assumes a constant conditional mean. Two cases are covered:
pairs drawn i.i.d. from the case pool (the target is then the case-average gain), and, for any visit order, the
strong null that no case has a positive true gain (the upper wealth process at `d = 0` is then a nonnegative
supermartingale, so by Ville's inequality a false ACCEPT has probability at most `alpha`). With heterogeneous cases
visited in a fixed order the bound tracks the running average of per-pair conditional means, not the case average;
the exact fix is the without-replacement capital process (Waudby-Smith and Ramdas 2024, Section 5), which ams-gate
does not implement.

2.6 Reliability and Kelley shrinkage. `reliability = tau2 / (tau2 + se^2)` (1 when both are 0) and
`shrunk_gain = mu0 + reliability * (paired_gain - mu0)`, where `(mu0, tau2)` is the prior on true gains:
- `prior` given: from `ams_gate.prior_from(gains, ses)`, the method of moments over the loop's history of observed
  gains: `mu0 = mean(g)`, `tau2 = max(0, var(g) - mean(se^2))` with ddof 0, and `tau2 = 0` for fewer than 2 gains;
- else `plan` given: `mu0 = 0`, `tau2 = 2 sigma2_p` from the G-study;
- else self: `mu0 = 0`, `tau2 = max(0, paired_gain^2 - se^2)` (positive-part James-Stein on one contrast).
The source is recorded in `reliability_source`. Where the accept step owns the stored best (hill-climb), the host
stores the incumbent score plus the fresh `paired_gain`, never the selection score. GEPA keeps its own full-valset
score for each candidate in its pool, outside the accept step that I5 lets ams-gate replace; there each verdict, with
its fresh gain, goes to `on_verdict` (stderr by default) and the module's `verdicts` list, labeled by iteration and
parent, and GEPA's pool score stays GEPA's own. Decisions do not use shrinkage: the frequentist bound alone decides, so I4 holds.

## 3. Plan (G-study and D-study)

3.1 Pilot data: at least two candidates scored on the same balanced cells, design `p x (s:c)`: `n_c` cases, `n_s`
seeds nested in each case, every candidate on every cell.

3.2 G-study: ANOVA mean squares with expected mean squares (Brennan 2001):
`MS_p = e + n_s pc + n_c n_s p`; `MS_c = e + n_p s:c + n_s pc + n_p n_s c`; `MS_s:c = e + n_p s:c`;
`MS_pc = e + n_s pc`; `MS_ps:c = e`. Solve for `sigma2_{p, c, s:c, pc, ps:c,e}`; report raw estimates and use
negatives clipped to 0.

3.3 D-study for `n_c'` cases and `n_s'` seeds per case: paired-gain `SE^2 = 2 (sigma2_pc / n_c' + sigma2_ps:c,e /
(n_c' n_s'))`; relative G coefficient `sigma2_p / (sigma2_p + sigma2_pc / n_c' + sigma2_ps:c,e / (n_c' n_s'))`.
Given `min_effect`, `alpha`, `power`: for each `n_s'` in (1, 2, 3, 5) the smallest `n_c'` with
`SE <= min_effect / (z_{1-alpha} + z_{power})`; pick the fewest evals `2 n_c' n_s'`, ties to fewer seeds. With an unlimited case pool one seed always wins
(the `pc` term only shrinks with cases), so `max_cases` (default none) caps `n_c'`; seeds then pay off, and `n_s'`
ranges over (1, 2, 3, 5, 10). When no option meets the target under the cap, `plan` raises `ValueError` naming the
smallest achievable SE. Stopping-time
predictions come from `predict()`, which runs the actual gate on synthetic rows (DESIGN-V02 7.3); v0.1.0's
deterministic boundary-crossing predictor is removed (DESIGN-V02 7.1).

## 4. Counterfactual and placebo

4.1 Flip one fact. An edit states its rule and the strongest rival consistent with the evidence it was selected on.
The spec gives a base case and the one fact whose flip makes the rule and the rival disagree. The oracle (hidden
rule, or an oracle command) scores the edited agent on the flipped case. The edit passes when its output matches the
oracle where rule and rival disagree.

4.2 Placebo, two forms. (a) Placebo edit: the edit's surface with its load-bearing part removed; the edit passes when
it beats its placebo under the gate (section 2) on the same fresh pairs (`placebo_gate`). (b) Placebo flip: flip a
fact neither rule uses; if the agent's output moves at all, the probe has `placebo_passed` True: the agent reacts
to surface, so the probe cannot tell mechanism from surface.

4.3 `ams_gate.counterfactual.discriminate(verdict, cf)` returns the verdict unchanged unless it is `ACCEPT` and the
flip failed (`flip_failed`), a placebo flip passed too (`placebo_matched`), or no probe could discriminate
(`no_discriminating_probe`); then `UNDISCRIMINATED`.

## 5. Integrations and install

5.1 Each host hook replaces exactly one function or method of the host, its accept step, and nothing else (I5).
`patch()` and `unpatch()` are idempotent; `unpatch()` restores the original object.
- GEPA (`gepa==0.1.4`): the step that admits a proposed candidate after it beats its parent on the minibatch.
- Harness² (`google-research/harness2`): the step that adopts a probed harness.
- hill-climb style loops: no upstream package; `ams_gate.integrations.hillclimb.confirm_win(...)` is the call a loop
  makes on a WIN.

5.2 Installer. `ams-gate doctor <repo>` detects the agent harness by files (`.claude/`, `CLAUDE.md`, `AGENTS.md`,
`.codex/`, `opencode.json`, `.cursor/rules/`) and known accept steps, and prints a plan. `ams-gate init` writes only
additive files, backs up any file it modifies to `.ams-gate/backup/<ts>/`, refuses to overwrite a file whose hash it did
not write, and records an `InstallManifest` at `.ams-gate/manifest.json`. `ams-gate uninstall` restores every file byte for
byte. `ams-gate selftest` runs the golden vectors through the installed package: it must REJECT or NOISE the null edit,
ACCEPT the +3 SE edit and REJECT the selection-only winner, else exit non-zero.

## 6. Evidence

Pre-registered in `bench/STATEMENT.md` (frozen, hashed into every results file) before any arm runs: N0 null, K1
known answer, S1 optimizer simulation, CF1 counterfactual, R1 replication of AMS Finding 3's protocol, R2 GEPA naive vs
GEPA with ams-gate, H1 Harness² demo. Every number in `README.md`, `docs/BENCHMARKS.md`, `site/writeup.md` and the
`docs/assets/` figures is rendered from `results/*.json` (I6).

## 8. v0.2.0: mode "auto" (the default)

From v0.2.0, `gate()` and `ams-gate run` default to `mode="auto"`: a fixed-horizon gate routed by outcome type (exact
McNemar with completion certificates for binary scores, betting e-processes for bounded scores, clustered Student-t
for unbounded scores), a futility e-process, a parent-score cache, a planner that simulates the gate, a
median-unbiased `stored_gain`, and a generic G/D-study with strata. The method and its claims are in `DESIGN-V02.md`.
Sections 2 to 6 above stay the method of the explicit v0.1 modes (`sequential`, `fixed`, `betting`), which return
the v0.1.0 verdicts and JSON key set unchanged.

## 9. Judge Calibration, Multi-Trial Reliability, and Multiplicity Rigor

- **Judge calibration (`ams_gate/stats/judge_cal.py`, CLI `ams-gate judge-cal`):** pure Python stdlib module.
  Computes judge sensitivity (`q1 = TPR`) and specificity (`q0 = TNR`) on human-labeled calibration sets `(m1, m0)`,
  failing closed (`CalibrationError`) when `q0 + q1 <= 1` or below configurable floors (default `0.80` on both).
  Provides Rogan-Gladen point estimates with Lang-Reiczigel finite-sample confidence intervals, Lee et al. Proposition
  5.2 adaptive calibration allocation, Proposition 6.1 variance-superiority and switching-value flags (`switch_to_human`
  when `q1 < 0.80`, `q0 < 0.80`, `q0 + q1 < 1.60`, or CI width exceeds human-only Wilson CI width at budget `m`),
  PPI++ power-tuned mean estimation for target-drawn labeled sets without conditional-invariance assumptions,
  regime selection (`rogan-gladen` vs `ppi` vs `human-only`), binary Cohen's kappa, nominal and ordinal Krippendorff's
  alpha, repeated-run pairwise flip rate, and Kish effective vote count `N_eff` (flagging panel collapse below 3
  effective votes).
- **Multi-trial reliability (`ams_gate/stats/reliability.py`):** pure Python stdlib over `EvalRecord` matrices or
  `(n, c)` sequences. Computes exact unbiased `pass@k` (`1 - C(n-c, k)/C(n, k)`), exact unbiased `pass^k`
  (`C(c, k)/C(n, k)`), plug-in task-averaged `pass^k`, the 2-number consistent-pass vs stochastic task share split,
  and Rabanser et al. outcome consistency and predictability summaries. Fails closed on invalid `(n, c, k)`.
- **Parity and multiplicity controls (`ams_gate/stats/core.py`):** exact paired Wilcoxon TOST (`wilcoxon_tost`,
  returning `BETTER`, `WORSE`, `PARITY`, or `INCONCLUSIVE` with `(1 - 2*alpha)` Hodges-Lehmann CI), step-down
  `holm(pvals)`, and step-up `benjamini_hochberg(pvals)` with fail-closed validation on non-finite or out-of-range inputs.

## 7. Out of scope

No orchestration engine, router, UI or memory system. No claim that AMS's published 22% is checked: their Finding 3
logs are not public. No hand-written number in any report.
