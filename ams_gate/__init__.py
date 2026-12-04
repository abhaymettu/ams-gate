"""ams-gate: keep only the gains that replicate."""

from ams_gate.auto.engine import Gate
from ams_gate.auto.many import gate_many
from ams_gate.contracts import CounterfactualSpec, EvalRecord, InstallManifest, Plan, State, Verdict
from ams_gate.gate import gate, prior_from
from ams_gate.stats.gstudy import plan

__version__ = "0.2.0"
__all__ = ["CounterfactualSpec", "EvalRecord", "Gate", "InstallManifest", "Plan", "State", "Verdict", "gate",
           "gate_many", "plan", "prior_from"]
