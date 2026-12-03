# Install ams-gate

The script an agent follows to put ams-gate on a repo's accept step. Every `ams-gate` command prints a human summary
on stderr and one JSON document on stdout; exit 0 means ok.

## Hand this repo to your agent

Paste this into Claude Code, Codex, OpenCode or Cursor, at the root of the repo whose loop should keep only the gains
that replicate:

```text
Install ams-gate in this repo and gate its accept step.
1. `uv tool install git+https://github.com/abhaymettu/ams-gate`; if the loop is Python, also install that same source into the project's environment (for example `uv pip install --python .venv/bin/python <source>`).
2. `ams-gate doctor .` prints the plan and, for each accept step it finds, the file:line and a one-line patch.
3. `ams-gate init .`, then apply each printed patch at its line, adapted to the loop's names, and change nothing else.
4. `ams-gate verify .` and `ams-gate selftest` must exit 0; then run this repo's own tests.
5. On any failure, revert your patch and run `ams-gate uninstall .`.
```

## The script

1. **Install.** `uv tool install git+https://github.com/abhaymettu/ams-gate` (the package is not on PyPI). A Python
   loop imports ams-gate, so install the same source into the project's environment too:
   `uv pip install --python .venv/bin/python git+https://github.com/abhaymettu/ams-gate`, or `uv add` / `pip install`
   with that URL. Check: `ams-gate --help` exits 0.
2. **Diagnose.** `ams-gate doctor .` writes nothing. It names the agent harnesses it found (`.claude/`, `CLAUDE.md`,
   `AGENTS.md`, `.codex/`, `opencode.json`, `.cursor/rules/`), the files `init` would write, and each accept step it
   recognised, with the one-line patch for that line:

   | accept step | recognised by | patch |
   |---|---|---|
   | GEPA | `optimize(...)` in a file importing `gepa` | add `acceptance_criterion=AmsGateAcceptance(evaluate, confirm, seed=<this call's seed>)` |
   | Harness² | `run_domain` / `run_task` / `run_sweep` in a file importing `harness2` | `harness2.patch(evaluate=..., cases=...)` before the run |
   | hill-climb | `if <score> > <best>:` | `if score > best_score and (score := confirmed_score(evaluate, cases, best_score, score, parent=best, child=child, selected_on=(batch, seed))) is not None:` |

   For hill-climb, `best_score` must start as the incumbent's measured score, not a placeholder such as 0: an
   accept stores the incumbent score plus the fresh gain.

   No accept step found: gate a win from the shell with
   `ams-gate run --eval-cmd 'CMD {candidate} {case} {seed}' --cases cases.txt`.
3. **Install the entry files.** `ams-gate init .` writes `.claude/skills/ams-gate/SKILL.md` for Claude Code and an
   `AGENTS.md` block for Codex, OpenCode, Cursor and any other agent. A file it changes is backed up to
   `.ams-gate/backup/<ts>/` first; a file it did not write is never overwritten. The record is
   `.ams-gate/manifest.json`.
4. **Patch.** Apply each printed patch at its line. `evaluate(candidate, case, seed) -> float` scores one candidate
   on one case; `cases` (GEPA: `confirm`) is a split the optimizer never selected on. Store the incumbent's score
   plus the verdict's `paired_gain`, never the selection score, as the new best.
5. **Check.** `ams-gate verify .` (files match the manifest, golden vectors pass) and `ams-gate selftest` (the null
   edit is not accepted, a +3 SE edit is accepted, a selection-only winner is rejected) must exit 0. Then run the
   repo's own tests.
6. **Revert on any failure.** Undo the patch, then `ams-gate uninstall .`: every file is restored byte for byte and
   `.ams-gate/` is removed. `uninstall` refuses when a file changed since `init`; `--force` discards that edit.
   The tool itself stays installed; `uv tool uninstall ams-gate` removes it.
