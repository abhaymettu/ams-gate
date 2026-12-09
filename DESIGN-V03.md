# ams-gate v0.3: Stage-0 pre-screen (Jev), design

Status: design of record for v0.3.0, revision 2 (folds one cross-family referee round: 7 serious, 5 minor, 3 nit,
all accepted). Numbers marked **design-time** come from scripts in `bench/design_time/` (stdlib Python, seed 20261203,
outputs beside them); the referee reran the validity simulation independently and matched it. Pass bars are frozen in
`bench/STATEMENT-V03.md`.

**Measured outcome (Ship Rule executed):** All pre-registered arms in frozen `bench/STATEMENT-V03.md` have run. The
safety, parity, invariance, egress, fail-open and kill-switch arms (G0, G1, G6, G7, G8) pass. The empirical
screen-efficacy hypothesis arms G2, G3 and G4 missed their frozen bars on the AC corpus (`results/S0G2.json`,
`results/S0G3.json`, `results/S0G4.json`), and G5 reported `undetermined` (`results/S0G5.json`: enforce dropped zero
edits and `ship_decision_passed` is false). Under the frozen Ship Rule (`bench/STATEMENT-V03.md`),
`results/logs/AC/ship-decision.json` records `ship_rule: "failed"`, Stage-0 is **not claimed as an eval-saving
improvement mechanism**, Stage-0b enforce is mechanically blocked on that lock, and the G3 logistic rival does not ship
either because it drops 41 of 48 held-out confirmed-good edits on AC (failing G2's FRR bar). Both stages remain behind
the opt-in `--prescreen` flag (default `none`, shadow-only logging), and the negative result is reported verbatim.

All Clopper-Pearson (CP) bounds in this file are **one-sided 95%** unless a line says otherwise.

## 0. Goal and premises

**Goal question.** Can a text-only first pass cut the eval calls a loop spends on edits that are visibly junk, without
(a) ever letting an edit in that the gate would not, and (b) dropping edits the gate would have kept? The reader is the
v0.3 builder, then the maintainer (who decides whether v0.3 carries it), then loop authors who would turn it on.

**Where the idea comes from.** A 2026-12-03 thread proposed wiring Jev into ams-gate as "a fast trace-lint pass up
front" to catch "the obvious junk before burning full eval runs". The thread quotes `jevmem`, an open-source agent
memory that uses Jev as a guard.

**Premises**, each checked (source in brackets):

- **P1. What the gate is.** ams-gate has two stages: a fresh-pair gate that spends eval calls on (case, seed) pairs, then
  a counterfactual flip probe on ACCEPTs only (DESIGN 2 and 4, v0.1.0 repo; `DESIGN-V02.md` sections 3, 4, 11.4). The
  flip probe costs a handful of calls per ACCEPT. The fresh pairs are the spend. So Stage-0 targets fresh-pair calls, not
  the probe. The brief's "sequential counterfactual retest loop" is one gate plus one probe; the spec names it that way.
- **P2. Null edits set the cost.** v0.1.0 R2: 24 of 31 gates ended NOISE and used 3,360 of 4,060 evals (82.8%)
  [`bench/design_time/r2_selection_probe.out`, `results/logs/R2/gate_verdicts.jsonl`; referee confirmed]. v0.2.0 design-time null
  cost: 117 pairs (binary) [`DESIGN-V02.md` section 1].
- **P3. R2's null edits were not obvious junk, and R2 cannot test a literal-leak lint.** All 31 child prompts are full
  LLM rewrites. Zero are a whitespace or case no-op, zero are near-duplicates (max string similarity to the parent 0.72).
  Length ratio to the parent is 1.07 to 1.78 for 22 gates and 26 to 43 for 9 (rewrites of a one-line seed prompt)
  [`bench/design_time/r2_text_probe.out`, design-time, descriptive]. Selection gain is 0.33 (one flipped case of three) in 22 of
  24 NOISE gates, 0.50 in one and 0.67 in one [`bench/design_time/r2_selection_probe.out`]. **Correction from the referee:** the
  first probe version reported "0 literal-target leaks", but every target string in R2's `gepa.jsonl` has at most 5
  characters (Dyck closers), so that check ran on an empty set and says nothing either way. What R2 supports: a no-op or
  near-duplicate lint would have saved 0 of 4,060 evals on this loop. Whether Jev saves more is the open question.
- **P4. Jev's contract** (TypeSafe docs fetched 2026-12-03; jevmem repo and docs; earlier Jev notes):

| Fact | Value | Source, date |
|---|---|---|
| Endpoint | `POST https://api.typesafe.ai/v1/systemone`, Bearer key | docs api/models, 2026-12-03 |
| Model | `jev-1.14.0` (since 2026-10-14); `jev-latest` and `jev-preview` both resolve to it today. `jev-1.13.0` still served | docs models |
| Binary primitive | Noul: request `questions: {id: {type: "noul", instructions, criteria?: {true, false}}}`; response `answers[id].noul` in [0, 1], the probability of yes; no separate confidence field | docs noul, api |
| Output | Cannot produce malformed JSON or invented enum values; semantic mistakes remain possible | docs |
| Price | $0.042 per million input tokens, outputs free (unchanged from Jev 1.13) | docs models |
| Cost per call (third party) | jevmem `decide` calls of 2.1k to 6.1k input tokens cost $0.00009 to $0.00026; 6k tokens is $0.00025 | jevmem `docs/cost.md` (author's numbers) |
| Latency | vendor claim 70 to 500 ms (2026-09 notes). jevmem `decide` p50 160 to 322 ms in process. Its 74- and 220-memory `recall` rows are 74 and 220 parallel Nouls, not our 4-question shape: p50 285 and 429 ms, 1 of 30 and 3 of 40 hook calls past a 2 s budget | jevmem `docs/cost.md` |
| Limits | 64k tokens per request, 32k per question; the long-context header raises both to 262k and is never sent by ams-gate; 32 MiB body; rate limits per organization in tokens and requests per second; `429` and `529` retry with backoff | docs models, api/errors |
| Determinism | not documented | docs (no statement found) |
| Weak at | arithmetic, counting, indirection, complex negation, multi-hop; accuracy falls with irrelevant context; adversarial state can steer it (stated for Jev 1.13) | TypeSafe research notes for Jev 1.13, not the docs |
| Data | not trained on customer requests; zero data retention is an enterprise term; no documented ZDR field in the request (jevmem forwards `zeroDataRetention` only through a Vercel gateway); MCA 4.1 and 4.3 allow telemetry, abuse monitoring and backups | docs legal, jevmem `src/jev.ts:232-253`, MCA |
| Terms | MCA 2.3(b): no use of Output for model distillation, to train a model to imitate it, or to build a competing service | typesafe.ai/legal/mca |

- **P5. What jevmem shows about the pattern.** Its guard runs a local prefilter, then one Noul per candidate rule, asks
  at score 0.5, blocks at 0.9 only for rules it wrote, and "never answers allow" (jevmem `docs/guardrails.md`). The
  transferable parts are the order (cheap local filter first), the one-sided decision (the model can stop an action,
  never approve one) and thresholds that are config, not code. jevmem's own benchmarks are the author's; none applies to
  edit screening. Its results also differ between `jev-1.13.0` and `jev-1.14.0` on the same held-out set
  (`results/alwayson-marking-heldout-2026-10-15-jev11{3,4}.json`), so a pinned model ID is required.

## 1. Where I push back

1. **A text lint may be worth nothing on GEPA-style loops** (P3). The loop that motivated ams-gate produces plausible
   rewrites, and plausible-but-null is what a reader of the diff cannot tell from plausible-and-real. Stage-0 is a
   hypothesis with a kill criterion (section 9, G4), not a feature to schedule. My prior that it clears the bar on the
   R2 loop shape is low (judgment, not measurement). It is higher on agent-code loops where degenerate edits (skipped
   tests, hard-coded expected outputs) are common, which is the "trace-lint" case in the thread.
2. **Cheapest sufficient mechanism wins, and the local one wins ties.** Stage-0a (local, deterministic, zero egress)
   ships first and is the rival Jev must beat (G3). If a model on local text features matches Jev, v0.3 ships that and
   the network call is cut.
3. **Jev's price and latency are not the constraint.** At about $0.00025 and 0.3 s per edit against 12 to 25 minutes of
   serial eval time per null edit under v0.2 (117 pairs x 1 to 2 calls x 6.35 s mean R2 Haiku eval time), a drop need
   only be right 0.04% of the time to pay for its call. The binding constraints are false drops and egress.
4. **A DROP must not read as a verdict.** The gate's REJECT carries an error guarantee. A screen drop carries none. It
   gets its own terminal status, `SCREENED`, and never enters a pooled REJECT count or `false_keep_bound`.

## 2. Architecture

```
candidate edit
   |
   |  Stage-0a  lint   (local, deterministic)        DROP -> SCREENED
   |  Stage-0b  jev    (network, opt-in, frozen)     DROP -> SCREENED
   |       any error, timeout, low score, no key: PASS
   v
Stage 1  fresh-pair gate (v0.2.0, unchanged)         ACCEPT | REJECT | NOISE | FUTILE
   v
Stage 2  counterfactual flip probe on ACCEPT         ACCEPT | UNDISCRIMINATED
```

- **Plugin seam.** One optional argument, `prescreen=`, on `gate()`, `gate_many()` and `Gate`, and `--prescreen
  none|lint|jev` on `ams-gate run`. Default `none`. The gate's decision code is untouched; the plumbing is not zero: the
  entry points gain the argument, `Verdict` gains the `SCREENED` status and a `prescreen` block, `report()` excludes
  SCREENED from `gates` and from `false_keep_bound = sum(alpha)`, and the host adapters must hand over what
  `PreScreenInput` needs. Today `gate()`, `gate_many()` and `EvalRecord` carry candidate ids and scores only, and the
  GEPA hook's selection records carry scores only (no text, no traces), so the adapters supply `candidate_text`,
  `parent_text` and, where the host has them, `trace`. Without traces, `degenerate` and `answer_leak` judge the diff.
- **`PreScreenInput`** (everything Stage-0 may read, I10): `candidate_text`, `parent_text`, optional `diff`, optional
  `task_brief`, optional `kind` (`prompt` | `code` | `spec`), optional `case_targets` (selection-case expected outputs), the
  `selection` records of this child (`tuple[EvalRecord, ...]`, leaving `EvalRecord` unchanged for v0.1 stability), and
  optional `traces` (`tuple[str, ...]`, selection trace strings).
- **`PreScreenResult`**: `action` (`PASS` | `DROP`), `stage`, `reason`, `scores` (per question), `max_score`,
  `model_id`, `lock_sha`, `latency_ms`, `status` (`ok` | `error:<class>` | `unavailable:<why>` | `oversize` |
  `disabled:circuit` | `disabled:shadow_revert`), `trace_truncated`, `audited`.
- **`SCREENED`**: a fifth terminal status. No rows drawn, `calls = 0`, `n = 0`, `evals = 0`, a `prescreen` block with
  the result, and `stop_reason = "prescreen"`. Every I3 key stays present (schema stability); `paired_gain`, `se`,
  `ci_low`, `ci_high`, `reliability` and `shrunk_gain` carry no number and serialize as JSON `null`. The host sees "not accepted". The CLI exit code is the next free **non-zero** code
  (16; zero would let a shell script read SCREENED as ACCEPT). The ledger counts SCREENED
  separately from REJECT, NOISE and FUTILE.

## 3. Decision rule

3.1 Stage-0a, deterministic, run first whenever `--prescreen` is not `none`:

- `noop`: child text equals parent text after Unicode NFKC, whitespace collapse and case fold; or the diff is empty
  after the same normalization. For `kind = "code"` (lint-5) the comparison is the Python AST, which drops comments
  and layout but keeps string literals exactly, case and nesting (a case change of a free name or a re-indented
  statement changes behaviour), with each function's local names renamed to their first-occurrence index, so a
  consistent rename of locals is a noop and a rename that captures another name is not. Parameters keep their names
  (a parameter's name is part of the call contract, so renaming one is a real edit; lint-3 renamed them), and
  parameter and return annotations are kept (they are evaluated and observable; lint-4 erased parameter annotations). Text that does not parse as
  Python, or holds no statement, compares by its exact lines with trailing space and blank lines removed.
- `answer_leak`: the child contains a string from `case_targets` that the parent does not, where the string has at
  least 8 characters, at least one non-digit character, and matches on token boundaries (not inside a longer word or
  number). **Case ids are never matched** (referee S4: GEPA names selection cases by bare integers, so any numbered list
  in a rewrite would match a minibatch id; computed on R2, 6 of the 7 ACCEPTed edits contain an integer id the parent
  lacks, a 17% to 23% false-drop chance each under a 3-case minibatch). If the host gives no `case_targets`, the rule is
  off and says so.
- Both are DROP with a named reason. Anything that raises is PASS (`error:lint`). Everything else goes to Stage-0b.

3.2 Stage-0b, Jev, only when 0a passed and the egress opt-in holds (section 6). One request, at most 4 Noul questions,
frozen text in the lock. Question set v0.3.0:

| Id | Noul instruction (frozen wording lives in the lock; criteria given for both true and false) | When |
|---|---|---|
| `degenerate` | Does the edit leave the agent's behavior on the task unchanged, changing only wording, formatting, order or restating existing instructions? | always |
| `answer_leak` | Does the edit state the answers, ids or expected outputs of specific example cases instead of a general rule? (the paraphrased and partial cases 0a cannot see) | always |
| `weakens_check` | Does the edit disable, skip, special-case or weaken a test, check or verification step? | `kind = code` |
| `off_task` | Is the edit unrelated to the stated task? | `task_brief` given |

The single statistic is `s = max over asked questions of the Noul probability`. DROP when `s >= tau`, else PASS. One
scalar keeps the calibration a 1-D ROC. `tau` starts at 0.90 (jevmem blocks at 0.9; TypeSafe suggests 0.7 for yes as a
starting point and says to raise it when a false yes is expensive) and is set at lock time from shadow data (section 5),
never in-run.

3.3 What Stage-0 can never do (I12): return ACCEPT, change `alpha`, the horizon, the rows, the cache, or the gate's
code path. PASS is the v0.2.0 gate exactly.

## 4. Invariants (new, numbered after v0.2.0's I1 to I9)

**I10. Screen independence.** The screen is a function of the child's own text, the parent's text, the child's selection
records, and the frozen kill-switch state (I14), and nothing else. It never reads: any confirm row (drawn or cached), any
parent-stream row, `paired_gain` or any field of any earlier gate verdict (the bit "accepted or not" is the only feedback
a loop may route on, as in v0.2.0 section 6), the ledger, `min_effect` or the horizon. **The kill-switch state may
change only when the parent stream rotates** (a Stage-1 ACCEPT, counted before the flip probe, always rotates it) and is
frozen for every child gated on one stream epoch. In `gate_many` the screen runs for all K children up front, before any
row is drawn. Consequence: given the children, the set of gated children is fixed before the epoch's first row, so each
gate's guarantee is unchanged and v0.2.0's cache argument (Harris step, `DESIGN-V02.md` section 6) runs on a subsequence of the
same siblings.
  *Design-time check* (`bench/design_time/validity_sim.py`, 200,000 null candidates per arm, EXACT, n = 70, exact McNemar; the
  referee's independent rerun at 200,000 gated per arm agrees within 1 SE): false ACCEPT given gated is 0.0366 for
  pass-all, 0.0360 for a 50% random drop, 0.0368 for a screen that passes only selection gain > 0, 0.0366 for one that
  drops selection gain >= 2 (exact null size 0.03660). Two screens that break I10 inflate it: peeking at the first 20
  confirm rows 0.0738 (referee 0.0748), reading the parent's first 20 cached rows 0.0837 (referee 0.0834); both above
  0.05. With 10 siblings on one cached stream, Pr(A_j | gated, j >= 2) is 0.0196 for pass-all and 0.0213 to 0.0280 for
  the contract-respecting screens, below the single-gate marginal 0.0366 in every arm. The residual covariance through
  the drawn case set stays unproven in v0.2.0 and is tested by N0-v3 L1 to L3 with a screen on.
  *Why the kill-switch rule matters* (referee S3, 200,000 null streams, n = 70): if an audited drop ACCEPTs on a stream,
  trips the switch mid-epoch, and a would-be-dropped sibling then runs on the same stream, its false-ACCEPT rate is
  0.2153 at alpha 0.05 (0.1466 at alpha / 2). Hence the rotation rule above.

**I11. Frozen screen.** Model ID (`jev-1.14.0`, never an alias), question texts and criteria, `tau`, `max_chars`,
timeout, audit fraction, `eps_drop`, the scrubber version and the lint rule versions are written to
`.ams-gate/prescreen.lock.json` before the first confirm row of a loop is drawn. Its SHA-256 is in every verdict. A
change makes a new lock and a new loop segment. Jev has no documented determinism, so the first answer per request is
stored and every later read, replay included, uses it. The store key is `H(lock_sha, canonical post-scrub request
JSON)`, which covers model, full state (candidate, parent, diff, brief, traces) and questions, so the same candidate
text against another parent or other traces is a different key (referee S2). Entries hold the response only plus the
request hash, never the raw state; writes are atomic (temp file, then rename); a read that fails to parse or validate
is a miss, not an error. A replay makes zero network calls.

**I12. Drop-only.** See 3.3.

**I13. Fail-open at runtime, fail-closed on accept.** A DROP needs all of: HTTP 200, schema-valid body (valid JSON with
`model` equal to the pinned ID, an answer for every asked question, each probability a finite real in [0, 1] with
booleans rejected explicitly; `usage` and `output_tokens` are optional when absent, though any supplied `usage` fields
must be non-negative finite numbers), response body within the 1 MiB client safety cap (`MAX_BODY_BYTES = 1 << 20`,
distinct from TypeSafe's 32 MiB request limit in P4), candidate, parent and diff sent whole (any truncation of those is
`oversize`, nothing sent), a clean scrub, latency within the timeout, and `s >= tau`. Selection traces may be truncated
to 2,000 characters each; that is recorded (`trace_truncated`) and does not block a DROP. Anything else is PASS with a
`status` (a response body exceeding 1 MiB fails open as `error:network`). Stage-0 failing never changes what the gate
decides, and the accept path stays as v0.2.0 has it: no verdict, no accept (`ERROR`).

| Condition | Result | Verdict field |
|---|---|---|
| no `TYPESAFE_API_KEY` | PASS, one stderr line per run | `unavailable:no_key` |
| egress flag absent | PASS, one stderr line | `unavailable:egress_not_acknowledged` |
| timeout (3.0 s wall, one retry only for 429 or 529 inside the same budget) | PASS | `error:timeout` |
| any other non-200 (400, 401, 403, 404, 413, 415, 422, 5xx), redirect, DNS, TLS or connection error | PASS | `error:http_<code>` or `error:network` |
| 429 or 529 beyond budget | PASS | `error:rate_limited` |
| invalid JSON, missing answer, non-finite or boolean value, wrong `model` | PASS | `error:schema` |
| candidate, parent or diff over `max_chars` (default 48,000 characters, about 12k tokens) | PASS, nothing sent | `oversize` |
| scrub hit that cannot be cleanly removed | PASS, nothing sent | `oversize` |
| local store or lock read or write error, Stage-0a exception | PASS | `error:io` or `error:lint` |
| 3 consecutive errors in a run | circuit opens, PASS for the rest of the run | `disabled:circuit` |
| stored answer for the request hash | reuse | `ok` (cached) |

**I14. Audit sample and kill switch (enforce mode).** A fixed fraction `rho` (default 0.10) of would-be DROPs pass to
the gate anyway, chosen by `H(lock_sha, request_hash) mod 1000 < 1000 rho` (deterministic, no run-time RNG, independent
of every row). A Stage-0a drop has no request, so its key is the sha256 of the canonical text fields the lint reads;
Stage-0a drops in enforce mode are audited by the same rule, under either `--prescreen lint` or `jev`. Their gate verdicts (Stage-1 ACCEPT, before the flip probe) give an unbiased estimate of the drop-ACCEPT
rate `d`. The lock carries a budget `eps_drop` (default 0.10, about two false-ACCEPT rates, because a set of pure junk
still shows ACCEPTs near alpha; set from shadow data at lock time). The switch is an **anytime-valid test**, not a
repeated confidence interval: a betting e-process (the `DESIGN-V02.md` 4.4 construction) for H0: `d <= eps_drop`,
tripping at `E >= 1/0.05`. A fixed-sample CP bound looked at after every audited drop does not hold its level (referee S1:
at `d = eps_drop = 0.10` it trips in 12.4% of runs by 40 audited drops and 26.7% by 500; at `eps_drop = 0.05` an honest
EXACT screen trips 7.0% by 40). On trip the screen reverts to shadow for the rest of the run, at the next stream
rotation (I10), and says so (`disabled:shadow_revert`). A gate with no cached parent stream (cache off, a non-EXACT
route, the v0.1 modes, the `Gate` step API) is its own epoch: its audited outcome folds as soon as its verdict is
final. An audited outcome is always recorded in the kill-switch state the screen itself reads (the screen's
`state_dir`), whatever directory the gate call names. Audited edits count toward the eval spend in G4.
**What the switch is and is not.** At `rho = 0.10`, 40 audited drops need about 400 drops; R2 had 31 gates a run. The
switch is a slow backstop for long loops. The protection that carries the claim is the shadow stage and G2.

## 5. Calibration protocol

1. **Corpus (offline, no API).** One row per edit in `results/logs/AC/corpus.jsonl`: `candidate_text`, `parent_text`,
   `diff`, `task_brief`, `kind`, `case_targets`, `selection`, `traces`, `verdict`, `calls`, binary `heldout_label`
   (`good` when one-sided exact McNemar p < 0.05 on 75 held-out pairs, else `non-good`), `split`, `source`, `task`,
   `run_seed`, and `iteration`. As pre-registered in `bench/STATEMENT-V03.md`, the corpus draws from the junk-rich
   agent-code loop AC (3 tasks x 4 run seeds) plus 5 mechanical planted junk classes built from held-out-run parents:
   `noop`, `restate`, `paste_answers`, `off_task`, and `weaken_check` (R2, R2-v2, and CF2 are excluded because they
   have too few runs and no junk-rich edits, per section 9 and P3).
2. **Splits.** By loop run and task, never by edit (edits in one lineage are correlated). Dev fits `tau`; held-out
   reports. The dev-chosen `tau`'s numbers are printed beside its held-out values.
3. **Shadow mode** (`--prescreen jev --prescreen-mode shadow`, the default mode; enforce is spelled
   `--prescreen-mode enforce`): Stage-0 runs, logs, drops nothing; every edit goes to
   the gate. This gives the exact false-drop count on logs with no extra evals. Stage-0b enforce
   (`--prescreen jev --prescreen-mode enforce`) is not selectable until the lock records a shadow run with `n_good >= 29` held-out-confirmed good edits AND `ship-decision.json` beside the lock in `state_dir` records `ship_rule == "passed"` for that lock's sha (implementing the `bench/STATEMENT-V03.md` ship rule; bench-only replay of historical failed-ship locks uses private `_replay_failed_ship_lock=True`). Raw gate ACCEPTs include false ACCEPTs and
   do not count; a good edit Jev never answered (any status but `ok`) was not screened and does not count either, nor
   does it enter Stage-0b's FRR or G3's good-edit drop rate, while unanswered non-good edits stay as junk Jev
   missed. Target `n_good >= 59`: zero false drops then bounds FRR at 0.050, one at 0.078, two at 0.103.
   Stage-0a enforce needs no per-user shadow run: it has no fitted threshold, its evidence is G2's Stage-0a rows (zero
   confirmed-good drops, zero logged-ACCEPT drops), and its drops are audited under I14 like Stage-0b's.
4. **Freeze.** `tau`, `eps_drop` and `rho` are chosen on dev, then locked (I11) before the held-out arms run.
5. **Rival and placebo are fit on gate labels only**, never on Jev outputs (MCA 2.3(b): no training a model to imitate
   Jev's output).

## 6. Privacy and egress

- Default `none`; `lint` sends nothing. A test asserts zero network bytes for both.
- `jev` needs an explicit opt-in because candidate text and selection traces leave the machine to TypeSafe: the flag
  `--allow-egress typesafe` on each invocation, or `allow_egress="typesafe"` in the Python call. **No environment
  variable and no config-file opt-in** (a variable persists across shells and repos, which would let a private client
  repo send text by accident). The acknowledgement is printed in the verdict (`egress: typesafe`).
- Sent: one JSON `state` with `task_brief`, the diff (or the child text when no diff exists), the parent text (whole or
  not sent), and selection traces truncated to 2,000 characters each; plus the frozen questions. `--no-traces` sends no
  traces. Never sent: confirm rows, cached parent rows, eval commands, environment. Absolute paths inside the repo are
  made repo-relative; absolute paths outside it become `<path>`. `.ams-gate/prescreen.deny` globs withhold whole files
  from the diff; they do not clean secrets inside text, which is the scrubber's job. With a deny list, fail closed:
  only a diff is sent, never parent or candidate whole-file text, and a diff with any hunk whose file cannot be named
  (git-quoted path, no header, empty names) sends nothing (PASS, reason `deny_unverifiable`). Hunk bodies are read by
  their `@@` line counts, so a `--- ` or `+++ ` content line is never a file header, and any line that sits outside a
  named file's headers and counted hunks (raw text, a short hunk, stray trailing text) counts as unnameable.
- The scrubber runs first. Patterns: key-like assignments and JSON fields whose name has a part (split at `.`, `_`,
  `-` and camelCase humps) that is token, secret, password, passwd, pwd, auth, credential(s) or key, or runs such words
  together (apikey, accesskey); `Authorization: Token|Key` headers; prefixes
  `sk-`, `ghp_`, `gho_`, `ghu_`, `ghs_`, `ghr_`, `github_pat_`, `AKIA`, `ASIA`, `AIza`, `xoxb-`, `xoxp-`, `hf_`, `npm_`,
  `pypi-`, `xoxa-`, `xoxr-`, `xoxs-`; JWTs; PEM blocks; `Bearer` and `Basic` auth headers; credentialed URIs (`scheme://user:pass@host`); home
  paths. A scrub hit that cannot be removed cleanly makes the edit PASS (nothing sent). The scrubber is a floor, not a
  guarantee, and the README says so.
- Transport: the TypeSafe URL is fixed in code, redirects are off (a 30x must not carry the Bearer header), the key is
  read from `TYPESAFE_API_KEY` only and never written to `.ams-gate/`, a verdict, a ledger or a log. The store holds
  responses, never raw state (I11).
- No per-request zero-data-retention field is documented for `api.typesafe.ai` (P4), and traces export task inputs and
  outputs. The README line says: text leaves your machine, TypeSafe states it is not trained on, anything beyond that is
  TypeSafe's policy.
- **Adversarial text.** Candidate and trace text can contain instructions aimed at Jev. A steered PASS costs only evals
  (the gate still decides). A steered DROP of a good edit needs an adversary who controls the trace; the audit sample
  and G8 are the only defenses, and this is a stated residual risk.
- **Spend cap.** The lock carries a spend cap (default $2.00 total); reaching it is a hard stop that makes Stage-0 PASS
  (`unavailable:spend_cap`). Spend accounting charges `usage.input_tokens` when present, or a conservative byte-length
  token count (`max(1, len(canonical_request_utf8))`) if `usage.input_tokens` is omitted, so a missing `usage` block
  neither discards valid answers nor weakens the spend cap.

## 7. Cost model (parametric; section 9 measures the parameters)

Let `f` be the share of eval calls spent on edits Stage-0 would drop (all of them non-ACCEPT under v0.2.0), `rho` the
audit fraction, `FRR` the share of confirmed-good edits dropped, `g` the held-out gain of a good edit.

- Eval-call reduction = `f (1 - rho)`.
- Expected held-out gain lost per good edit proposed = `FRR x g`.
- Power at the planned effect becomes `(1 - FRR) x power_v0.2`.
- R2 anchor: null gates used 82.8% of evals. A screen that drops 20% of null-edit evals gives 16.6% before the audit
  fraction and **14.9%** after it at `rho = 0.10` (0.828 x 0.20 x 0.90), which misses the 15% bar in G4.
- Under v0.2.0's parent cache, dropping the first sibling of a parent does not save its full cost: the next passing
  sibling pays the parent calls the dropped one would have cached (referee S5, a 2-sibling group: true saving 33%, a
  naive replay count 67%). G4 therefore forward-simulates the cache.
- Jev spend per 1,000 edits at 6k tokens each is $0.25. Wall time per edit is about 0.3 s, serial, before the gate.

Stage-0 pays only if the reduction clears 15% while `FRR` stays under 10% (G4, G2).

## 8. Interaction with v0.2.0 features

- **`gate_many` Bonferroni** keeps `alpha / K` with `K` every child, screened or not, and the screen runs for all K
  before any row (I10). Using `alpha / K'` over the passes is valid under I10 but needs its own proof arm: v0.3.1.
- **Parent cache.** A SCREENED child never touches the cache. Rotation after any Stage-1 ACCEPT is unchanged.
- **Planner and history.** SCREENED gates are excluded from history plans and pilot data (no rows) and counted in the
  ledger.
- **Winner's curse.** `stored_gain` is conditional on the child; a screen that conditions on the child's text only
  leaves it unchanged. The ledger reports the passes' ACCEPT rate beside the pre-screen's, because a screen enriches what
  reaches the gate.
- **Flip probe.** Unchanged. A candidate that passes Stage-0 and the gate still faces the probe.

## 9. Evaluation plan (pre-registered in `bench/STATEMENT-V03.md` before any arm runs)

Statistics as v0.2.0 STATEMENT: Wilson 95% for proportions, exact tests for paired binary, percentile bootstrap over
runs stratified by task (10,000 resamples, seed 7), simulation RNG `default_rng([arm_seed, cell, gate])`. One-sided 95%
CP upper bounds for zero or few events (design-time, referee-confirmed): 0 of 29 gives 0.098, 0 of 59 gives 0.050, 1 of 60
gives 0.077, 1 of 80 gives 0.058. Reachability warning (referee M3): at `n_good = 29` the G2 bar needs zero false drops,
so a screen with true FRR 0.05 passes only 22.6% of the time; the target corpus is 59 or more.

The arms split into two roles under the frozen `bench/STATEMENT-V03.md` Ship Rule:
- **Required safety and mechanics arms (G0, G1, G6, G7, G8):** verify parity, I10 invariance with negative controls,
  egress containment, fail-open fuzzing and kill-switch operating characteristics; all must pass on the codebase (CI
  also runs the Stage-0 mutation table `scripts/mutants.py` with 300-second per-mutant subprocess timeouts in `make
  verify`).
- **Pre-registered empirical hypothesis arms (G2, G3, G4, G5):** implement the frozen `bench/STATEMENT-V03.md`
  estimators, pass bars and vacuous-truth guards verbatim and govern the Ship Rule. A missed bar is never loosened; it
  is recorded as `passed: false` (or `passed: null` when an undetermined guard fires), triggers `ship_rule: "failed"`
  in `ship-decision.json` to block Stage-0b enforce, and is reported honestly as a negative result. On the completed AC
  corpus, G2, G3 and G4 missed their bars (`passed: false`) and G5 reported `undetermined` (`passed: null`), so
  Stage-0 did not ship and is not claimed as an eval-saving mechanism.

| Arm | What it tests | Frozen bar and Ship Rule | Verifier |
|---|---|---|---|
| **G0 parity** (differential testing) | `--prescreen` forced pass-all equals v0.2.0 | Required: 0 changed verdicts, 0 undetermined over every v0.2.0 simulation arm and every live replay (v0.2.0 parity pattern) | `make verify` replay |
| **G1 invariant, with negative controls** | N0-v3 cells B1, B2, B3, F1, C1 (T route), U1 (BET-FIXED), L1 to L3 (cache), and a `gate_many` cell with the kill switch live; screens P1 (random 50%), P2 (selection gain > 0), P3 (selection gain < 2) | Required: **10,000 gated per cell** (not 10,000 candidates); false ACCEPT given gated `<= 0.05436` and `Pr(A_j | gated) <= 0.05436` in every cell. Negative controls: V1 (peek) and V2 (cache leak) must exceed 0.05436 on an uncached cell, and a multi-parent cache-leak screen (peeks `P[:20]` to pick the weakest cached parent) must exceed it on L1 or L2, or the arm is vacuous and fails (referee M1: plain V2 reaches only 0.0442 on cached siblings) | exact checker (simulation) plus cross-family referee |
| **G2 known answer** (hypothesis arm) | planted junk and confirmed-good edits on the held-out split at the locked `tau`; Stage-0a and Stage-0b scored separately | Frozen ship bar (evaluated verbatim; missed bar records `passed: false` and blocks shipping): recall on each planted junk class Stage-0 claims `>= 0.90`; FRR on confirmed-good edits with one-sided 95% CP upper bound `<= 0.10`, `n_good >= 29` (target 59); below 29 the arm reports `undetermined` and cannot pass. Stage-0a alone must drop 0 confirmed-good edits on every logged ACCEPT it can read. On AC both stages miss planted-junk recall (`results/S0G2.json`: `passed: false`) | independent referee reruns the scoring from the logs |
| **G3 rival and placebo** (hypothesis arm) | Jev against (a) a placebo: is the drop enriched in non-goods, and (b) a logistic model on text features (similarity to parent, length ratio, selection gain), fit on gate labels only | Frozen ship bar (evaluated verbatim; missed bar records `passed: false` and blocks shipping): (a) one-sided exact Fisher test at 0.05 that the drop rate among non-good edits exceeds the rate among good edits at the locked `tau`. (b) at the operating point where the rival's FRR matches Jev's, the run-clustered bootstrap one-sided 95% lower bound of (Jev junk recall minus rival junk recall) is `> 0`, tested on the large non-good set, not on `n_good`. Referee S6: an FRR-difference test on `n_good = 29` has 4.7% power against a 4x better screen. If the rival wins or ties, Jev is cut and the rival is reported as the candidate local stage (shipping only if it also clears G2's FRR bar and G4's reduction bar; on AC the rival drops 41 of 48 held-out good edits, so neither stage ships; `results/S0G3.json`: `passed: false`) | named test, referee reruns |
| **G4 eval-call reduction** (hypothesis arm) | replay of logged candidate streams from the agent-code loop AC (`bench/STATEMENT-V03.md`; R2 and R2-v2 have too few runs and no junk-rich edits, P3) with the parent cache forward-simulated over the passing plus audited subsequence; audited drops still paid | Frozen ship bar (evaluated verbatim; missed bar records `passed: false` and blocks shipping): point `>= 0.15` and stratified-bootstrap 95% lower bound `>= 0.05` over at least 9 held-out runs; a replay in which a logged ACCEPT is dropped is flagged, its descendants' savings are not counted, and the drop counts against G2; otherwise the stage does not ship and the negative result is recorded (on AC reduction is 0.0; `results/S0G4.json`: `passed: false`) | script plus referee |
| **G5 end-to-end held-out gain** (hypothesis arm) | AC live: v0.2.0 (the shadow runs) against v0.2.0 + Stage-0 (enforce, audit on), same tasks and seeds, at least 9 paired runs (3 tasks x 3), held-out split never seen by the loop | Frozen bar and non-vacuity guard: one-sided 95% lower bound of the mean paired held-out gain difference, stratified bootstrap by task, `>= -m`, and a live call reduction `>= 0.10`, where `m` is frozen from the v0.2.0 arm's between-run SE (1.96 SE) before the enforce arm runs (the earlier -0.03 placeholder from R2's naive arm is not a bar) and selection gain is printed beside confirmed gain; if enforce runs drop zero edits (`screen_dropped_an_edit` false) or `ship_decision_passed` is false, G5 reports `undetermined` (`passed: null`) rather than claiming a live result (on AC: `results/S0G5.json`, `passed: null`, undetermined) | held-out evaluator and referee |
| **G6 egress** | zero bytes off machine for `none` and `lint`; golden request body for `jev` | Required: a canary string planted in confirm rows, cache files, env, eval command and a path outside the repo never appears in the captured body; planted secrets of every scrubber pattern are removed or the edit PASSes; a redirect response is not followed; no env-var opt-in exists | test with a local capture server |
| **G7 fail-open fuzz** (graceful degradation) | inject timeout, 400, 401, 403, 404, 429 beyond budget, 500 to 504, redirect, DNS and TLS errors, invalid JSON, schema-valid wrong `model`, missing answer, NaN, boolean `true` as a probability, oversize, corrupt store file, no key, no egress flag | Required: every case PASSes, and the gate's verdict and record are byte-identical to pass-all (differential testing); the circuit opens after 3 | test |
| **G8 audit and kill switch** | synthetic stream, audit at `rho = 0.10`; bad screen: 30% of drops are good edits, power 0.80, so `d = 0.269`; honest screen: `d = 0.042`; 1,000 simulated runs each, `T = 500` audited drops | Required: bad screen trips within 100 audited drops in `>= 80%` of runs; honest screen trips in `<= 5%` of runs by `T = 500` (Ville's inequality gives the bound; the arm checks the code meets it); the trip takes effect only at a stream rotation (checked with the S3 construction: no mid-epoch change) | simulation |

Claimed improvement mechanism: "Jev reads edit text and finds junk the cheap features cannot." Strongest rival: G3(b).
Placebo: G3(a). The mechanism is claimed only if G3 passes on held-out data and G5 holds on fresh seeds; the dev-chosen
`tau`'s selection numbers are reported beside the held-out numbers (AMS Finding 3, winner's curse).

**Vacuous-truth guards, named:** G1's negative controls; G2's `n_good >= 29` floor and its separate Stage-0a check; G3
tested on the large non-good set; G4's refusal to count audited drops or dropped-ACCEPT descendants as saved; G5's
non-vacuity and ship-rule guards (`screen_dropped_an_edit`: if enforce runs dropped zero edits, any call difference is
run noise so G5 reports `undetermined`; and `ship_decision_passed` checked from `ship-decision.json`); G8's
honest-screen arm; every FRR printed beside the drop rate it came from (a screen that drops nothing has FRR 0 and saves
nothing, and fails G4).

## 10. Intentional cuts

| Cut | Why |
|---|---|
| Jev as an accept signal, or any path where Stage-0 returns ACCEPT or shortens a gate | I12. A model probability has no error guarantee; the gate's does |
| Matching selection case ids in the lint | bare integer ids collide with numbered lists (S4) |
| Learned combination of the four Noul scores | One scalar `max` keeps the ROC 1-D and the lock small. A fit on Jev outputs also raises MCA 2.3(b) |
| Online threshold tuning, mid-epoch kill-switch changes | selection on the loop's own data; breaks I10 (S3) |
| Stage-0 on the counterfactual flip probe | The probe costs a few calls per ACCEPT; no saving to buy |
| `alpha / K'` Bonferroni over the passes | Valid under I10 but needs its own proof arm: v0.3.1 |
| Other providers, local models as Stage-0b | Jev's calibrated Noul is the stated target; the plugin seam admits another later |
| Env-var or config-file egress opt-in | persists across repos (S7) |
| Jev on the long-context header, images or Box questions | Not needed for edit text; the header is labelled danger zone |
| Caching Jev decisions across loops (a shared decision cache) | Per-lock store only (I11); shared caches change the trust boundary |

## 11. Build plan

1. **Slice 1, walking skeleton:** seam, adapters, `SCREENED` status and non-zero exit, lock file, Stage-0a, G0 and G7
   against a stub screen. No network code yet. Golden vectors: pass-all parity, one `noop` drop, one `answer_leak`
   drop, one id-collision PASS.
2. **Slice 2, corpus and shadow:** corpus builder from R2 and R2-v2 logs, scorer, G3 on local features only. Decision
   point: if the local rival already clears G4, stop here and ship it.
3. **Slice 3, Jev client:** request builder, scrubber, response validator, store, circuit breaker, spend cap, G6 and G7
   live against a local capture server. The first real call happens here, under the spend cap.
4. **Slice 4, evidence:** shadow on R2-v2 and the planted set, freeze the lock, G1, G2, G4, then G5 live and G8.
5. Design-gate claims map one test per locked claim, as v0.2.0 does; I10 to I14 and G0 to G8 are the claim outline.

## 12. Decisions taken at build time

- The network stage is documented as opt-in, default `none`, per invocation. The install line reads "numpy only unless
  you opt into Stage 0".
- Model pinned to `jev-1.14.0`. The TypeSafe Master Customer Agreement was read before any Jev number was published:
  section 2.3 restricts distillation, imitation and competing services, and says nothing on publishing measurements.
- Junk-rich logs for G4 and G5 come from an agent-code loop (section 1, item 1). A miss there is reported as a miss.

## 13. Mechanism to check map

| Mechanism | Where it lives | Check that proves it |
|---|---|---|
| fail-closed vs fail-open | accept path closed (v0.2.0 `ERROR`); Stage-0 open (I13); startup flags never fail open into egress | G7, G0, G6 |
| differential testing | pass-all vs v0.2.0; error paths vs pass-all; replay parity | G0, G7 |
| vacuous-truth guard | section 9 guards | G1 negative controls, G2 floor, G3, G4, G8 |
| graceful degradation | table in I13, circuit breaker, spend cap, shadow revert | G7, G8 |

## 14. Sources

TypeSafe docs (fetched 2026-12-03): models, api, api/errors, primitives, primitives/noul, confidence, legal; TypeSafe
Master Customer Agreement (2.3(b), 4.1, 4.3); jevmem repo (README, PRIVACY, `docs/cost.md`, `docs/guardrails.md`,
`src/jev.ts`, `results/`); ams-gate v0.1.0 (`DESIGN.md`, `gate.py`, `results/logs/R2/`); ams-gate v0.2.0
(`DESIGN-V02.md`, `bench/STATEMENT.md`); the design-time scripts in `bench/design_time/`.
