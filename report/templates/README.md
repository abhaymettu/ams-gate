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

`eval.py` prints one score on its last stdout line. `run` prints a one-line verdict on stderr and the full verdict as
JSON on stdout; the exit code is 0 for ACCEPT, 10 for REJECT, 11 for NOISE and 12 for UNDISCRIMINATED.

```python
from ams_gate import gate

v = gate(evaluate, parent="v1", child="v2", cases=confirm_cases, selection=selection_records)
if v.verdict == "ACCEPT":
    best_score += v.paired_gain  # incumbent score plus the fresh gain, never the selection score
```

Python 3.10+, numpy only, MIT.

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
