"""Counterfactual layer (DESIGN 4, CONTRACTS S5): flip-one-fact probes, discriminate, placebo gate, and the checkout
reference domain (`ams_gate.counterfactual.checkout`)."""

from ams_gate.counterfactual.cli import cli_counterfactual, cli_placebo
from ams_gate.counterfactual.probe import discriminate, flip_test, placebo_gate

__all__ = ["cli_counterfactual", "cli_placebo", "discriminate", "flip_test", "placebo_gate"]
