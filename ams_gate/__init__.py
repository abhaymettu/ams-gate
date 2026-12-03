"""ams-gate: keep only the gains that replicate."""

from ams_gate.contracts import CounterfactualSpec, EvalRecord, InstallManifest, Plan, Verdict
from ams_gate.gate import gate, prior_from
from ams_gate.stats.gstudy import plan

__version__ = "0.1.0"
__all__ = ["CounterfactualSpec", "EvalRecord", "InstallManifest", "Plan", "Verdict", "gate", "plan", "prior_from"]
