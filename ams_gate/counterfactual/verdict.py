"""The v0.2 verdict's `counterfactual` field (DESIGN-V02 11.4): the flip probe's result recorded on the verdict, and
`discriminate` (DESIGN 4.3, unchanged) applied to it.

`flip`: `pass` or `fail` for a discriminating probe, `not_run` when no probe ran or the probe could not discriminate
(rule and rival agree on the flipped case). `placebo`: `fail` when the placebo flip moved the output (a placebo
match, `placebo_passed` True), `pass` when it did not, `not_run` when no discriminating probe carried a placebo fact.
ACCEPT with `flip: fail`, `placebo: fail` or `flip: not_run` becomes UNDISCRIMINATED, exactly as `discriminate`
decides.
"""

from __future__ import annotations

from dataclasses import replace

from ams_gate.contracts import CounterfactualResult, Verdict
from ams_gate.counterfactual.probe import discriminate

NOT_RUN = {"flip": "not_run", "placebo": "not_run"}


def counterfactual_field(cf: CounterfactualResult | None) -> dict[str, str]:
    if cf is None or not cf.discriminates:
        return dict(NOT_RUN)
    placebo = "not_run" if cf.placebo_passed is None else ("fail" if cf.placebo_passed else "pass")
    return {"flip": "pass" if cf.flip_passed else "fail", "placebo": placebo}


def with_counterfactual(verdict: Verdict, cf: CounterfactualResult | None) -> Verdict:
    """The verdict after the probe: `discriminate` decides (only an ACCEPT can change), and the field records the
    probe. A non-ACCEPT verdict runs no probe: its field is `not_run`. An ACCEPT with no probe (`cf` None) or a
    non-discriminating one fails closed to UNDISCRIMINATED (`no_discriminating_probe`), its field `not_run`."""
    if verdict.verdict != "ACCEPT":
        return replace(verdict, counterfactual=dict(NOT_RUN))
    return replace(discriminate(verdict, [] if cf is None else cf), counterfactual=counterfactual_field(cf))
