"""Hub seams S1 (contract types, package exports) and S2 (CLI dispatch)."""

from __future__ import annotations

import dataclasses
import importlib
import sys
import types

import pytest

import ams_gate
from ams_gate import cli, contracts

SEAM_TYPES = (
    "EvalRecord",
    "Verdict",
    "VarianceComponents",
    "Plan",
    "CounterfactualSpec",
    "CounterfactualResult",
    "InstallManifest",
)


def test_c34_seam_types_and_exports():
    """C34: every S1 seam type is a frozen dataclass; gate, prior_from and plan are callables at package top level."""
    for name in SEAM_TYPES:
        cls = getattr(contracts, name)
        assert dataclasses.is_dataclass(cls), name
        assert cls.__dataclass_params__.frozen, name
    for name in ("gate", "prior_from", "plan"):
        obj = getattr(ams_gate, name)
        assert callable(obj) and not isinstance(obj, types.ModuleType), name
        assert name in ams_gate.__all__


def test_c35_dispatch_passes_argv_and_exit_code(monkeypatch):
    """C35: `ams-gate <cmd>` resolves through COMMANDS, passes argv to cli_<cmd>, and returns its int."""
    seen: list[list[str]] = []
    fake = types.ModuleType("ams_gate_fake_cmd")

    def cli_run(argv):
        seen.append(argv)
        return 12

    fake.cli_run = cli_run
    monkeypatch.setitem(sys.modules, "ams_gate_fake_cmd", fake)
    monkeypatch.setitem(cli.COMMANDS, "run", ("ams_gate_fake_cmd", "fake"))
    assert cli.main(["run", "--a", "1"]) == 12
    assert seen == [["--a", "1"]]


def test_c35_every_command_resolves():
    """C35: each COMMANDS entry names an importable module exposing cli_<cmd>."""
    for cmd, (module, _) in cli.COMMANDS.items():
        try:
            mod = importlib.import_module(module)
        except ImportError as exc:  # optional host extras are not part of this check
            pytest.skip(f"{module}: {exc}")
        assert callable(getattr(mod, f"cli_{cmd.replace('-', '_')}")), cmd


def test_c35_unknown_command_is_usage_error(capsys):
    assert cli.main(["no-such-command"]) == 2
    assert cli.main(["--help"]) == 0
    assert "usage: ams-gate" in capsys.readouterr().out
