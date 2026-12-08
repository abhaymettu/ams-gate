"""`ams-gate <command>`: dispatch only. Owner: lead. Each command lives in its packet's module as `cli_<name>(argv) -> int`.

Exit codes for `run`: 0 ACCEPT, 10 REJECT, 11 NOISE, 12 UNDISCRIMINATED, 13 FUTILE, 14 KEEP_SAMPLING, 15 ERROR, 16 SCREENED,
2 usage error. Stage-0b egress is opt-in per invocation with `run --allow-egress typesafe`.
"""

from __future__ import annotations

import importlib
import sys

COMMANDS: dict[str, tuple[str, str]] = {
    "run": ("ams_gate.gate", "gate a child against its parent on fresh (case, seed) pairs"),
    "plan": ("ams_gate.auto.planner", "auto plan (horizon, MDE) from a pilot or the loop's history; v0.1 --pilot form"),
    "report": ("ams_gate.auto.many", "loop ledger: gates, selection shrinkage, realized vs planned SE, false-keep bound"),
    "judge-cal": ("ams_gate.stats.judge_cal", "bias-corrected judge calibration (Rogan-Gladen, PPI++, Kish N_eff)"),
    "counterfactual": ("ams_gate.counterfactual", "flip-one-fact probe of an edit's stated rule vs its rival"),
    "placebo": ("ams_gate.counterfactual", "gate an edit against its placebo"),
    "doctor": ("ams_gate.install", "detect the agent harness and accept steps; print the plan"),
    "init": ("ams_gate.install", "install additively, with backup and manifest"),
    "verify": ("ams_gate.install", "check an install against its manifest, then run selftest"),
    "selftest": ("ams_gate.install", "golden vectors: null edit not accepted, +3 SE accepted, selection-only rejected"),
    "uninstall": ("ams_gate.install", "restore every file byte for byte from the manifest"),
}
RUN_EXIT = {"ACCEPT": 0, "REJECT": 10, "NOISE": 11, "UNDISCRIMINATED": 12, "FUTILE": 13, "KEEP_SAMPLING": 14,
            "ERROR": 15, "SCREENED": 16}


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help") or argv[0] not in COMMANDS:
        print("usage: ams-gate <command> [args]\n")
        for name, (_, doc) in COMMANDS.items():
            print(f"  {name:<15}{doc}")
        return 0 if argv and argv[0] in ("-h", "--help") else 2
    module = importlib.import_module(COMMANDS[argv[0]][0])
    fn_name = f"cli_{argv[0].replace('-', '_')}"
    return int(getattr(module, fn_name)(argv[1:]))


if __name__ == "__main__":
    raise SystemExit(main())
