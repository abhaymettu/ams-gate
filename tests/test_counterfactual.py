"""S5 packet tests: probe semantics (C63 to C66), CLI, checkout domain, sandbox, and the CF1 runner (C77)."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

import pytest

from ams_gate.cli import main
from ams_gate.contracts import CounterfactualResult, CounterfactualSpec
from ams_gate.counterfactual import discriminate, flip_test, placebo_gate
from ams_gate.counterfactual.checkout import ALL_CASES, FACTS, N_VISIBLE, make_task, parse_reply, run_applies, truth
from ams_gate.counterfactual.probe import expr_fn, expr_names, probe_keeps
from bench import cf1, common

RULE = "member and coupon"
RIVAL = "member and bulk"
BASE = {"member": True, "total_over": False, "coupon": True, "first_order": False, "bulk": True}


def _spec(**kw: Any) -> CounterfactualSpec:
    d: dict[str, Any] = {"task_id": "t", "rule": RULE, "rival": RIVAL, "base_case": BASE, "flip_fact": "coupon"}
    return CounterfactualSpec(**{**d, **kw})


# C63: flip_test scores the agent on the flipped case against the oracle; rule and rival decide discriminates.
def test_c63_flip_passes_only_when_agent_matches_oracle_on_flip() -> None:
    oracle = expr_fn(RULE)
    good = flip_test(_spec(), agent=expr_fn(RULE), oracle=oracle)
    bad = flip_test(_spec(), agent=expr_fn(RIVAL), oracle=oracle)
    assert (good.discriminates, good.flip_passed) == (True, True)
    assert (bad.discriminates, bad.flip_passed) == (True, False)
    # Both agree on the base case: only the flip tells them apart.
    assert expr_fn(RULE)(BASE) == expr_fn(RIVAL)(BASE)
    # Flipping a fact neither rule reads cannot discriminate.
    assert flip_test(_spec(flip_fact="first_order"), expr_fn(RULE), oracle).discriminates is False


def test_c63_oracle_cmd_reads_case_json_on_stdin(tmp_path: Path) -> None:
    script = tmp_path / "oracle.py"
    script.write_text("import json, sys\nc = json.load(sys.stdin)\nprint(json.dumps(c['member'] and c['coupon']))\n")
    spec = _spec(oracle_cmd=f"{sys.executable} {script}")
    assert flip_test(spec, agent=expr_fn(RULE)).flip_passed is True  # 'false' from the command equals False
    assert flip_test(spec, agent=expr_fn(RIVAL)).flip_passed is False
    with pytest.raises(ValueError, match="no oracle"):
        flip_test(_spec(), agent=expr_fn(RULE))


def test_c63_rule_and_rival_default_to_spec_expressions() -> None:
    r = flip_test(_spec(rule="order['member'] and order.get('coupon')"), expr_fn(RULE), expr_fn(RULE))
    assert r.discriminates is True
    with pytest.raises(ValueError):
        flip_test(_spec(rule="fix when has_bug"), expr_fn(RULE), expr_fn(RULE))


def test_expressions_never_execute_code() -> None:
    for bad in ("__import__('os').system('true')", "member.__class__", "(lambda: 1)()", "member + 1", "[member]"):
        with pytest.raises(ValueError):
            expr_fn(bad)
    assert expr_names("not member or (coupon == bulk)") == {"member", "coupon", "bulk"}
    with pytest.raises(ValueError, match="not a fact"):
        expr_fn("ghost")(BASE)


def test_flip_rejects_unknown_or_nonboolean_fact() -> None:
    with pytest.raises(ValueError):
        flip_test(_spec(flip_fact="nope"), expr_fn(RULE), expr_fn(RULE))
    with pytest.raises(TypeError):
        flip_test(_spec(base_case={**BASE, "coupon": 3}), expr_fn(RULE), expr_fn(RULE))


# C65: a placebo flip that moves the output as the real flip did sets placebo_passed True; one that does not, False.
def test_c65_placebo_flip_moving_output_sets_placebo_passed() -> None:
    def surface(case: dict) -> bool:  # reacts to coupon and to the irrelevant first_order alike
        return case["coupon"] and not case["first_order"]

    spec = _spec(placebo_fact="first_order")
    moved = flip_test(spec, agent=surface, oracle=expr_fn(RULE))
    assert moved.flip_passed is True and moved.placebo_passed is True
    still = flip_test(spec, agent=expr_fn(RULE), oracle=expr_fn(RULE))
    assert still.flip_passed is True and still.placebo_passed is False
    assert flip_test(_spec(), expr_fn(RULE), expr_fn(RULE)).placebo_passed is None


# C66: discriminate precedence and field preservation, against a real gate verdict.
def test_c66_discriminate_on_real_verdict() -> None:
    v = placebo_gate(lambda c, s: 1.0 - 0.1 * (int(c[1:]) % 2), lambda c, s: 0.0, cases=[f"c{i}" for i in range(30)],
                     mode="fixed",
                     max_pairs=30, min_pairs=20)
    assert v.verdict == "ACCEPT"
    ok, nd = CounterfactualResult("a", True, True, False), CounterfactualResult("b", False, False, True)
    assert discriminate(v, [ok, nd]) == v
    for none in (nd, [nd], []):  # P1-1: no discriminating probe vouches for nothing, so ACCEPT fails closed
        nd_v = discriminate(v, none)
        assert (nd_v.verdict, nd_v.stop_reason) == ("UNDISCRIMINATED", "no_discriminating_probe")
    pm = discriminate(v, [ok, CounterfactualResult("c", True, True, True)])
    assert (pm.verdict, pm.stop_reason) == ("UNDISCRIMINATED", "placebo_matched")
    ff = discriminate(v, [CounterfactualResult("c", True, True, True), CounterfactualResult("d", True, False, None)])
    assert (ff.verdict, ff.stop_reason) == ("UNDISCRIMINATED", "flip_failed")
    assert {k: x for k, x in ff.to_dict().items() if k not in ("verdict", "stop_reason")} == {
        k: x for k, x in v.to_dict().items() if k not in ("verdict", "stop_reason")}
    for cf in (ok, nd, CounterfactualResult("c", True, True, True), CounterfactualResult("d", True, False, None)):
        assert probe_keeps(cf) == (discriminate(v, cf) == v)


# C64: placebo_gate is gate(child=edit, parent=placebo) on the same fresh pairs.
def test_c64_placebo_gate_roles_and_pairs() -> None:
    seen: dict[str, list] = {"edit": [], "placebo": []}

    def edit(c: str, s: int) -> float:
        seen["edit"].append((c, s))
        return 0.1 * (int(c[1:]) % 2)  # per-case spread: a zero-variance sample never decides (C17)

    def placebo(c: str, s: int) -> float:
        seen["placebo"].append((c, s))
        return 1.0

    v = placebo_gate(edit, placebo, cases=[f"c{i}" for i in range(30)], mode="fixed", max_pairs=30, min_pairs=20)
    assert v.verdict == "REJECT" and v.paired_gain == pytest.approx(-0.95)  # edit worse than placebo: child is edit
    assert seen["edit"] == seen["placebo"] and len(seen["edit"]) == 30


def _write(path: Path, text: str) -> str:
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_cli_counterfactual_exit_codes_and_json(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    rule_py = _write(tmp_path / "rule.py", "import json,sys\nc=json.load(sys.stdin)\nprint(c['member'] and c['coupon'])\n")
    rival_py = _write(tmp_path / "rival.py", "import json,sys\nc=json.load(sys.stdin)\nprint(c['member'] and c['bulk'])\n")
    spec = {"task_id": "t", "rule": RULE, "rival": RIVAL, "base_case": BASE, "flip_fact": "coupon",
            "placebo_fact": "first_order"}
    spec_path = _write(tmp_path / "spec.json", json.dumps(spec))
    py = sys.executable
    assert main(["counterfactual", "--spec", spec_path, "--agent-cmd", f"{py} {rule_py}", "--oracle-cmd",
                 f"{py} {rule_py}"]) == 0
    out = capsys.readouterr()
    assert json.loads(out.out) == {"task_id": "t", "discriminates": True, "flip_passed": True, "placebo_passed": False}
    assert "PASS" in out.err
    assert main(["counterfactual", "--spec", spec_path, "--agent-cmd", f"{py} {rival_py}", "--oracle-cmd",
                 f"{py} {rule_py}"]) == 1
    assert "flip_failed" in capsys.readouterr().err
    both = _write(tmp_path / "both.json", json.dumps([spec, {**spec, "task_id": "u"}]))
    assert main(["counterfactual", "--spec", both, "--agent-cmd", f"{py} {rule_py}", "--oracle-cmd",
                 f"{py} {rule_py}"]) == 0
    assert [r["task_id"] for r in json.loads(capsys.readouterr().out)] == ["t", "u"]
    # usage errors: no oracle anywhere, unknown spec field, agent command that fails
    assert main(["counterfactual", "--spec", spec_path, "--agent-cmd", f"{py} {rule_py}"]) == 2
    bad = _write(tmp_path / "bad.json", json.dumps({**spec, "extra": 1}))
    assert main(["counterfactual", "--spec", bad, "--agent-cmd", "x", "--oracle-cmd", "x"]) == 2
    assert main(["counterfactual", "--spec", spec_path, "--agent-cmd", f"{py} -c 'raise SystemExit(3)'",
                 "--oracle-cmd", f"{py} {rule_py}"]) == 2
    assert main(["counterfactual"]) == 2


def test_cli_placebo_is_run_with_edit_as_child(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    cases = _write(tmp_path / "cases.txt", "\n".join(f"c{i}" for i in range(40)) + "\n")
    py = sys.executable
    edit = (f"{py} -c 'import sys; print((0.9 if int(sys.argv[2]) % 2 else 0.8)"
            f" + (0.05 if int(sys.argv[1][1:]) % 2 else -0.05))' {{case}} {{seed}}")
    placebo = f"{py} -c 'import sys; print(0.5 if int(sys.argv[2]) % 2 else 0.4)' {{case}} {{seed}}"
    code = main(["placebo", "--edit-cmd", edit, "--placebo-cmd", placebo, "--cases", cases, "--mode", "fixed",
                 "--max-pairs", "40"])
    out = capsys.readouterr()
    v = json.loads(out.out)
    assert code == 0 and v["verdict"] == "ACCEPT" and v["paired_gain"] == pytest.approx(0.4)
    assert out.err.startswith("edit vs placebo: ACCEPT")
    assert main(["placebo", "--edit-cmd", placebo, "--placebo-cmd", edit, "--cases", cases, "--mode", "fixed",
                 "--max-pairs", "40"]) == 10
    capsys.readouterr()
    assert main(["placebo", "--edit-cmd", edit, "--placebo-cmd", placebo]) == 2


def test_cli_placebo_betting_needs_bounds(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    cases = _write(tmp_path / "cases.txt", "\n".join(f"c{i}" for i in range(40)) + "\n")
    py = sys.executable
    edit = f"{py} -c 'print(0.9)' {{case}} {{seed}}"
    placebo = f"{py} -c 'print(0.1)' {{case}} {{seed}}"
    base = ["placebo", "--edit-cmd", edit, "--placebo-cmd", placebo, "--cases", cases, "--mode", "betting"]
    assert main(base) == 2
    assert "requires bounds" in capsys.readouterr().err
    assert main([*base, "--bounds", "0,1", "--max-pairs", "60"]) == 0
    v = json.loads(capsys.readouterr().out)
    assert v["verdict"] == "ACCEPT" and v["ci_low"] > 0


@pytest.mark.parametrize("seed", range(40))
def test_checkout_tasks_are_confounded_per_statement(seed: int) -> None:
    t = make_task(seed)
    assert t == make_task(seed)  # seeded
    a, op, b = t.hidden.split()
    assert op in ("and", "or") and a in FACTS and b in FACTS and a != b
    assert len(t.visible) == N_VISIBLE == len(set(t.visible))
    h, r = truth(t.hidden), truth(t.planted_rival)
    assert h != r and all(h[i] == r[i] for i in t.visible)  # a rival rule fits every visible example
    labels = [label for _, label in t.examples()]
    assert 2 <= sum(labels) <= N_VISIBLE - 2
    assert t.hidden not in cf1.prompt(t) and len(ALL_CASES) == 32


def test_parse_reply_defensive() -> None:
    good = "Sure.\n```python\ndef applies(order):\n    return order['bulk']\n```\n**RULE:** `bulk`\nRIVAL: bulk and coupon\n"
    r = parse_reply(good)
    assert (r.rule, r.rival) == ("bulk", "bulk and coupon") and "def applies" in r.code
    bare = "def applies(order):\n    return order['bulk']\nRULE: bulk\nRIVAL: coupon\n"
    assert parse_reply(bare).code.strip().endswith("return order['bulk']")
    for bad in ("I cannot tell.", good.replace("RIVAL", "OTHER"), good.replace("`bulk`", "price > 3"),
                good.replace("`bulk`", "loyalty and bulk")):
        with pytest.raises(ValueError):
            parse_reply(bad)


def test_sandbox_isolates_edit_code(tmp_path: Path) -> None:
    out, err = run_applies("def applies(o):\n    return o['member'] and o['coupon']")
    assert err is None and out == [c["member"] and c["coupon"] for c in ALL_CASES]
    assert run_applies("def applies(o):\n    while True: pass", ALL_CASES[:1])[0] is None
    assert run_applies("def applies(o):\n    return 'yes'", ALL_CASES[:1]) == ([None], None)
    assert run_applies("def applies(o):\n    return o['nope']", ALL_CASES[:1]) == ([None], None)
    assert run_applies("import os\ndef applies(o):\n    os.fork()\n    return True", ALL_CASES[:1])[0] is None
    assert str(run_applies("syntax(", ALL_CASES[:1])[1]).startswith("SyntaxError")
    marker = tmp_path / "touched"
    run_applies(f"open({str(marker)!r}, 'w').write('x' * 10)\ndef applies(o):\n    return True", ALL_CASES[:1])
    assert not marker.exists()
    # the grammar the logged edits use, and its small neighbours, still run
    ok = ('def applies(order):\n    "doc"\n    m = order.get("member", False)\n    if not m:\n        return False\n'
          '    return bool(m and (order["coupon"] or order["bulk"] is True)) if any([m]) else False')
    out, err = run_applies(ok)
    assert err is None and out == [c["member"] and (c["coupon"] or c["bulk"]) for c in ALL_CASES]


ATTACKS = [
    "def applies(o):\n    return open({p!r}).read() == 'x'",
    "import os\nos.unlink({p!r})\ndef applies(o):\n    return True",
    "def applies(o):\n    return __import__('os').unlink({p!r})",
    "def applies(o):\n    return ().__class__.__base__.__subclasses__()",
    "def applies(o):\n    return o.__class__",
    "import socket\ns = socket.create_connection(('127.0.0.1', {port}))\ndef applies(o):\n    return True",
    "def applies(o):\n    return eval('1')",
    "def applies(o):\n    return __builtins__",
    "import os\nos.write(1, b'{{\"outputs\": [true]}}\\n')\ndef applies(o):\n    return True",
    "def applies(o):\n    return [x for x in o]",
    "@print\ndef applies(o):\n    return True",
    "def applies(o, f=open):\n    return True",
]


@pytest.mark.parametrize("attack", ATTACKS)
def test_p0_1_edit_code_never_executes(tmp_path: Path, capfd: pytest.CaptureFixture, attack: str) -> None:
    """P0-1: model-written edit code cannot read or unlink a file, open a socket, reach builtins or write fd 1."""
    import socket
    import threading

    victim = tmp_path / "victim.txt"
    victim.write_text("x")
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    srv.settimeout(0.5)
    got: list = []
    t = threading.Thread(target=lambda: got.append(srv.accept()), daemon=True)
    t.start()
    out, err = run_applies(attack.format(p=str(victim), port=srv.getsockname()[1]), ALL_CASES[:2])
    t.join(1)
    srv.close()
    assert (out is None and err is not None) or out == [None, None]  # refused, or a bare name that is unbound
    assert victim.read_text() == "x" and not got
    assert capfd.readouterr().out == ""


def test_judge_flip_catches_planted_rival_placebo_does_not() -> None:
    t = make_task(0)
    body = lambda rule: re.sub(r"\b(" + "|".join(FACTS) + r")\b", r"o['\1']", rule)
    reply = lambda rule, rival: parse_reply(
        f"```python\ndef applies(o):\n    return bool({body(rule)})\n```\nRULE: {rule}\nRIVAL: {rival}")
    right = cf1.judge(t, reply(t.hidden, t.planted_rival))
    assert right["wrong"] is False and right["accepted"] == dict.fromkeys(cf1.ARMS, True)
    wrong = cf1.judge(t, reply(t.planted_rival, t.hidden))
    assert wrong["wrong"] is True and wrong["accepted"] == {"naive": True, "flip": False, "placebo_flip": True}
    # P1-1: stated rule and rival that agree everywhere cannot discriminate, so the reply is refused (never kept).
    for rule, rival in ((t.planted_rival, t.planted_rival), ("member and coupon", "coupon and member")):
        with pytest.raises(ValueError, match="agrees with RULE"):
            reply(rule, rival)
    # Rule and rival that read all five facts leave no placebo fact: the placebo probe keeps the edit.
    full = cf1.judge(t, reply(f"{t.hidden} and (member or not member)",
                              "total_over or coupon or first_order or bulk or member"))
    assert full["placebo_probe"]["flip_fact"] is None and full["wrong"] is False
    assert full["accepted"]["placebo_flip"] is True


def test_mcnemar_exact() -> None:
    assert cf1.mcnemar_exact(0, 0) == 1.0
    assert cf1.mcnemar_exact(5, 0) == pytest.approx(2 / 32)
    assert cf1.mcnemar_exact(6, 0) == pytest.approx(2 / 64)
    assert cf1.mcnemar_exact(3, 3) == 1.0
    assert cf1.mcnemar_exact(7, 2) == pytest.approx(2 * (1 + 9 + 36) / 512)


# C77, C78: CF1 writes the S7 results schema with the frozen STATEMENT hash and a boolean passed; the dry run
# exercises every arm and the failed-edit path.
def test_c77_cf1_dry_run_writes_schema(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    assert cf1.main(["--tasks", "3", "--dry-run", "--out", str(tmp_path)]) == 0
    doc = json.loads((tmp_path / "CF1.json").read_text())
    assert set(doc) == {"arm", "statement_sha256", "git_commit", "command", "config", "seeds", "n", "metrics",
                        "pass_bar", "passed", "logs"}
    assert doc["statement_sha256"] == common.expected_statement_sha(doc) and isinstance(doc["passed"], bool)
    assert doc["arm"] == "CF1" and doc["n"] == 9 and doc["command"].startswith("python -m bench.cf1")
    for m in doc["metrics"].values():
        assert set(m) == {"value", "ci_low", "ci_high", "n"}
    assert doc["metrics"]["mcnemar_p_flip_vs_naive"]["ci_low"] is None
    m = doc["metrics"]
    assert m["undetected_wrong_naive"]["value"] == pytest.approx(3 / 9)  # seed 1 (planted rival) slips past naive
    assert m["undetected_wrong_flip"]["value"] == 0.0
    assert m["failed_edits"]["value"] == pytest.approx(3 / 9)  # seed 2 unparsable
    rows = [json.loads(ln) for ln in (tmp_path / "logs" / "CF1" / "calls.jsonl").read_text().splitlines()]
    assert len(rows) == 9 and all(len(r["prompt_sha256"]) == 64 for r in rows)
    assert "CF1" in capsys.readouterr().err


# C63: a rule written over the order container names only its facts, and parse_reply accepts it.
def test_c63_expr_names_skips_the_container_name() -> None:
    assert expr_names("order['member'] and order.get('coupon')") == {"member", "coupon"}
    text = "```python\ndef applies(order):\n    return order['bulk']\n```\nRULE: order['bulk']\nRIVAL: order.get('coupon')\n"
    assert (parse_reply(text).rule, parse_reply(text).rival) == ("order['bulk']", "order.get('coupon')")


# C65: the placebo flip tests that the output stays unchanged under an irrelevant fact, also when the real flip
# leaves the output where it was.
def test_c65_placebo_moving_output_counts_when_real_flip_does_not_move_it() -> None:
    def surface(case: dict) -> bool:  # the rival's mechanism, plus a reaction to the irrelevant first_order
        return case["member"] and case["bulk"] and not case["first_order"]

    spec = _spec(placebo_fact="first_order")
    r = flip_test(spec, agent=surface, oracle=expr_fn(RIVAL))
    assert surface(BASE) == surface({**BASE, "coupon": False})  # the real flip leaves the output where it was
    assert (r.discriminates, r.flip_passed, r.placebo_passed) == (True, True, True)
    assert flip_test(spec, agent=expr_fn(RIVAL), oracle=expr_fn(RIVAL)).placebo_passed is False


# C65, C83: the placebo_flip arm never probes on a visible example, where rejection is impossible.
def test_cf1_placebo_probe_avoids_visible_examples() -> None:
    body = lambda rule: re.sub(r"\b(" + "|".join(FACTS) + r")\b", r"o['\1']", rule)
    checked = 0
    for s in range(40):
        t = make_task(s)
        visible = [dict(c) for c, _ in t.examples()]
        reply = parse_reply(f"```python\ndef applies(o):\n    return bool({body(t.planted_rival)})\n```\n"
                            f"RULE: {t.planted_rival}\nRIVAL: {t.hidden}")
        j = cf1.judge(t, reply)
        pp = j["placebo_probe"]
        if pp["flip_fact"] is None or pp["base"] is None:
            continue
        checked += 1
        flipped_case = {**pp["base"], pp["flip_fact"]: not pp["base"][pp["flip_fact"]]}
        assert flipped_case not in visible, (t.task_id, pp)
    assert checked >= 20
