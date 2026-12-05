"""v0.3 Stage-0 evidence arms S0G2 to S0G5 over the recorded AC corpus."""

from __future__ import annotations

import argparse
import shlex
import sys
from pathlib import Path
from typing import Any

from bench import common
from bench.ac.evidence import enforce_lock, load_json
from bench.ac.loop import LOG_ROOT
from bench.ac.scoring import BOOT_RESAMPLES, BOOT_SEED, compute_g2, compute_g3, compute_g4, compute_g5, load_joined

PASS_BARS = {
    "S0G2": "recall >= 0.90 on each claimed planted class; FRR one-sided 95% CP upper <= 0.10 with n_good >= 29; "
            "Stage-0a drops 0 confirmed-good edits and 0 logged ACCEPTs",
    "S0G3": "Fisher placebo p <= 0.05 and run-clustered bootstrap lower bound of Jev minus rival junk recall > 0",
    "S0G4": "eval-call reduction point >= 0.15 and stratified-bootstrap 95% lower bound >= 0.05",
    "S0G5": "paired held-out gain lower bound >= -m and live call reduction >= 0.10",
}


def metric(value: float, n: int) -> dict[str, Any]:
    return common.metric(float(value), n=int(n))


def write_arm(arm: str, *, out: str | None, config: dict[str, Any], seeds: list[int], n: int,
              metrics: dict[str, dict], passed: bool | None, argv: list[str]) -> Path:
    outdir = Path(out) if out else common.RESULTS
    saved = common.RESULTS
    common.RESULTS = outdir
    try:
        return common.write_result(arm, config=config, seeds=seeds, n=n, metrics=metrics, pass_bar=PASS_BARS[arm],
                                   passed=passed, logs="results/logs/AC", command=shlex.join(["python", "-m", "bench.s0", *argv]),
                                   allow_dirty=bool(out), statement=common.STATEMENT_V03)
    finally:
        common.RESULTS = saved


def _lock(args: argparse.Namespace) -> dict[str, Any]:
    return load_json(args.lock) if args.lock else enforce_lock(args.log_root or LOG_ROOT)


def cmd_g2(args: argparse.Namespace, argv: list[str]) -> int:
    rows = load_joined(args.log_root or LOG_ROOT)
    lock = _lock(args)
    tau = float(lock["tau"])
    got = compute_g2(rows, tau)
    metrics: dict[str, dict] = {"n_good": metric(got["n_good"], got["n_good"]),
                                "n_good_jev_unanswered": metric(got["n_good_jev_unanswered"], got["n_good"]),
                                "stage0a.logged_accept_drops": metric(got["lint_logged_accept_drops"], got["n_logged_accepts"])}
    for stage in ("stage0a", "stage0b"):
        for cls, r in got["recall"][stage].items():
            if r["recall"] is not None:  # an empty planted class has n = 0 and no recall (in config)
                metrics[f"{stage}.recall.{cls}"] = metric(r["recall"], r["n"])
        metrics[f"{stage}.frr"] = metric(got["frr"][stage]["rate"], got["frr"][stage]["n"])
        metrics[f"{stage}.frr_cp_upper"] = metric(got["frr"][stage]["cp_upper"], got["frr"][stage]["n"])
    passed = None if got["status"] == "undetermined" else got["status"] == "pass"
    path = write_arm("S0G2", out=args.out, config={"tau": tau, **got}, seeds=[410], n=len(rows), metrics=metrics,
                     passed=passed, argv=argv)
    print(f"S0G2 {got['status']}: wrote {path}", file=sys.stderr)
    return 0 if passed is not False else 1


def cmd_g3(args: argparse.Namespace, argv: list[str]) -> int:
    rows = load_joined(args.log_root or LOG_ROOT)
    lock = _lock(args)
    tau = float(lock["tau"])
    got = compute_g3(rows, tau, boot=args.boot)
    r = got["rival"]
    f = got["fisher"]
    metrics = {
        "placebo.fisher_p": metric(f["p"], f["good_n"] + f["junk_n"]),
        "placebo.junk_drop_rate": metric(f["junk_drops"] / f["junk_n"] if f["junk_n"] else 0.0, f["junk_n"]),
        "placebo.good_drop_rate": metric(f["good_drops"] / f["good_n"] if f["good_n"] else 0.0, f["good_n"]),
        "placebo.good_jev_unanswered": metric(f["good_jev_unanswered"], f["good_n"] + f["good_jev_unanswered"]),
        "rival.jev_junk_recall": metric(r["jev_junk_recall"], f["junk_n"]),
        "rival.rival_junk_recall": metric(r["rival_junk_recall"], f["junk_n"]),
        "rival.recall_difference": metric(r["recall_difference"], f["junk_n"]),
        "rival.bootstrap_lower": metric(r["bootstrap_lower"], f["junk_n"]),
        "rival.jev_dev_frr": metric(r["jev_dev_frr"], r["dev_n_good"]),
        "rival.rival_dev_frr": metric(r["rival_dev_frr"], r["dev_n_good"]),
    }
    passed = None if got["status"] == "undetermined" else got["status"] == "pass"
    path = write_arm("S0G3", out=args.out, config={"tau": tau, **got}, seeds=[410, BOOT_SEED], n=len(rows),
                     metrics=metrics, passed=passed, argv=argv)
    print(f"S0G3 {got['status']}: wrote {path}", file=sys.stderr)
    return 0 if passed is not False else 1


def cmd_g4(args: argparse.Namespace, argv: list[str]) -> int:
    rows = load_joined(args.log_root or LOG_ROOT)
    lock = _lock(args)
    from bench.ac.evidence import frozen_lock_sha

    got = compute_g4(rows, float(lock["tau"]), lock_sha=frozen_lock_sha(lock), rho=float(lock["rho"]), boot=args.boot)
    c = got["calls"]
    red = got["reduction"]
    metrics = {
        "eval_call_reduction.point": metric(red["point"], got["runs"]),
        "eval_call_reduction.bootstrap_lower": metric(red["bootstrap_lower"], got["runs"]),
        "calls.baseline_formula": metric(c["baseline_formula"], got["runs"]),
        "calls.stage0_formula": metric(c["stage0_formula"], got["runs"]),
        "calls.logged": metric(c["logged"], got["runs"]),
        "calls.with_stage0": metric(c["with_stage0"], got["runs"]),
        "calls.baseline_gap": metric(c["baseline_gap"], got["runs"]),
        "dropped_logged_accepts": metric(len(got["dropped_accepts"]), got["runs"]),
        "excluded_descendant_savings": metric(got["excluded_descendant_savings"], got["runs"]),
        "audited_drops_paid": metric(got["audited_drops_paid"], got["drops"]),
    }
    path = write_arm("S0G4", out=args.out, config={"tau": lock["tau"], "rho": lock["rho"], **got}, seeds=[410, BOOT_SEED],
                     n=len(rows), metrics=metrics, passed=got["status"] == "pass", argv=argv)
    print(f"S0G4 {got['status']}: wrote {path}", file=sys.stderr)
    return 0 if got["status"] == "pass" else 1


def cmd_g5(args: argparse.Namespace, argv: list[str]) -> int:
    got = compute_g5(args.log_root or LOG_ROOT, boot=args.boot)
    pd = got["paired_difference"]
    metrics = {
        "paired_difference.point": metric(pd["point"], got["pairs"]),
        "paired_difference.bootstrap_lower": metric(pd["bootstrap_lower"], got["pairs"]),
        "margin": metric(got["margin"], got["pairs"]),
        "live_call_reduction": metric(got["live_call_reduction"], got["pairs"]),
    }
    if got["pairs"]:
        metrics.update({
            "shadow_heldout_gain": metric(got["shadow_heldout_gain"], got["pairs"]),
            "enforce_heldout_gain": metric(got["enforce_heldout_gain"], got["pairs"]),
            "shadow_selection_gain": metric(got["shadow_selection_gain"], got["pairs"]),
            "enforce_selection_gain": metric(got["enforce_selection_gain"], got["pairs"]),
        })
    not_run = str(got["status"]).startswith(("not run", "undetermined"))
    passed = None if not_run else got["status"] == "pass"
    path = write_arm("S0G5", out=args.out, config=got, seeds=[410, BOOT_SEED], n=got["pairs"], metrics=metrics,
                     passed=passed, argv=argv)
    print(f"S0G5 {got['status']}: wrote {path}", file=sys.stderr)
    return 0 if passed is not False else 1


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m bench.s0")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, fn in (("g2", cmd_g2), ("g3", cmd_g3), ("g4", cmd_g4), ("g5", cmd_g5)):
        q = sub.add_parser(name)
        q.set_defaults(fn=lambda a, av, fn=fn: fn(a, av))
        q.add_argument("--log-root", default=None)
        q.add_argument("--lock", default=None)
        q.add_argument("--out", default=None)
        q.add_argument("--boot", type=int, default=BOOT_RESAMPLES)
    return p


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    args = parser().parse_args(argv)
    return int(args.fn(args, argv))


if __name__ == "__main__":
    raise SystemExit(main())
