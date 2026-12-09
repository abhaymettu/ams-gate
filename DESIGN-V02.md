# ams-gate v0.2.0: design of `mode="auto"`

Status: the v0.2.0 method, implemented in `ams_gate/auto/` and reached through `gate(..., mode="auto")` (the default)
and `ams-gate run`. `DESIGN.md` sections 1 to 7 stay the method of the v0.1 modes (`sequential`, `fixed`, `betting`),
which v0.2.0 keeps unchanged; "DESIGN 2.3" below means that file. Numbers marked **v0.1.0** are read from
`results/*.json` of v0.1.0 (git tag `v0.1.0`). The evidence arms and their pass bars are pre-registered in
`bench/STATEMENT.md`. Every claim here is checked by a test named in `.design-gate/CLAIMS.lock.md`.

## 0. Goal and premises

**Goal question.** What does a loop author need from the accept step? A keep/drop call whose false-keep rate is
provably at most alpha. It should catch most real gains at the effect size they care about, spend as few eval calls
as possible on the edits that do nothing (most of them), and need no statistics input from them. The readers are the
maintainers and loop authors (GEPA, hill-climb, Claude Code loops, JSONL
eval runners).

**Premises** (each checked in this lane, source in brackets):

- P1. Most gated edits are null or harmful. In v0.1.0 R2, 24 of 31 gates ended NOISE at the 70-pair cap, and those
  24 used 1,680 of 2,030 pairs [results/logs/R2/gate_verdicts.jsonl]. S1 plants 85% null edits [bench/STATEMENT.md].
  So gate cost is set by the null edits.
- P2. Anytime-valid bounds lose power at a fixed cap. v0.1.0 K1, normal, sigma 1, k = 3: fixed ACCEPT 0.908,
  sequential 0.667 [K1.json]. Bernoulli, k = 3: betting 0.282, sequential 0.341 [K1.json]. An exact fixed-horizon test
  has more power at the same cap, because it spends no alpha on peeking.
- P3. HybridCertified (Chen and Li 2026, arXiv 2611.41071) is a **fixed-horizon** exact one-sided McNemar test
  (Def. 3.1, eq. 4) with deterministic completion certificates (Prop. 3.5, Alg. 1). It is not anytime-valid, and it
  does not blend finite-sample and asymptotic bounds. Its 2x pair dividend comes from reusing the selection panel S,
  and that reuse is proven (Thm. 3.3) only for potential children preassigned independently of S. Prop. A.4 gives an
  exact counterexample (false-upgrade probability 0.0530 > 0.05 at n = 19) when the child is chosen by its score on S.
  In ams-gate the child is chosen on the selection minibatch, so selection-panel reuse is out.
- P4. Fresh-data confirmation of a single selected winner removes selection bias in the decision. The reported gain of
  an accepted edit is still biased upward by the gate's own threshold (Hu 2026, arXiv 2610.09239; Xu 2026,
  arXiv 2611.22227; extract `lit/winners-curse-extract.md`).
- P5. There is no finite-sample, variance-adaptive confidence sequence for unbounded data without a known variance
  or tail bound (Ramdas et al. 2023, arXiv 2210.01948, line 1451; Howard et al. 2021, arXiv 1810.08240). The
  asymptotic CS of Waudby-Smith et al. (arXiv 2103.06476, Thm. 2.2: iid, finite variance) is the honest fallback.
- P6. The K1 planner miss is an estimand error, not a variance error (section 7.1).

## 1. What v0.2.0 changes, in one table

| Area | v0.1.0 | v0.2.0 | Evidence |
|---|---|---|---|
| Default test | anytime CS (asymptotic), looks every 10 | fixed horizon n from the planner; exact McNemar for binary, clustered t otherwise | P2; sections 4, 5 |
| Early stop | CS crossing | completion certificates (decision-preserving) + futility e-process | Chen Prop. 3.5; section 4.3 |
| Null-edit cost | 197.5 to 198.0 mean pairs of 200 (N0 sequential) | N0-v2 measures it | STATEMENT |
| Power at the planned effect | 0.667 (normal k = 3), 0.282 (Bernoulli betting k = 3) | K1-v2 measures it | STATEMENT |
| Calls per pair | 2 | 1 for every cached parent row (section 6) | R2 log upper bound: 1,490 of 4,060 calls |
| Verdicts | ACCEPT, REJECT, NOISE, UNDISCRIMINATED | + FUTILE; KEEP_SAMPLING is the non-terminal step state; ERROR is the terminal status of a gate stopped by a contract or eval failure (no decision) | section 3 |
| Planner | deterministic boundary crossing (166 vs 110 miss) | seeded simulation of the actual gate; exact binary power | section 7 |
| Stored gain on ACCEPT | fresh `paired_gain` (biased by the accept threshold) | conditional median-unbiased `stored_gain` | section 8 |
| G-study | `p x (s:c)` only | balanced crossed/nested engine, strata, judges, cost-optimal allocation | section 10 |
| Replay parity | sims ran on older commits (d4cd727, fa1ca10) | code-tree hash in every result; `make verify` refuses drift | section 13 |

## 2. Amendments made at build time (before any v0.2.0 arm)

1. Rows are distinct confirm cases visited in a seeded permutation (4.2). The proposal's packet table said "with
   replacement"; 4.2 and the referee's S1 measurement decide it: without replacement.
2. Module layout (3.1).
3. Design-time numbers from the proposal lane are omitted here; the pre-registered arms measure the shipped code.

## 3. Architecture

One entry point, `gate(...)`, and its incremental form `Gate.step(records) -> State`. Routing is a pure function of
the declared outcome type and `min_gain`. The bound code stays one function per bound (v0.1.0 `BOUNDS` registry).

```
                 outcome type (declared, else inferred: 4.1)
                 |
     binary {0,1}, min_gain = 0 --------> EXACT: one-sided exact McNemar at horizon n
     |                                     + completion certificates + betting futility
     binary, min_gain > 0 --------------> BET-FIXED: betting mixture e-processes, ACCEPT/REJECT
     |                                     at 1/alpha (finite-sample), + betting futility
     bounded [lo, hi], not binary ------> BET-FIXED (finite-sample; section 4.5)
     |
     unbounded -------------------------> T: clustered Student-t at horizon n (asymptotic)
                                           + asymptotic-CS futility (asymptotic); contract warning
     explicit mode="sequential"|"betting"|"fixed": v0.1.0 behaviour, unchanged
```

### 3.1 Module layout

- `ams_gate/auto/exact.py`: exact McNemar tails, cutoffs, certificates, exact power `pi_n`, MDE (4.3, 7.2).
- `ams_gate/auto/emix.py`: constant-bet mixture e-processes (futility 4.4, BET-FIXED 4.5) and their curtailment.
- `ams_gate/auto/tpath.py`: T endpoint and asymptotic-CS futility (5).
- `ams_gate/auto/engine.py`: `route()`, `Gate`, `State`, the per-look precedence; `gate(mode="auto")` calls it.
- `ams_gate/auto/cache.py`: parent streams, the cache file, I7 checks, rotation (6).
- `ams_gate/auto/planner.py`: horizon, `predict()` by running `Gate` on synthetic rows, zero-config MDE (7).
- `ams_gate/auto/estimates.py`: `stored_gain` (8). `ams_gate/auto/many.py`: `gate_many` and the ledger (9).
- `ams_gate/stats/gtheory.py`: generic balanced G/D engine, strata, allocation, held-out check (10).
- `ams_gate/parity.py`: `code_tree` and the replay-parity check (13).

State machine (one gate):

```
KEEP_SAMPLING --(certificate: ACCEPT certain)-----------> ACCEPT
KEEP_SAMPLING --(certificate: REJECT certain)-----------> REJECT
KEEP_SAMPLING --(futility e-process >= 1/alpha_f)-------> FUTILE
KEEP_SAMPLING --(certificate: neither can happen)-------> NOISE
KEEP_SAMPLING --(t = n: endpoint rule)------------------> ACCEPT | REJECT | NOISE
KEEP_SAMPLING --(host budget cut before n)--------------> NOISE   (never ACCEPT: the endpoint was not reached)
ACCEPT --(counterfactual layer: flip fails or placebo matches)--> UNDISCRIMINATED
```

Precedence at one look: ACCEPT certain, then REJECT certain, then FUTILE, then NOISE certain. FUTILE never overrides
a certain ACCEPT: if every completion accepts, the endpoint test has already decided.

Defaults: `alpha = 0.05` (false ACCEPT), `alpha_f = 0.20` (false FUTILE at the planned effect, the usual beta for
80% power), `min_gain = 0`, `power = 0.8`, `max_pairs = 200` (hard budget cap), look after every completed pair.

**Invariants carried from v0.1.0 (KERNEL/INVARIANTS.md):** I1 (selection records never enter a decision), I2 (fresh
rows disjoint from selection rows, recorded), I4 (shrinkage never decides), I5 (one host function patched), I6
(report numbers rendered from results). **New:** I7 parent-cache eligibility (section 6), I8 replay parity (section
13), I9 a horizon is fixed before the first confirm row is drawn, from data disjoint from the rows the gate will use
(including cached parent rows), and is never extended in the same gate.

## 4. Binary path (EXACT)

### 4.1 Outcome type

The type is fixed before any gate, never inferred from a gate's own scores. Sources, in order: `bool` scores; an
eval returning `{"score": v, "type": ..., "bounds": [lo, hi]}`; a host adapter's declaration; `outcome` in
`.ams-gate/config.json`. An `outcome=` (or `bounds=`) argument to `gate()` is a host adapter's declaration, so a
`bool` or typed-dict return outranks it. `ams-gate init` and `ams-gate plan` write that field once. They propose `binary` when at
least 50 pilot or history scores are all in {0, 1}, and record `type_source = "pilot"`. Undeclared numeric scores go
to T (unbounded). Inferring binary from numeric 0/1 inside a gate is refused: a score that is rarely large (for
example 100 w.p. 0.005, else 0) passes 200 rows as {0, 1} with probability 0.367 and breaks EXACT's null (referee
M1). A score outside the declared type raises `ContractError`; a `bool` score in a gate not routed binary is outside
it, and so is a malformed declaration (an unknown `type`, `bounded` without bounds, or bounds that are not finite
with lo < hi). The gate then ends with `verdict = "ERROR"`
(`stop_reason` `contract_error`), a status that carries no decision, and it never switches tests mid-gate. The
eval's form is read on the first row of the gate's uncached schedule (the seeded case permutation and the first
caller seed label) before the route is fixed: the type sniff, which counts against `budget` and scores both the parent
and the child live. A declared type is checked in full (route, plan, horizon) before that first call. Parent and child
declaring different types or bounds on that row, or an `EvalError` on it (from CLI `--eval` or raised explicitly by a
Python callable), end the gate `ERROR` the same way, even when the pool is too small for the default route; ordinary
unexpected Python exceptions from a user callable propagate rather than being swallowed.

### 4.2 Rows

Row i is a **distinct** confirm case, one seed: the stream visits the eligible confirm pool in a seeded uniform random
permutation (section 6), never repeats a case, and never reads scores. The confirm split is an iid sample of cases
from the task population, case-disjoint from every selection record of the parent and the child (case-level, not
(case, seed)). So the rows are iid draws from the population, and the target is the population gain
`Delta = E[C - P]` that held-out evaluation measures. EXACT needs `n <= eligible pool`. The planner caps n there, and
a host that needs more rows than distinct cases goes to T (clustered). Score `x_i = C_i - P_i` in {-1, 0, 1}.
Repairs `b = #{x_i = 1}`, regressions `c = #{x_i = -1}`, discordances `m = b + c`.

Why not with replacement: repeated cases inflate the variance of the sum by about `1 + (n - 1)/M` whenever case
effects exist. The referee measured null false-ACCEPT 0.0996 at `M = n = 70` with replacement versus 0.0367 without
(deterministic Bernoulli(0.5) cases, 50,000 gates; REVIEW-NEON S1).

### 4.3 Endpoint test and certificates

Full-tail p-values (Chen and Li eq. 4), exact in integer arithmetic:

```
p_acc(b, c) = 2^-(b+c) * sum_{r=b}^{b+c} C(b+c, r),   p_acc(0, 0) = 1
p_rej(b, c) = p_acc(c, b)
```

At the horizon n: ACCEPT iff `p_acc(b, c) <= alpha`; REJECT iff `p_rej(b, c) <= alpha`; otherwise NOISE. For
`alpha < 1/2` both cannot hold, because `p_acc(b, c) + p_rej(b, c) >= 1`.

Certificates at a prefix with `f = n - t` rows left (Prop. 3.5, fresh-only form, since `u0 = u1 = 0` with no reused
selection rows):

```
ACCEPT certain    iff p_acc(b, c + f) <= alpha
ACCEPT impossible iff p_acc(b + f, c) >  alpha
REJECT certain    iff p_rej(b + f, c) <= alpha        (that is, p_acc(c, b + f) <= alpha)
REJECT impossible iff p_rej(b, c + f) >  alpha
NOISE certain     iff ACCEPT impossible and REJECT impossible
```

`p_acc` is nonincreasing in b and nondecreasing in c (Chen App. A.4), so these extremes are attained, and every
returned action equals the endpoint action on the same complete stream.

**Validity.** Thm. 3.2: for a fixed pair on iid rows with `q+ <= q-` (equivalently `Delta <= 0`),
`Pr(ACCEPT) <= alpha`. Certificates preserve the endpoint action. Futility stops only remove ACCEPT paths. So the
false-ACCEPT probability of the whole procedure is at most alpha, finite-sample, for every discordance rate.
Chen and Li Table 3 gives the exact null maxima at fixed n: 4.0488% at n = 256 and 4.1272% at n = 295.

### 4.4 Futility e-process (shared by EXACT, BET-FIXED and bounded T)

**Observation unit: one completed case.** The process updates once per distinct case, on that case's mean paired
difference over its seeds. Distinct cases are iid, while seeds of one case are not (with `n_s > 1`, a per-row update
gave false-FUTILE 0.64 to 0.69 against `alpha_f = 0.20`; REVIEW-NEON S3). The scheduler is case-major, so a case's
seeds complete together. Rescale a case-mean difference to `x = (d + R) / (2R)` in [0, 1], where `R = hi - lo`
(R = 1 for binary). The
futility null is `H_f: E[d] >= min_effect`, that is `E[x] >= m1` with `m1 = (min_effect + R) / (2R)`. The process
is a uniform mixture of K = 8 constant-bet capital processes:

```
F_t = (1/8) * sum_k prod_{i<=t} (1 - lam_k (x_i - m1)),   lam_k = rho_k / (1 - m1),
rho = (0.05, 0.1, 0.2, 0.3, 0.45, 0.6, 0.8, 0.95)
FUTILE when F_t >= 1/alpha_f
```

Each product is nonnegative because `rho_k < 1`. Under `H_f` it is a test supermartingale (Waudby-Smith and Ramdas
2024, eq. 23 and Prop. 3, the composite supermartingale form), and an average of test supermartingales is one too. Ville's
inequality gives `Pr(sup_t F_t >= 1/alpha_f) <= alpha_f` for every true `Delta >= min_effect`, finite-sample, at
every stopping time. The constant-bet mixture needs no variance plug-in and no tuning to n or alpha. The same
construction with `+lam_k (x_i - m0)` and `lam_k = rho_k / m0` is the BET-FIXED ACCEPT process for
`H0: E[x] <= m0`, `m0 = (min_gain + R) / (2R)`.

Futility runs only when `min_effect > min_gain`, else `ValueError`. Default `min_effect` = the planner's MDE at the
horizon (section 7.3), so it needs no user input. With no frozen plan (cold start, 7.4), futility is off: the
gate runs to its horizon or a certificate.

### 4.5 BET-FIXED (bounded non-binary scores; binary with `min_gain > 0`)

Used where no exact fixed-n test exists. For binary with `min_gain > 0`, `H0: Delta <= min_gain` is not a statement
about the repair share, so McNemar does not apply. For bounded non-binary scores, the T route's CLT fails on skewed
differences: the referee measured null false-ACCEPT 0.0660 on U3 (`1/7 - Beta(0.5, 3)`, n = 200), more than 5 MC SE
above 0.05436 (REVIEW-NEON S6). Validity beats power, so bounded non-binary scores route here directly, and no route
switch is left to the benchmark.

Per completed case, with `x` the rescaled case-mean difference (4.4):

```
m0 = (min_gain + R) / (2R)
A_t = (1/8) sum_k prod_{i<=t} (1 + (rho_k / m0)       (x_i - m0))     ACCEPT when A_t >= 1/alpha
J_t = (1/8) sum_k prod_{i<=t} (1 - (rho_k / (1 - m0)) (x_i - m0))     REJECT when J_t >= 1/alpha
F_t as in 4.4                                                          FUTILE when F_t >= 1/alpha_f
```

Precedence at one look: ACCEPT, REJECT, FUTILE (a crossing of A and J at the same look cannot happen at
`alpha < 1/2`, because `A_t` and `J_t` move in opposite directions on every row). Horizon curtailment: with `f` cases
left, ACCEPT is impossible when even `x = 1` on every remaining case cannot lift `A` to `1/alpha`; REJECT is
impossible when `x = 0` on every remaining case cannot lift `J` to `1/alpha`. Both impossible: stop NOISE. That is
decision-preserving because each component product is monotone in each `x`. Validity: `A_t` is a test
supermartingale under `H0: E[x | past] <= m0` (Prop. 3), so `Pr(ACCEPT) <= alpha` at every stopping time,
finite-sample. Horizon and MDE: by simulation of this procedure (7.2, 7.3), since no closed-form power exists. The
planner reports the power cost against T.

## 5. Unbounded path (T)

### 5.1 Endpoint

At the horizon: the v0.1.0 `student_t` bound verbatim. That is the CR1 case-clustered SE (DESIGN 2.3) and Student-t
with `C - 1` df at alpha per side. ACCEPT iff `mean - t_{1-alpha, C-1} * se > min_gain`; REJECT iff
`mean + t * se < min_gain`. The guarantee is asymptotic (CLT for the clustered mean). v0.1.0 N0 fixed cells:
0.0489 (normal) and 0.0459 (Bernoulli) at n = 200 [N0.json].

### 5.2 Futility

- The one-sided asymptotic CS of Waudby-Smith et al. 2021, Prop. B.1 (App. B.1), on per-case mean differences
  (4.4's observation unit): `UCB_t = mean_t + sd_t * sqrt( 2 (t rho^2 + 1) / (t^2 rho^2) * log( (1 + sqrt(t rho^2 + 1))
  / (2 alpha_f) ) )`, `rho^2` tuned to `t_star = n` as in v0.1.0, mapped to Student-t with `C - 1` df by
  `cluster_critical`. The extra `1 +` inside the log is Prop. B.1's form; v0.1.0's two-sided `cs_radius_factor`
  lacks it (referee M4).
  FUTILE when `mean_t + radius_t < min_effect`, looked at from `t = 20` with `C >= 10` (an asymptotic bound is not
  trusted on fewer rows). The guarantee is asymptotic. The verdict carries
  `guarantee = "asymptotic"` and the contract text: "iid rows, finite variance; heavy tails or strong skew can push
  the false-futility rate above alpha_f".

### 5.3 Minimum size

The T path needs `C >= 10` distinct cases at the horizon, else `ValueError` naming the bound. EXACT has no minimum:
`p(0, 0) = 1` simply cannot accept.

## 6. Parent-score cache (the 2x dividend without selection-panel reuse)

Each incumbent P owns a **parent stream**: a seeded sequence of iid rows `(case_j, seed_j)`, `j = 1, 2, ...`. The
seed labels are unique to the stream, `seed_j = H(P.id, j)` with H a fixed 63-bit hash. Every child gated against P
consumes the same stream from `j = 1`. P's score on row j is computed once and cached in
`.ams-gate/cache/<eval_config_sha>/<P.id>.jsonl`. Each child is scored fresh on every row it uses.

**I7 (eligibility).** A cached parent score enters a gate only if all of these hold. (a) Its (case, seed) occurs in
no selection record of P or of the child. (b) Its seed label belongs to P's own stream, so it is never a row from a
gate in which P was the child (P's own acceptance rows are never reused). (c) `eval_config_sha` matches: the hash of
the eval command or callable identity, scorer version and executor flags. (d) The row was drawn by the stream RNG,
never chosen by score.

**Scope.** The cache is on only for the EXACT route, and only in hooked loops (GEPA, hill-climb `confirm_win`,
`gate_many`), whose host sees one bit per gate: ACCEPT or not. The route counts, not how binary was declared: a
`bool` or typed-dict eval return turns the cache on like `outcome="binary"`. Hill-climb `confirm_win` needs the
incumbent's identity for its stream: it has it when the loop passes `parent=` (the object) or `parent_id=`. Called
with labels only, it cannot tell one incumbent from the next, one stream would mix their scores, and it runs uncached. The Harness² hook runs with the cache off: it writes
the full verdict into `selection.json`, which the host can read. `ams-gate run` and agentic loops that
read full verdicts run with the cache off by default. **Rotation:** after any ACCEPT of a child of P, P's stream is
re-seeded (new stream id, new rows), so later siblings never condition on an accepting gate over the same rows.
`eval_config_sha` also hashes the confirm pool (referee M3); a hook whose case names do not identify the confirm
examples (GEPA's `confirm:<i>`) adds a hash of the confirm split's content to the eval identity. On the cached EXACT
route the type-sniff row (4.1: first caller seed label, parent scored live and never cached, since it is not a stream
row) opens the schedule, and the stream's rows over the other cases follow; on those rows the stream's own seed
labels replace caller `seeds` (I7 b). The stream's permutation does not depend on the sniffed case, so the rows stay
a uniform draw of distinct cases. Every other route uses the caller's seeds on every row. A cached parent score is
read only once the route is EXACT: the type sniff never reads the cache. The cache holds EXACT scores only, so a
cached entry outside {0, 1} fails I7 and the row is scored live. The verdict
ledger records `in_contract`: true for an uncached gate, or for a cached gate in a hooked loop that rotates on ACCEPT;
`gate(..., cache=True)` called directly outside a hook logs false.

**Validity.** (1) One gate: the rows are iid draws independent of the child, and P's cached scores are P's potential
outcomes on them, so 4.3 applies verbatim: `Pr(false ACCEPT) <= alpha`. (2) A sibling gated after earlier siblings on
the same stream did not accept. Fix the drawn cases and the children's scores. P's per-row scores are then
independent across rows. The EXACT ACCEPT indicator (endpoint, certificates and futility together) is nonincreasing
in every parent score, and "no earlier sibling accepted" is nondecreasing in them. Harris's inequality for product
measures (the association step of Chen and Li Prop. A.1) gives `Pr(A_j, E | cases, children) <= Pr(A_j | ...)
Pr(E | ...)`. Integrating over children, who are independent given the cases, leaves a covariance through the drawn
case set only. That residual is not proven here. N0-v2 cells L1 to L3 test it (`bench/STATEMENT.md`). (3) Outside this
contract the guarantee fails, and the referee's counterexamples show it: retrying siblings only after a near-miss
`paired_gain` gave `Pr(A_2 | gated) = 0.110` (T route) and 0.0568 (EXACT, n = 70); choosing a parent by its first
gate's gain gave 0.079 (REVIEW-NEON S2). Hence bit-only feedback, rotation, and no cache on T, whose ACCEPT is not
monotone in parent scores.

**Cost.** The first sibling pays 2 calls per row. Later siblings pay 1 call per row on the prefix already cached,
and 2 beyond it. v0.1.0 R2 upper bound: 1,490 of 4,060 gate calls repeated a parent label already scored in an
earlier sibling gate of the same run [gate_verdicts.jsonl]. That is an upper bound, because v0.1.0 drew fresh seed
labels per gate. R2-v2 replays it (`bench/STATEMENT.md`).

**Stochastic decoders.** A cached score is one draw of P's output on that row. That is exactly the iid-row
semantics. The parent is not re-sampled per sibling.

## 7. Planner

### 7.1 The K1 miss, diagnosed (`analysis/k1_diagnose.py`)

v0.1.0 `predicted_sequential_pairs` returns the smallest t at which the boundary radius drops below `min_effect`.
That is the time the **mean path** crosses the boundary. The K1 bar compared it with the median stopping pair among
**ACCEPTed** gates, a first-passage quantity conditioned on early positive fluctuations. Three facts:

1. Estimand mismatch (main cause). Monte Carlo on the current gate (20,000 gates, k = 3, sigma = 1) gives
   `P(ACCEPT) = 0.668`, median stop | ACCEPT = 120, unconditional median 150, mean 144.3. The mean-path crossing
   with the true sd is 171. Conditioning on ACCEPT moves the median about 50 pairs earlier.
2. `t_star` mismatch. `plan()` passes `t_star = max_pairs = n_cases * n_seeds = 135` (its own D-study budget),
   while K1 gated with `t_star = 200`. That leaves the crossing almost unchanged (171 at either), but it makes the
   predictor describe a different procedure from the one being run.
3. Grid coarseness. On the 10-pair look grid, `P(stop <= 110 | ACCEPT) = 0.500` (Monte Carlo). So the median sits
   on a step edge and flips between 110 and 120 with Monte Carlo noise. K1's 110 and this lane's 120 agree.
   Variance calibration is not the cause: the pilot sd was 0.988 against a true 1.0.

A recursive-numerical-integration predictor with the true sd (Armitage-McPherson-Rowe recursion on the look grid)
matches the Monte Carlo at `P(ACCEPT)` 0.663 versus 0.668, with sup CDF gap 0.031. The gap comes from the sample-sd
noise that the recursion ignores.

**Fix.** Delete `predicted_sequential_pairs`. The planner predicts by **simulating the actual gate**: same code
path, same horizon, same looks, same futility, same cache accounting, on synthetic pairs drawn from the fitted model.
It reports distributions, never a single crossing time. Estimand drift becomes impossible because the predictor
calls the gate.

### 7.2 Horizon

- EXACT: the smallest n in [10, max_pairs] with exact power `pi_n(min_effect, d_hat; alpha) >= power`, where
  (Chen and Li eq. 8)
  `pi_n(Delta, d; tau) = sum_{m=0}^{n} C(n, m) d^m (1-d)^{n-m} Pr{Bin(m, theta) >= k_tau(m)}`,
  `theta = (d + Delta) / (2d)`, and `k_tau(m)` is the smallest repair count with full tail at most tau, or m + 1.
  `d_hat` is the pooled discordance rate (7.4). The futility loss is then measured by simulation (7.3) and
  reported, not folded into n.
- T: n_cases and n_seeds from the D-study (section 10) with
  `SE <= (min_effect - min_gain) / (z_{1-alpha} + z_power)`: the fewest rows that reach it within `max_pairs` rows
  and the eligible pool of cases, else (cap binding) the design with the smallest SE inside both caps. Then checked
  by simulation: the plan reports `sim_power`, P(ACCEPT) at min_effect from running the gate on the plan's law.
- If the cap binds, n = max_pairs and the plan reports the achieved power.

### 7.3 Prediction and the zero-config MDE

`predict(plan, deltas=(-m, 0, m, 2m), R=2000, seed)` returns, per Delta: P(ACCEPT), P(REJECT), P(FUTILE), P(NOISE),
E[pairs], E[calls] (with the cache share of the plan), the 10/50/90% quantiles of pairs, and the CDF of pairs given
ACCEPT. Synthetic law: binary uses the three-point law `q+ = (d + Delta)/2`, `q- = (d - Delta)/2`. T uses Gaussian
pairs with the D-study variance, clustered by case when `n_seeds > 1`.

Zero-config `min_effect` (no user input): the MDE at the horizon. For EXACT, the smallest Delta with
`pi_n(Delta, d_hat) >= power` (bisection, monotone in Delta). For T, `(z_{1-alpha} + z_power) * SE_n`. Futility
then means "this edit cannot reach the smallest effect this budget can detect".

### 7.4 Where pilot data comes from, zero-config

In order: (1) an explicit pilot (`ams-gate plan pilot.jsonl`, balanced, v0.1.0 format); (2) the loop's own history,
whenever the gate has a `state_dir` (`ams-gate run` and `gate_many` always; a hooked loop passes `state_dir` in its gate
keyword arguments, else each hooked gate is a cold start), which is the paired rows of the last <= 20 completed gates
in `<state_dir>/log/`, pooled, **restricted to gates of
earlier parents**. The plan (horizon, MDE) is frozen when P becomes incumbent and is used for every sibling gate
against P. Otherwise a sibling's horizon would be chosen from rows whose cached parent scores that sibling reuses, and
the horizon would no longer be fixed independently of the test's own data (I9). (3) A cold start with no
history: n = min(max_pairs, eligible pool), futility off (4.4: no MDE is computed from the gate's own rows), and the
gate labelled `plan_source = "cold"`. The cold gate's boundaries then depend on no gate data at all, so its
false-ACCEPT and false-FUTILE rates are those of the fixed-horizon test; N0-v2 reports B1-cold's FUTILE rate at
`Delta = mde` (zero by construction).

## 8. Reported estimates

- `paired_gain`, `se`, `ci_low/ci_high`: as v0.1.0, from the rows used.
- `stored_gain` (new; what a host adds to the incumbent's stored score on ACCEPT). The accept threshold selects
  large `paired_gain` (P4), so the gate reports `stored_gain = max(min_gain, mu_hat)`, where `mu_hat` is the
  conditional median-unbiased estimate solving, in log space with v0.1.0's `_log_norm_sf`,
  `log_sf((g - mu)/se) - log_sf((c - mu)/se) = -log 2`. Here `g = paired_gain` over the `t` rows used (the stop, not
  the horizon), and `c` is the accept threshold in gain units: T `min_gain + t_crit * se`; EXACT with continuity
  correction `c = (2 k_alpha(m) - 1 - m) / t`; BET-FIXED the normal image `min_gain + z_{1-alpha} * se`. Solve by
  bisection on an expanding bracket (the root is unique: the ratio is monotone in mu). The floor keeps exact
  conditional median-unbiasedness for every `Delta > min_gain`, because `{max(min_gain, mu_hat) >= Delta}` equals
  `{mu_hat >= Delta}`, and it stops an accepted edit from lowering the stored score. With `se = 0`,
  `stored_gain = g`. The referee found the uncorrected form had no root on 7.4% of EXACT ACCEPTs (n = 200; `g = c`
  exactly), 0/0 underflow for z >= 8.3, and roots outside `[g - 10 se, g]` (REVIEW-NEON S4). The continuity-corrected,
  floored form measured 0.496 (n = 200) and 0.482 (n = 70) for `P(stored_gain >= Delta | ACCEPT)`. This is a
  derivation for one truncated normal statistic, not a cited theorem. K1-v2c tests it.
- `shrunk_gain`, `reliability`, `reliability_source`: v0.1.0 Kelley shrinkage, unchanged (I4: never decides).
- `selection_gain` and `selection_shrinkage = paired_gain / selection_gain`: the sample counterpart of Hu's `h`,
  reported beside the gains, so the size of the loop's winner's curse is visible per edit.

## 9. Winner's curse across candidates

- **One winner (the default).** The host gates only its selection winner. Confirmation rows are disjoint from
  selection rows (I1, I2), so conditioning on the selection leaves a fixed pair on fresh iid rows (Chen and Li
  App. A.8 last paragraph; Hu 2026). No multiplicity correction is needed.
- **Many candidates (`gate_many(parent, children)`).** All children share the parent stream (one parent call per
  row) on every route: the uncached schedule is keyed by the parent alone, so every child visits the same rows and
  the parent is scored once per row. `gate_many` reads `<state_dir>` like a single gate (config outcome, frozen
  history plan) and logs each child's row statistics. Each child's ACCEPT test runs at `alpha / K` (Bonferroni: exact for any dependence among children). The host
  keeps the accepted child with the largest `stored_gain`. Futility stays at `alpha_f` per child, because a false
  FUTILE costs power, not validity. `P(any false ACCEPT) <= alpha` by the union bound.
- **Loop ledger.** Every verdict appends to `.ams-gate/log/verdicts.jsonl`. `ams-gate report` prints the gates run,
  the mean `selection_shrinkage`, and the realized versus planned SE (10.5). It prints the false-keep bound
  `sum of each gate's alpha` (`alpha * gates` at one level; a `gate_many` child counts `alpha / K`) only for gates
  run without the cache or inside the section 6 contract. Otherwise it prints the sum of `alpha * proposals
  scheduled` and names the reason, where a ledger line's proposals scheduled is the `proposals` count its host logs
  (`log_extra`), else 1.
- Left out (from the extracts): Hu's Bayes gate (pilot-dependent, did not beat greedy: -2.1 +- 1.1 points),
  select-then-confirm on halves of one minibatch, Xu's bootstrap debiasing and rank intervals (asymptotic, point
  estimates only, no decision use).

## 10. G-study and D-study

### 10.1 Engine

A balanced design is declared as facets with relations. The object of measurement is `p` (candidates). Facets are
crossed (for example a judge `j`) or nested (`s:c`). Strata `h` are fixed (task families). The engine computes mean
squares from the data cube and solves the expected-mean-square system by the Cornfield-Tukey rules (Brennan 2001,
ch. 3). Raw estimates are reported, and negatives are clipped to 0 for use and flagged (Srinivasan 2026, arXiv
2608.11323, lines 165 to 173). v0.1.0's closed-form `p x (s:c)` equations (DESIGN 3.2) are the golden vector: the
generic engine must reproduce them to 1e-12.

### 10.2 Error variances and coefficients

For D-study sizes `n'`, with `pi(alpha)` = the product of `n'_f` over the non-p facets f in component alpha:

```
sigma2_delta = sum over components alpha containing p, alpha != {p}:  sigma2_alpha / pi(alpha)
sigma2_Delta = sigma2_delta + sum over components alpha not containing p:  sigma2_alpha / pi(alpha)
G   = sigma2_p / (sigma2_p + sigma2_delta)        (relative; ranking)
Phi = sigma2_p / (sigma2_p + sigma2_Delta)        (absolute; thresholds)
SE^2(paired gain) = 2 * sigma2_delta
```

(Brennan 2001; Srinivasan's definitions, lines 174 to 197; the expansion is the standard one and is checked against
v0.1.0 DESIGN 3.3 for `p x (s:c)`.) With a crossed judge facet, `pj`, `pjc` and `pjs:c,e` enter `sigma2_delta`
divided by `n'_j`, `n'_j n'_c` and `n'_j n'_c n'_s`.

### 10.3 Strata

Cases are nested in strata, so errors are independent across strata. The G-study runs per stratum (balanced within
the stratum). For stratum weights `w_h` (default: proportional to the pool sizes), the composite gain variance is
`SE^2 = sum_h w_h^2 * 2 sigma2_delta,h(n'_h, n'_s)`. Per-stratum Kelley: stratum gains `g_h` with `se_h` are shrunk
toward the weighted mean by `prior_from` (v0.1.0 method of moments). The verdict lists `stratum_gains` (raw and
shrunk), so an edit that helps one task and hurts another is visible. Decisions use the composite only. A `strata=`
map is checked before the first eval call (every scheduled case has a stratum; weights finite, non-negative, covering
every stratum, positive sum: else `ValueError`); an offline row on a case with no stratum is a `ContractError` (ERROR),
and a verdict never fails on its report-only strata.

### 10.4 Cost-optimal allocation

Minimize the cost `sum_h n_h n_s kappa_h` subject to `SE <= target`, where `kappa_h` is the expected calls per row
(2, or 1 when cached) times the per-call cost of stratum h. For fixed `n_s`, the Lagrange solution is

```
n_h = (w_h S_h / sqrt(kappa_h)) * (sum_g w_g S_g sqrt(kappa_g)) / target^2,
S_h^2 = 2 (sigma2_pc,h + sigma2_ps:c,e,h / n_s)
```

Round up and floor at 2 cases per stratum. A stratum whose `n_h` exceeds its pool is fixed at the pool and the
remaining strata are re-solved for the target with that stratum's variance contribution removed, repeated until no
stratum exceeds its pool. Then search `n_s` in (1, 2, 3, 5, 10) and keep
the cheapest, with ties to fewer seeds (v0.1.0 rule). When no allocation meets the target under the caps,
`ValueError` names the smallest achievable SE (v0.1.0 behaviour).

### 10.5 Held-out check

Srinivasan reports that training-cell reliability projections run optimistic (r = -0.90 between projected and
held-out reliability on tau2 action_checks). After every gate, the log records `realized_se / planned_se(C_t, t)`:
the planned SE evaluated at the gate's realized cases and rows, not at the horizon. Comparing to the horizon SE would
flag every calibrated loop, because futility stops nulls near t = 104 of 200 (ratio `sqrt(200/104) = 1.39`;
REVIEW-NEON S5).
`ams-gate report` flags the plan when the median ratio over the last 10 gates exceeds 1.2, and the next zero-config
plan re-fits from history (7.4).

## 11. Integrations and output

### 11.1 CLI, zero-config

```
ams-gate run --parent P --child C --eval "<cmd with {candidate} {case} {seed}>" [--cases cases.txt]
             [--min-effect x] [--budget N] [--json]
ams-gate run --records rows.jsonl --parent P --child C        # offline; KEEP_SAMPLING lists next rows
ams-gate plan [pilot.jsonl]                                    # history when no pilot is given
ams-gate report                                                 # loop ledger (section 9)
```

The eval command prints one JSON value: a number, a bool, or `{"score": v, "type": ..., "bounds": [lo, hi]}`. Each live
eval call is bounded by `--timeout` (default 600 seconds, finite positive seconds; exit 2 if invalid). A timeout,
nonzero exit or an unparsable line is retried once, then raises `EvalError` and ends the gate `ERROR` (`eval_error`, no
decision); in Python mode, `EvalError` and `ContractError` likewise end the gate `ERROR`, while unexpected ordinary
exceptions from a Python `evaluate` callable propagate with their traceback.
`--cases` defaults to
`.ams-gate/confirm_cases.txt` (live and offline), which `ams-gate init --cases FILE` writes from the host adapter's
confirm split. The three hooked hosts hold that split in code (GEPA's `confirm` list, Harness²'s `cases`, the
hill-climb loop's case list), so the user names the file once. Offline with no case list at all, the horizon is the
plan's or `max_pairs`, never the number of rows supplied: rows that end before it give NOISE (`host_budget`), and no
next rows can be listed. `ams-gate plan` reads `outcome` from `.ams-gate/config.json` before proposing one.

### 11.2 Python

`gate(...)` (v0.1.0 signature plus `outcome`, `min_effect`, `alpha_f`, `cache`, and `mode="auto"` as the new
default). `Gate(...).step(records) -> State` with `State.status`, `State.next_rows(k)`, and `State.verdict` (once
terminal). `gate_many(...)` (section 9). Hooks (GEPA 0.1.4, Harness², hill-climb `confirm_win`) keep their one
patched function (I5) and gain the cache and auto routing with no host-visible change. JSONL runners use the offline
`step` loop. The Claude Code skill (`skills/`) calls `ams-gate run`.

### 11.3 Verdict output

One human line, then the JSON (v0.1.0 standard JSON plus the new fields):

```
ACCEPT  +0.071 (stored +0.052)  lcb +0.018  n 168/200  calls 251 (85 cached)  exact McNemar p 0.012  flip pass
FUTILE  +0.004 < mde 0.06       e_f 5.1     n 61/200   calls 74 (48 cached)
```

New JSON fields: `outcome`, `type_source`, `route` (EXACT | BET-FIXED | T | v0.1 mode), `guarantee`
(`finite` | `asymptotic`), `horizon`, `min_effect`, `min_effect_source` (user | mde | cold), `alpha_f`,
`futility_e`, `calls`, `cached_parent_calls`, `stored_gain`, `selection_shrinkage`, `stratum_gains`,
`plan_source`, `realized_over_planned_se`, `counterfactual` (`{flip: pass|fail|not_run, placebo: ...}`).

### 11.4 Counterfactual flip

v0.1.0 `discriminate()` is unchanged. In v0.2.0, `ams-gate run --flip spec.json` runs the probe after an ACCEPT and
puts the result in the same verdict record. ACCEPT with a failed flip, or with a placebo match, becomes
UNDISCRIMINATED (DESIGN 4.3).

## 12. Edge cases

| Case | Behaviour |
|---|---|
| All rows tied (binary m = 0) | `p_acc = 1`, no ACCEPT. Futility: every `x = 1/2 < m1`, so F grows and FUTILE fires once `log F >= log(1/alpha_f)`. Correct: the gain is 0, below the MDE. |
| All rows tied (T) | `se = 0`: the endpoint gives NOISE (v0.1.0 C93 float-tie rule). Futility looks only when `se > 0`, like the endpoint: a tied prefix carries no variance information, and a sparse gain (`P(d = 3) = 0.05`) ties on most 20-row prefixes, so firing there stops FUTILE far above `alpha_f`. All-tied rows run to the horizon and end NOISE. |
| Float ties within rounding | v0.1.0 C93: treated as `se = 0`. |
| Score exactly at a bound | Allowed. Bet factors stay >= `1 - rho_k > 0`. |
| `m1` or `m0` at 0 or 1 | `min_effect >= R` or `min_gain <= -R`: `ValueError` (the null is vacuous). |
| `min_effect <= min_gain` | `ValueError`. |
| `min_gain >= R`, or `alpha_f` outside (0, 0.5) | `ValueError` (referee N2). |
| Sibling gate on a cached prefix longer than t | Certificates may use the known parent scores on unread cached rows (Chen Prop. 3.5 with `u0, u1`): tighter, still decision-preserving (referee N3). |
| Tiny n (EXACT) | Allowed. `k_alpha(m) = m + 1` for m <= 4 at alpha 0.05 (Chen Table A.3), so no ACCEPT is possible. The planner refuses n < 10. |
| Tiny n (T) | `C < 10` at the horizon: `ValueError`. |
| Pool smaller than n | EXACT caps n at the pool (distinct cases). Hosts needing more rows use T with seeds (clustered SE; futility on per-case means). |
| Non-binary score in a binary gate | `ContractError`, status `ERROR`. |
| Host stops early | NOISE, `stop_reason = "host_budget"`; never ACCEPT. |
| Cache row fails I7 | Not used. The child pays 2 calls on a fresh stream row. |
| Eval nondeterministic across a retry | The first completed score is kept. The retry count is logged. |

## 13. Replay parity (I8)

- Every v0.2 and v0.3 results file records `code_tree`, the git tree hashes of `ams_gate/` and `bench/`
  (`git rev-parse HEAD:ams_gate`, `HEAD:bench`), plus `statement_sha256` and `dirty: false` (frozen v0.1 results files
  predate `code_tree` and record `statement_sha256` of `bench/STATEMENT-v0.1.md`). The bench runner
  refuses a dirty tree.
- `make verify` fails when a simulation arm's `code_tree` differs from the current tree. Simulation arms (N0-v2,
  K1-v2, S1-v2, G2) are cheap, so any code change reruns them all (`make sims` under `heavy-slot run`).
- Live arms (CF2, R2-v2) log every call. `make verify` replays their gates from logs on the current tree and requires
  0 changed verdicts and 0 undetermined replays (the v0.1.0 R2 replay pattern, made mandatory).
- Doc-only commits do not change the code tree and need no rerun.

## 14. Intentional cuts

| Cut | Why |
|---|---|
| Selection-panel reuse (HybridCertified Thm. 3.3) | The child is chosen on the selection minibatch; Chen Prop. A.4 shows a false-upgrade rate above 0.05. The parent cache (section 6) gets the call savings without it. |
| FreshUnconditional calibration (Chen Prop. 3.4) | Small power gain (cutoff 0.05 to about 0.057) for rational Bernstein certificate code. v0.3 candidate. |
| Early ACCEPT by alpha spending or group-sequential boundaries in auto | Real gains are rare (P1), so early ACCEPT saves few calls, and it splits alpha. |
| WoR betting CS (WSR Thm. 4) | Needs a uniformly random visit order; iid draws (4.2) are simpler and exact. |
| Self-normalized or sub-Gaussian CS sold as finite-sample for unbounded data | Not valid without a known variance or tail bound (P5). |
| REML, GLMM, unbalanced G-studies, variance-component CIs | Balanced-within-stratum ANOVA plus the held-out check (10.5) answers the decision question; CIs on components do not change any decision. |
| Xu bootstrap debiasing, rank intervals; Hu Bayes gate | Section 9. |
| New host integrations beyond CLI, JSONL, GEPA, Harness², hill-climb | Later releases. |
| Router, UI, orchestration, memory | v0.1.0 cut stands. |

## 15. Golden vectors and claim map

### 15.2 Shared golden vectors (`ams_gate/golden/v02/`)

1. `mcnemar_cutoffs.json`: `k_{1/20}(m)` and the exact null sizes `a_m` for m in {1..10, 12, 15}, from Chen and Li
   Table A.3. For example m = 5: k = 5, `a = 1/32`; m = 9: k = 8, `a = 10/512`; m = 15: k = 12, `a = 576/32768`.
2. `certificates.json`: hand-checkable prefixes. Example: n = 20, alpha = 0.05, prefix b = 0, c = 6 after 6 rows:
   `p_acc(0 + 14, 6) = P(Bin(20, 1/2) >= 14) = 0.0577 > 0.05`, so ACCEPT impossible. Also the symmetric REJECT case
   and a NOISE-certain case. Computed in exact rationals and frozen.
3. `futility.json`: F_t for fixed x sequences (all ties, all repairs, alternating) at `m1 = 0.553`, with exact
   rational products.
4. `gstudy_pxsc.json`: the v0.1.0 `p x (s:c)` pilot (K1 `plan_pilot`, seed 203, shape [5, 40, 2]) with v0.1.0's
   components. The generic engine must reproduce them.
5. v0.1.0 golden vectors (`null_edit`, `plus3se_fixed`, `plus4se_seq`, `selection_only`) keep their verdicts under
   the v0.1 modes (regression).

### 15.3 Design-gate claim map 

- C-A routing: A1 the route is a pure function of (outcome, min_gain, mode); A2 a type conflict raises and never
  switches; A3 v0.1 modes are byte-identical on the v0.1 golden vectors.
- C-B EXACT: B1 p-values match the Table A.3 vectors; B2 certificate actions equal endpoint actions on every complete
  stream (exhaustive for n <= 14, sampled for n = 200); B3 null false-ACCEPT <= alpha over a d grid (exact
  enumeration at n <= 30); B4 REJECT symmetry.
- C-C futility: C1 F is a supermartingale under `H_f` (exact expectation check on a three-point law); C2 false FUTILE
  <= alpha_f at `Delta = min_effect`; C3 FUTILE never overrides a certain ACCEPT; C4 ties behave as section 12.
- C-D T route: D1 equals v0.1 `student_t` at the horizon; D2 asymptotic futility uses `t_star = n`; D3 `C < 10`
  refused.
- C-E cache: E1 I7(a) to (d) each enforced by a failing-case test; E2 the gate's pair law with the cache equals the
  law without it (two-sample test on simulated streams); E3 the calls count is correct.
- C-F planner: F1 the planner calls the gate (no separate boundary code); F2 exact `pi_n` equals simulation within MC
  error; F3 the MDE is monotone; F4 `predicted_sequential_pairs` is removed.
- C-G estimates: G1 `stored_gain` is median-unbiased at the horizon (K1-v2c); G2 I4 holds.
- C-H G/D: H1 reproduces the v0.1 golden components; H2 generic EMS on 3 declared designs against hand-derived EMS;
  H3 the allocation cost is <= proportional allocation at equal SE; H4 the held-out flag fires at ratio > 1.2.
- C-I CLI/JSON: I1 standard JSON (no Infinity); I2 the verdict line round-trips the JSON fields; I3 offline `step`
  equals live on the same rows.
- C-J parity: J1 a `code_tree` mismatch fails verify; J2 a live-arm replay with 0 changes is required.
- C-K referee amendments: K1 EXACT rows are distinct cases, n <= pool (finite-pool cell F1); K2 futility and BET-FIXED
  update per completed case; K3 the cache is off on T and in `ams-gate run`, rotates on ACCEPT, feeds back bits only;
  K4 `stored_gain` is log-space, continuity-corrected and floored; K5 the held-out ratio uses `planned_se(C_t, t)`;
  K6 the type is never inferred inside a gate.

## 16. Sources

Read in full text (local corpus, `paper-lib verify`: 181 papers, 0 problems):

1. Chen, Li. When the Winner's Curse Protects: Exact Update Audits After LLM Model Selection. arXiv 2611.41071. Read
   by this lane: sections 1 to 5, App. A.8, Table A.3.
2. Waudby-Smith, Ramdas. Estimating means of bounded random variables by betting. JRSS-B 2024, arXiv 2010.09686.
   Sections 3 to 5 and 5.4 (extract: `lit/cs-gtheory-extract.md`).
3. Waudby-Smith, Arbour, Sinha, Kennedy, Ramdas. Time-uniform central limit theory and asymptotic confidence
   sequences. arXiv 2103.06476. Pulled and indexed by this lane; Thm. 2.2 read.
4. Howard, Ramdas, McAuliffe, Sekhon. Time-uniform, nonparametric, nonasymptotic confidence sequences. arXiv
   1810.08240 (extract).
5. Ramdas, Grunwald, Vovk, Shafer. Game-theoretic statistics and safe anytime-valid inference. arXiv 2210.01948
   (extract).
6. Srinivasan. Deployment Decision Reliability: a G-theory framework for sizing long-horizon agent evaluations.
   arXiv 2608.11323 (extract).
7. Hu 2026, arXiv 2610.09239, and Xu, Thomadsen, Zhang, Zhang 2026, SOTA or Luck?, arXiv 2611.22227 (extract:
   `lit/winners-curse-extract.md`).
8. Brennan 2001, Generalizability Theory (Springer): the EMS rules and D-study sums. Not in the corpus as full text.
   The generic engine is checked against v0.1.0's closed form and hand-derived EMS (claim H2), not against
   the book.
