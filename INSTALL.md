# Install ams-gate

The script an agent follows to put ams-gate on a repo's accept step. The installer prints a summary on stderr and JSON on stdout. Exit 0 means success. For `ams-gate run`, only ACCEPT exits 0.

## Hand this repo to your agent

Paste this into Claude Code, Codex, OpenCode or Cursor, at the root of the repo whose loop should keep only the gains
that replicate:

```text
Add ams-gate at this repo's accept step. Keep the optimizer and evaluator intact.
1. Run `uv tool install git+https://github.com/abhaymettu/ams-gate`. Install the same source in the loop's Python environment.
2. Run `ams-gate doctor .`. Identify selection data and unused cases. Stop if you cannot separate them.
3. Run `ams-gate init .`. Apply the plan with one shared Family and fresh cases per attempt.
4. Run `ams-gate verify .`, `ams-gate selftest` and the repo's own tests. Show the verdicts.
5. On failure revert your patch. If you installed new entry files, back up state and run `ams-gate uninstall .`.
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
   | GEPA | `optimize(...)` in a file importing `gepa` | add `acceptance_criterion=AmsGateAcceptance(evaluate, confirm, seed=seed, family=family, selection_examples=[*train, *val])` |
   | Harness² | `run_domain` / `run_task` / `run_sweep` in a file importing `harness2` | `harness2.patch(evaluate=evaluate, cases=confirm_cases, family=family)` before the run |
   | hill-climb | `if <score> > <best>:` | `if score > best_score and (score := confirmed_score(evaluate, confirm_cases, best_score, score, parent=best, child=child, family=family, selected_on=(batch, seed))) is not None:` |

   Create the family once before the loop. Give each search its own private journal outside version control.
   Reuse the same journal across retries and restarts, including interrupted evaluations.

   ```python
   from ams_gate.integrations.family import Family

   family = Family(journal="decision.sqlite")
   ```

   The default target is new cases. Supply a disjoint panel for each adaptive attempt. The GEPA criterion and
   Harness² patch capture their panel at setup. Recreate the criterion or unpatch and repatch with a new panel
   for another attempt, keeping the same family. Reusing an exposed panel prevents adoption. If the goal is
   repeatability on fixed tasks, use `Family(target="seeds")` with fresh randomness. See the
   [examples and failure cases](tests/test_confirmation_family.py).

   For hill-climb, `best_score` must start as the incumbent's measured score, not a placeholder such as 0: an
   accept stores the incumbent score plus the fresh gain.

   No accept step found: gate a win from the shell with
   `ams-gate run --eval-cmd 'CMD {candidate} {case} {seed}' --cases cases.txt --parent old --child new`.
   Replace `CMD` with your evaluator. Its last line must be a score. Use a file with one case per line.
3. **Install the entry files.** `ams-gate init .` writes `.claude/skills/ams-gate/SKILL.md` for Claude Code and an
   `AGENTS.md` block for Codex, OpenCode, Cursor and any other agent. A file it changes is backed up to
   `.ams-gate/backup/<ts>/` first; a file it did not write is never overwritten. The record is
   `.ams-gate/manifest.json`.
4. **Patch.** Apply each printed patch at its line. `evaluate(candidate, case, seed) -> float` scores one candidate
   on one case; `cases` (GEPA: `confirm`) is a split the optimizer never selected on. Store the incumbent's score
   plus `stored_gain` when available, falling back to `paired_gain`. The hill-climb helper does this for you.
5. **Check.** `ams-gate verify .` (files match the manifest, golden vectors pass) and `ams-gate selftest` (the null
   edit is not accepted, a +3 SE edit is accepted, a selection-only winner is rejected) must exit 0. Then run the
   repo's own tests.
6. **Revert on any failure.** Undo your patch. If this was a new install, back up any ledgers or journals in
   `.ams-gate/` first. Then run `ams-gate uninstall .`. Every managed file is restored byte for byte and
   `.ams-gate/` is removed. `uninstall` refuses when a file changed since `init`; `--force` discards that edit.
   The tool itself stays installed; `uv tool uninstall ams-gate` removes it.
