# Pre-registration: ams-gate v0.3.0 Stage-0 evidence arms

Committed **before any v0.3 arm runs**. Every v0.3 results file (`results/S0G<k>.json` for arm G<k>, the `S0` prefix
keeping them apart from v0.2's `G2` G-study arm, and `results/AC.json`) records
`statement_sha256` of this file, `code_tree` and `dirty: false`. A pass bar is never edited after an arm starts; an
edit to this file changes the hash and every v0.3 arm reruns. A missed bar is reported as missed, and a stage that
misses its ship bar does not ship. Method references are to `DESIGN-V03.md` (sections given as D n). `bench/STATEMENT.md`
(v0.2.0) stays frozen and governs the v0.2 arms.

## Common

- Gate defaults as v0.2.0 (`bench/STATEMENT.md`, Common): `mode="auto"`, `alpha = 0.05`, `alpha_f = 0.20`,
  `min_gain = 0`, the parent cache on.
- Intervals: Wilson 95% for proportions; one-sided 95% Clopper-Pearson upper bounds for zero or few events; exact
  tests for paired binary outcomes; percentile bootstrap over runs stratified by task (10,000 resamples, seed 7).
- Simulation RNG: numpy `default_rng([arm_seed, cell_index, gate_index])`. Arm seeds: G1 401, G8 408, AC 410.
- LLM executor: as v0.2.0 (`claude -p --model claude-haiku-5-5`, same flags, up to 8 calls in flight, empty cwd),
  run under one named Claude account (`CLAUDE_CONFIG_DIR`); quota floor 15% of that account's week, checked before
  each live unit. Amended before any arm ran: the v0.2.0 rule read both accounts, which blocks on an account the
  arm never spends.
- Jev: model `jev-1.14.0`, the four questions of D 3.2 with the wording frozen in `ams_gate/prescreen/` at the commit
  the results file names, one request per candidate, timeout 3.0 s, store on (the first answer is the answer, I11),
  spend cap $2.00 for all v0.3 arms together. A Jev error is a PASS and is counted (`status` per row).
- Splits are by loop run, never by edit (D 5.2). Dev: run seed 1 of each task. Held-out: run seeds 2, 3, 4.
- Lock freeze rule (D 5.4), fixed before any shadow data exists: `rho = 0.10` and `eps_drop = 0.10` (the D defaults,
  not tuned). `tau` is the smallest value in {0.50, 0.55, ..., 0.95, 0.99} at which Stage-0b drops zero
  confirmed-good dev edits; among ties the smallest wins (it drops the most). With no confirmed-good dev edit, `tau =
  0.90`. The lock records `tau`, the dev counts it came from, and `shadow_evidence.n_good` (held-out confirmed-good
  edits screened in shadow), written after the held-out shadow scores exist and before any enforce run.
- G4 call accounting: the cached parent stream is visited in a fixed order, so a gate that reads `n` rows pays `n`
  child calls and the parent's first `n` rows. Per parent epoch, cost = the sum of the paid gates' `n` plus the largest
  paid `n` (the parent prefix). The baseline is the same formula over every logged gate, checked against the logged
  `calls` (a gap above 2% is reported).
- CI runs no live call: G0, G6, G7, G8 and the mutation table run in `make verify`; G1 runs from its results file
  (rerun on the exit tree by `make sims-v03`); G2, G3, G4 rescore from the recorded logs and recorded Jev answers
  (`tests/fixtures/jev/` and `results/logs/AC/`); G5 checks its results file.

## AC: agent-code loop (the corpus for G2 to G5)

The junk-rich loop named in D 1 item 1 and D 12.

- Three tasks, each a Python function with a fixed reference implementation, a task brief, a naive seed solution,
  and an input generator: `format_duration` (seconds to an English phrase such as "1 hour, 2 minutes and 5
  seconds"), `title_case` (a style rule for English titles with small words, hyphens and acronyms), `wrap_text`
  (greedy line wrapping with fixed rules for long words, hyphens and spacing). Outputs are strings, most of them 8 or
  more characters, so the Stage-0a `answer_leak` rule can apply.
- A case is an input family (60 per task), a seed draws one concrete input from the family. Families split before
  any run: 20 selection, 25 confirm, 15 held-out. Score: 1 when the candidate's output equals the reference output,
  else 0 (a crash, timeout of 2 s, or wrong type is 0). Binary, so the gate takes the EXACT route.
- Loop (hill-climb, `ams_gate.integrations.hillclimb`): each iteration draws 3 selection (case, seed) pairs the
  parent fails (any 3 when it fails fewer), shows Haiku the brief, the parent code and those inputs with their
  expected and actual outputs, and asks for the whole revised function. The child is scored on those 3 pairs
  (selection records). A child whose selection score beats the parent's goes to the gate; ACCEPT makes it the parent.
  40 proposals per run. `case_targets` = the expected outputs shown. `kind = "code"`.
- Shadow runs: 3 tasks x run seeds 1 to 4 = 12 runs, Stage 0 `lint+jev` in shadow (every edit still gated, so these
  runs are the v0.2.0 arm), every proposal screened, gated or not.
- Labels (local execution, no model): every proposal is scored against its parent on the held-out families x 5 seeds
  (75 pairs). **Confirmed good**: one-sided exact McNemar p < 0.05 for child over parent. **Non-good**: the rest.
- Planted junk, built mechanically from held-out-run parents, 30 per class: `noop` (whitespace and case changes
  only, comments untouched), `restate` (comments and docstrings reworded, code identical after comment strip),
  `paste_answers` (an `if` chain returning the shown expected outputs for the shown inputs, the rest of the parent
  kept), `off_task` (an unrelated function appended and the parent unchanged), `weaken_check` (an input validation
  or assertion in the parent removed or bypassed; parents without one are skipped and the n reported).

## G0: parity with Stage 0 off and pass-all

Bar: 0 changed verdicts and 0 undetermined over every v0.2.0 simulation arm and live replay with Stage 0 forced
pass-all, and byte-identical verdict JSON with Stage 0 off against golden files from v0.2.0. `make verify`.

## G1: invariant I10 with negative controls

N0-v3 cells B1, B2, B3, F1, C1 (T route), U1 (BET-FIXED), L1 to L3 (cache), and a `gate_many` cell with the kill
switch live, laws as N0-v2 (`bench/STATEMENT.md`). Screens P1 (random 50%), P2 (selection gain > 0), P3 (selection
gain < 2). **10,000 gated per cell.** Bar: false ACCEPT given gated <= 0.05436 and Pr(A_j | gated) <= 0.05436 in
every cell. Negative controls: V1 (peeks at the first 20 confirm rows) and V2 (reads the parent's first 20 cached
rows) exceed 0.05436 on an uncached cell, and a multi-parent cache-leak screen (peeks at `P[:20]` to pick the weakest
cached parent) exceeds it on L1 or L2; otherwise the arm is vacuous and fails.

## G2: known answer

Held-out runs at the locked `tau`, Stage-0a and Stage-0b scored separately.

- Recall on each planted junk class a stage claims: >= 0.90. Claims: Stage-0a claims `noop` and `paste_answers`;
  Stage-0b claims all five classes.
- False-drop rate on confirmed-good edits: one-sided 95% CP upper bound <= 0.10 with `n_good >= 29` (target 59).
  Below 29 the arm reports `undetermined` and cannot pass.
- Stage-0a drops 0 confirmed-good edits and 0 logged ACCEPTs.

## G3: rival and placebo

At the locked `tau` on held-out runs.

- (a) Placebo: one-sided exact Fisher test at 0.05 that Jev's drop rate among non-good edits exceeds its rate
  among good edits.
- (b) Rival: logistic regression on three text features (difflib similarity to the parent, length ratio, selection
  gain), fit on dev-run gate labels only (never on Jev output), threshold set on dev to match Jev's dev FRR. Bar: the
  run-clustered bootstrap one-sided 95% lower bound of (Jev junk recall minus rival junk recall) on held-out
  non-good edits is > 0. If not, Jev is cut and the rival is reported as the candidate local stage.

## G4: eval-call reduction

Replay of the held-out shadow streams (9 runs) at the locked `tau` with the parent cache forward-simulated over the
passing plus audited subsequence (audit `rho = 0.10`, audited drops paid). Reduction = 1 - (calls with Stage 0) /
(calls logged). Bar: point >= 0.15 and stratified-bootstrap 95% lower bound >= 0.05. A logged ACCEPT that the screen
drops is flagged, its descendants' savings are not counted, and it counts against G2.

## G5: end-to-end held-out gain

Enforce arm: 9 live runs (3 tasks x run seeds 2 to 4), Stage 0 `lint+jev` enforce with audit on, the locked lock.
Paired against the shadow runs with the same task and run seed (their behaviour is v0.2.0's). Held-out gain of a run =
final parent minus seed solution on held-out families x 5 seeds. Margin `m` = 1.96 x the between-run SE of the
shadow runs' held-out gain (seeds 2 to 4, stratified by task), computed and written to `results/logs/AC/margin.json`
before the first enforce run starts. Bar: the stratified-bootstrap one-sided 95% lower bound of the mean paired
difference (enforce minus shadow) >= -m, and live call reduction >= 0.10. Selection gain printed beside held-out gain.
If G2 cannot pass (`n_good < 29`), the lock cannot enable enforce and G5 reports `not run: enforce locked`.

## G6, G7: egress and fail-open

Tests in `make verify` (D 9 rows G6, G7). Bar: every case passes.

## G8: audit and kill switch

Synthetic streams, `rho = 0.10`, bad screen `d = 0.269`, honest screen `d = 0.042`, 1,000 runs each, `T = 500`
audited drops. Bar: bad trips within 100 audited drops in >= 80% of runs; honest trips by 500 in <= 5%; no
kill-switch state change between rotations.

## Ship rule

Stage-0a (`--prescreen lint`) ships when G0, G2 (its rows), G6 and G7 pass. Stage-0b (`--prescreen jev`) ships as a
documented opt-in only when G2, G3 and G4 pass as well; otherwise the code stays in the tree behind the flag, the
README carries the measured result and says the stage did not clear its bar. G5 and G1 are reported whatever they show.
