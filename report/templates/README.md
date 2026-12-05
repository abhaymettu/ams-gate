# ams-gate

The accept step for self-improving agent loops: an edit is kept only when its gain replicates on fresh cases and
seeds the optimizer never saw.

[Install](INSTALL.md) · [Benchmarks](docs/BENCHMARKS.md) · [Design](DESIGN.md) · [For coding agents](AGENTS.md)

## The problem

An optimizer loop (GEPA, Harness², a hill-climb) keeps an edit when it scores higher than its parent on a few runs.
That is selection on measurement error. The kept gain is inflated, the winner's curse, and the inflated score
becomes the bar every later candidate must beat. AMS reports the outcome: of 150 optimizer edits that beat their
parent on τ²-Bench, 22% still led by one standard error on re-evaluation, 71% were noise and 7% were worse (their
figure; their logs are not public, so it is not checked here).

## How it works

`ams-gate` re-tests each winning edit before the loop keeps it, then checks that a rule edit is right for the right
reason.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture-dark.png">
  <img alt="Two-stage gate. A candidate edit enters stage one, a fresh-pair sequential gate that re-scores parent and child on unseen case and seed pairs and drops the edit as REJECT or NOISE; Kelley shrinkage is reported beside it and never decides. Survivors enter stage two, a counterfactual flip probe with a placebo flip, which drops the edit as UNDISCRIMINATED. What passes both is ACCEPT." src="docs/assets/architecture-light.png">
</picture>

- **Fresh pairs.** Parent and child are re-scored on (case, seed) pairs disjoint from every selection run. The
  selection gain is printed beside the fresh `paired_gain` and never decides.
- **Always-valid bound.** A confidence sequence is checked after every batch: ACCEPT when its lower bound clears
  `min_gain`, REJECT when its upper bound falls below it, NOISE when the budget runs out. Looking often does not
  inflate the error rate past `alpha`.
- **Kelley shrinkage.** The fresh gain is shrunk toward the loop's own history of gains and reported as
  `shrunk_gain`. The bound alone decides.
- **Flip probe.** A rule edit names its rule and the strongest rival. The gate flips the one fact the two disagree
  on, and a placebo fact neither uses. An ACCEPT that fails the probe becomes UNDISCRIMINATED.

## Quickstart

```sh
uv tool install git+https://github.com/abhaymettu/ams-gate
ams-gate selftest
ams-gate run --eval-cmd 'python eval.py {candidate} {case} {seed}' --cases confirm.txt --parent v1 --child v2
```

`eval.py` prints one score on its last stdout line. `run` prints a one-line verdict, then the full verdict as JSON.
Exit codes: 0 for ACCEPT, 10 for REJECT, 11 for NOISE and 12 for UNDISCRIMINATED;
13 for FUTILE, 14 for KEEP_SAMPLING and 15 for ERROR (KEEP_SAMPLING: an offline step that wants more rows).

```python
from ams_gate import gate

v = gate(evaluate, parent="v1", child="v2", cases=confirm_cases, selection=selection_records)
if v.verdict == "ACCEPT":
    best_score += v.stored_gain  # incumbent score plus the fresh gain, corrected for stopping early
```

Python 3.10+, numpy only unless you opt into Stage 0, MIT.

## Hand this repo to your agent

Paste into Claude Code, Codex, OpenCode or Cursor at the root of the repo whose loop should keep only the gains
that replicate. The full script is [INSTALL.md](INSTALL.md).

{{install_prompt}}

## Results

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/results-summary-dark.png">
  <img alt="Three bar charts with intervals. GEPA edits kept per run: naive {{R2:naive.edits_kept}}, gated {{R2:ams-gate.edits_kept}}. Held-out gain: naive {{R2:naive.heldout_gain}}, gated {{R2:ams-gate.heldout_gain}}. Wrong rule edits let through: examples-pass {{CF1:undetected_wrong_naive|pct}}, with the flip probe {{CF1:undetected_wrong_flip|pct}}." src="docs/assets/results-summary-light.png">
</picture>

| | naive accept step | with `ams-gate` |
|---|---|---|
| GEPA edits kept per run | {{R2:naive.edits_kept}} {{R2:naive.edits_kept|ci}} | {{R2:ams-gate.edits_kept}} {{R2:ams-gate.edits_kept|ci}} |
| GEPA held-out gain over the seed | {{R2:naive.heldout_gain}} {{R2:naive.heldout_gain|ci}} | {{R2:ams-gate.heldout_gain}} {{R2:ams-gate.heldout_gain|ci}} |
| Wrong rule edits let through | {{CF1:undetected_wrong_naive|pctci}} | {{CF1:undetected_wrong_flip|pctci}} |

Gated GEPA kept fewer edits, and its held-out gain fell inside the naive interval ({{R2:naive.edits_kept|n}} runs per arm). On {{CF1@n}} rule edits written by
Claude Haiku 5.5, the flip probe caught {{CF1:detection_flip|pct}} of the wrong ones (exact McNemar
p = {{CF1:mcnemar_p_flip_vs_naive}}).

Every arm was pre-registered in `bench/STATEMENT.md` before it ran, and every number on this page renders from
`results/*.json`. Null calibration, known-answer power, the optimizer simulation, the AMS protocol replication and
the Harness² demo are in [docs/BENCHMARKS.md](docs/BENCHMARKS.md), with every metric and interval.

## v0.2 evidence

v0.2 makes `mode="auto"` the default: an exact fixed-horizon test for binary scores, a betting e-process for bounded
ones, futility stops for null edits, and a parent-score cache. Each arm below was pre-registered in
`bench/STATEMENT.md`; a missed bar is shown as fail.

{{#arm R2v2}}
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/results-v02-dark.png">
  <img alt="Three bar charts with intervals: null false-ACCEPT rates of the auto gate on three cells against the pre-registered bar, gate calls per gate of the v0.1 and v0.2 gates in the greedy loop simulation, and the held-out gain of GEPA naive versus GEPA with the v0.2 hook on Haiku dyck_languages. Values are in docs/BENCHMARKS.md." src="docs/assets/results-v02-light.png">
</picture>
{{/arm}}

| arm | tests | result | sub-checks |
|---|---|---|---|
| N0v2 | null calibration, auto mode | {{N0v2@status}} | {{N0v2@checks}} |
| K1v2 | planner calibration and estimates | {{K1v2@status}} | {{K1v2@checks}} |
| S1v2 | greedy optimizer simulation, auto mode | {{S1v2@status}} | {{S1v2@checks}} |
| G2 | G-study and D-study recovery | {{G2@status}} | {{G2@checks}} |
| CF2 | counterfactual flip probe, second domain | {{CF2@status}} | {{CF2@checks}} |
| R2v2 | live GEPA loops, cost and held-out gain | {{R2v2@status}} | {{R2v2@checks}} |
| H1v2 | Harness² demo with the v0.2 hook | {{H1v2@status}} | {{H1v2@checks}} |

Every metric, interval and pass bar is in [docs/BENCHMARKS.md](docs/BENCHMARKS.md#evidence-v020-auto-mode).

## v0.3: Stage-0 prescreen

v0.3 adds an optional screen in front of the gate, meant to drop junk edits before they cost eval calls. It reads the
edit's text, never the rows, and it can only drop: a dropped edit ends SCREENED (exit 16) with zero calls, and a
kept edit is gated exactly as in v0.2.0. Off by default; with it off, every verdict is byte-identical to v0.2.0.

- **Stage 0a, `--prescreen lint`.** Local rules for no-op edits (for Python: the same syntax tree once comments,
  layout and a consistent renaming of locals are set aside) and pasted expected answers. Nothing leaves the machine.
- **Stage 0b, `--prescreen jev`.** Asks TypeSafe's Jev (`jev-1.14.0`) whether the edit is junk, only with
  `--allow-egress typesafe` on that run and `TYPESAFE_API_KEY` set. Every failure passes the edit to the gate.
- **Shadow, then enforce.** `--prescreen-mode shadow` (the default) only logs what the screen would drop.
  `enforce` drops under a frozen lock, sends a share of drops through the gate anyway, and turns the screen off when
  those audited drops keep winning.

```sh
ams-gate run --eval-cmd '...' --cases confirm.txt --parent v1 --child v2 \
  --prescreen lint --prescreen-mode enforce --candidate-text v2.py --parent-text v1.py
```

With `jev`, the edit or its diff, its parent, the task brief and the selection traces leave your machine. TypeSafe states it
does not train on requests; anything beyond that is TypeSafe's policy. The secret scrubber is a floor, not a
guarantee. Globs in `.ams-gate/prescreen.deny` withhold whole files; with a deny list, `jev` sends only a diff and
never whole-file text, and an edit it cannot check against the list passes unscreened.

| arm | tests | result | sub-checks |
|---|---|---|---|
| AC | agent-code loop, the Stage-0 corpus | {{AC@status}} | {{AC@checks}} |
| S0G1 | null calibration with screens | {{S0G1@status}} | {{S0G1@checks}} |
| S0G2 | known answer | {{S0G2@status}} | {{S0G2@checks}} |
| S0G3 | rival and placebo | {{S0G3@status}} | {{S0G3@checks}} |
| S0G4 | eval-call reduction | {{S0G4@status}} | {{S0G4@checks}} |
| S0G5 | end-to-end held-out gain | {{S0G5@status}} | {{S0G5@checks}} |
| S0G8 | audit and kill switch | {{S0G8@status}} | {{S0G8@checks}} |

Neither stage cleared its bar. Both screens catch too little of the planted junk (S0G2), they save no eval calls on
these loops (S0G4), and a crude local rival on three text features caught more junk than Jev, though it also drops
good edits (S0G3). Under the ship rule both stay in the tree behind the flag: run them in shadow mode, as a log of
what they would drop, not in enforce. S0G5 is undetermined: the screens dropped no edit in its enforce runs, so its
call difference is run-to-run noise. That rule was added on review, after the run. The corpus plants five of the
design's seven junk classes (`noop`, `restate`, `paste_answers`, `off_task`, `weaken_check`, the last with one row);
it has no deleted-instruction or contradicted-instruction edits, so S0G2 does not cover those two.

Each arm was pre-registered in `bench/STATEMENT-V03.md` before it ran. Every metric is in
[docs/BENCHMARKS.md](docs/BENCHMARKS.md#evidence-v030-stage-0-prescreen).

## Limits

- The sequential bound is asymptotic; its error control is checked by simulation, not proved at small n.
- Fresh pairs need a confirmation pool the optimizer never selected on. Reusing one pool across generations leaks,
  and the gate does not budget that leakage.
- `alpha` holds per decision, not per run, and the gate spends evals a naive loop does not.

The full list, related work and references are in [docs/BENCHMARKS.md](docs/BENCHMARKS.md#limits).

## Citation

```bibtex
@software{mettu_ams_gate,
  author = {Mettu, Abhay},
  title  = {ams-gate: keep only the gains that replicate},
  url    = {https://github.com/abhaymettu/ams-gate}
}
```
