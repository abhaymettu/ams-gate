# ams-gate

`ams-gate` checks whether an edit still beats its parent on fresh data before GEPA, Harness² or a hill-climb keeps it. Search can pick a lucky winner. The gate tests both versions on the same cases and seeds, leaving out the scores that picked the edit.

In an [offline replay](results/R1.json) on BBH `{{R1@config.task}}`, GEPA kept {{R1@n}} edits. **The gate accepted {{R1/ACCEPT.*}}, and all {{R1/ACCEPT.replicate}} held up on held-out cases.** The other {{R1/NOISE.*}} came back `NOISE`, with too little evidence to call a gain or a loss. {{R1/NOISE.replicate}} of those did hold up, so the gate missed {{R1/NOISE.replicate}} of {{R1/*.replicate}} real gains. It also turned away both edits that made things worse.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture-dark.png">
  <img alt="The optimizer proposes an edit. The gate scores both versions on matched cases and seeds. Only ACCEPT replaces the parent." src="docs/assets/architecture-light.png">
</picture>

[Run the example with uv](#try-it) · [Hand it to your agent](#hand-it-to-your-agent) · [Results](#results) · [Install](INSTALL.md)

**New since v0.3.0** · [Share one error budget across retries](#repeated-attempts), separate fixed-task retests from new cases, and [check judge bias, repeatability and equivalence](#evaluation-tools).

## Try it

Both `lstrip` and `strip` remove leading spaces. Which would you keep if spaces can appear at either end? From a clone with [uv](https://docs.astral.sh/uv/) and Python 3.10+, run this local comparison.

```sh
uv run --no-project --with . python - <<'PY'
from string import ascii_letters
from ams_gate.integrations.family import Family

clean = {"raw": str, "lstrip": str.lstrip, "strip": str.strip}

def score(version, case, seed):
    return clean[version](f" {case} ") == case

family = Family()
_, results = family.compare(
    score, parent="raw", children=["lstrip", "strip"],
    cases=list(ascii_letters), selection=[], state_dir=None,
)
for edit, v in results.items():
    print(edit, v.verdict, v.route)
PY
```

```text
lstrip NOISE EXACT
strip ACCEPT EXACT
```

`lstrip` still leaves a trailing space, so it ties the parent. Only `strip` wins. The boolean score selects the exact paired test. The edits were fixed in advance, so they share the same cases and split the error budget.

## Hand it to your agent

Paste this at the root of the repo that runs your optimizer. [Setup and rollback](INSTALL.md)

{{install_prompt}}

## Repeated attempts

A new seed tells you whether a result repeats on the same tasks. To test whether it carries to new tasks, give each attempt its own untouched cases. Use `group=` to prevent related cases from counting as independent evidence.

Create one [Family](ams_gate/integrations/family.py) before the search. Pass it to the [accept hook](INSTALL.md#the-script) as `family=family`. Reopen the same journal if the process restarts.

```python
from ams_gate.integrations.family import Family

family = Family(journal="decision.sqlite")
```

The family reserves cases and spends part of `alpha` before scoring. A crash still counts. For a fixed set of competitors, `family.compare` shares a panel and divides that attempt's level across them. Hooks without an explicit family retest fixed tasks with fresh seeds (`target="seeds"`). A standalone `gate()` has its own per-call level.

## Evaluation tools

- [Judge calibration](ams_gate/stats/judge_cal.py). Use `ams-gate judge-cal` with human labels to estimate judge error and correct a pass rate.
- [Repeatability](ams_gate/stats/reliability.py). `reliability_summary` estimates how often at least one of k attempts succeeds (`pass@k`) and how often all succeed (`pass^k`).
- [Equivalence](ams_gate/stats/core.py). Set a margin before comparing paired scores. `wilcoxon_tost` reports exact signed-rank tests and a Hodges-Lehmann interval. Holm and Benjamini-Hochberg adjustments are available separately.

The [optional rule probe](ams_gate/counterfactual/) flips a fact that separates a proposed rule from a rival. A failed or inconclusive probe turns an `ACCEPT` into `UNDISCRIMINATED`.

[Other fixes](tests/test_audit_p1.py) cover evaluator identity in the parent cache, tied scores at the futility check and evaluation command timeouts.

## Results

The original [GEPA comparison](docs/BENCHMARKS.md#r2-gepa-naive-versus-gepa-gated) ran {{R2:naive.edits_kept|n}} times per arm. The gate kept fewer edits and spent extra evaluations. The held-out gains had overlapping intervals.

| Mean per run | GEPA | GEPA with gate |
|---|---:|---:|
| Edits kept | {{R2:naive.edits_kept}} | {{R2:ams-gate.edits_kept}} |
| Held-out gain | {{R2:naive.heldout_gain}} {{R2:naive.heldout_gain|ci}} | {{R2:ams-gate.heldout_gain}} {{R2:ams-gate.heldout_gain|ci}} |
| Extra gate calls | {{R2:naive.gate_calls}} | {{R2:ams-gate.gate_calls}} |

On [{{CF1@n}} checkout rule edits](docs/BENCHMARKS.md#cf1-counterfactual-discriminator), {{CF1:undetected_wrong_naive|pct}} of all edits passed the examples despite being wrong. With the flip probe that share fell to {{CF1:undetected_wrong_flip|pct}}. The probe caught {{CF1:detection_flip|pct}} of wrong edits.

The later [auto gate](DESIGN-V02.md) met its live GEPA cost target and missed its held-out gain target. The live runs predate the shared retry budget.

<details>
<summary>Auto mode results and intervals</summary>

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
| H1v2 | Harness² demo on fixed tasks | {{H1v2@status}} | {{H1v2@checks}} |

{{#arm S1v2}}
In the simulation with continuous scores, each check took fewer evaluations. Auto mode checked more edits per run, bringing total confirmation calls to {{S1v2:continuous.total_gate_calls_ratio}} times the v0.1 count.
{{/arm}}

Every metric, interval and pass bar is in [docs/BENCHMARKS.md](docs/BENCHMARKS.md#evidence-v020-auto-mode).

</details>

<details>
<summary>Optional prescreen results and data sent to TypeSafe</summary>

| arm | tests | result | sub-checks |
|---|---|---|---|
| AC | agent-code loop, the Stage-0 corpus | {{AC@status}} | {{AC@checks}} |
| S0G1 | null calibration with screens | {{S0G1@status}} | {{S0G1@checks}} |
| S0G2 | known answer | {{S0G2@status}} | {{S0G2@checks}} |
| S0G3 | rival and placebo | {{S0G3@status}} | {{S0G3@checks}} |
| S0G4 | eval-call reduction | {{S0G4@status}} | {{S0G4@checks}} |
| S0G5 | end-to-end held-out gain | {{S0G5@status}} | {{S0G5@checks}} |
| S0G8 | audit and kill switch | {{S0G8@status}} | {{S0G8@checks}} |

Neither stage cleared its bar. The local lint screen and TypeSafe's Jev missed too many planted edits and saved no evaluation calls on the agent-code loops. Neither dropped an edit in the held-out runs, so the gain comparison is undetermined. See the [prescreen benchmarks](docs/BENCHMARKS.md#evidence-v030-stage-0-prescreen) for corpus limits and the post-run decision rule.

Prescreening is off by default. For experiments, start in shadow mode. [PreScreenInput](ams_gate/prescreen/types.py) now accepts `kind="spec"` alongside prompts and code. Lint runs locally. Jev requires `--allow-egress typesafe` on each invocation and `TYPESAFE_API_KEY`. Edit text or diffs, parent text, task briefs and selection traces can leave the machine. Review the [limits](docs/BENCHMARKS.md#limits) before sending anything sensitive.

</details>

In the [AMS study](docs/BENCHMARKS.md#references) of 150 optimizer edits on τ²-Bench, 22% still led by one standard error on re-evaluation. Their logs are private, so that figure is quoted, not checked. The replay above used a different task and model.

[All benchmarks and limits](docs/BENCHMARKS.md) · [Design](DESIGN.md) · [Development](AGENTS.md) · [MIT license](LICENSE)

## Citation

```bibtex
@software{mettu_ams_gate,
  author = {Mettu, Abhay},
  title  = {ams-gate: keep only the gains that replicate},
  url    = {https://github.com/abhaymettu/ams-gate}
}
```
