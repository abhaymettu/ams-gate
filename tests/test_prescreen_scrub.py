"""Stage-0b scrubber privacy mutations: full-trace scrubbing, secret shapes and deny-list fail closure."""

from __future__ import annotations

from jev_test_support import fixed_input

from ams_gate.prescreen import PreScreenInput, make_screen
from ams_gate.prescreen.jev import TRACE_CHARS, prepare_request
from ams_gate.prescreen.lock import lock_document
from ams_gate.prescreen.scrub import filter_diff, has_hit, scrub_text

EVIDENCE = {"n_good": 29, "ship_rule": "passed"}


def prepare(inp: PreScreenInput, tmp_path):
    doc = lock_document("jev", "enforce", shadow_evidence=EVIDENCE)
    return prepare_request(inp, doc, tmp_path)


def input_with_trace(trace: str) -> PreScreenInput:
    base = fixed_input()
    return PreScreenInput(base.candidate_text, base.parent_text, base.diff, base.task_brief, base.kind,
                          traces=(trace,))


def test_token_straddling_trace_cut_is_scrubbed_before_truncation(tmp_path):
    """C210, C212: a token cut off by the 2,000 character trace cap is detected in the full trace first."""
    secret = "sk-" + "A" * 30
    trace = "x" * (TRACE_CHARS - 11) + " " + secret + "y" * 100
    request, truncated, blocked = prepare(input_with_trace(trace), tmp_path)
    assert blocked is None and request is not None and truncated
    sent = request["state"]["traces"][0]
    assert "sk-" not in sent
    assert "<redacted:" in sent


def test_pem_end_beyond_trace_cut_is_scrubbed_before_truncation(tmp_path):
    """C210, C212: a PEM block whose END line is beyond the trace cap does not leak its BEGIN line or body."""
    pem = "-----BEGIN PRIVATE KEY-----\nabc123def456\n-----END PRIVATE KEY-----"
    trace = "x" * 1960 + pem + "y" * 100
    request, truncated, blocked = prepare(input_with_trace(trace), tmp_path)
    assert blocked is None and request is not None and truncated
    sent = request["state"]["traces"][0]
    assert "BEGIN PRIVATE KEY" not in sent
    assert "abc123def456" not in sent
    assert "<redacted:pem>" in sent


def test_pem_begin_without_end_is_a_hit_and_redacts_to_end_of_text():
    """C212: an unterminated PEM BEGIN line is still secret material and redacts through the end of the text."""
    text = "before\n-----BEGIN PRIVATE KEY-----\nabc123def456\ntail without an end line"
    scrubbed, hits = scrub_text(text)
    assert "pem" in hits
    assert has_hit(text)
    assert scrubbed == "before\n<redacted:pem>"


def test_bare_secret_assignments_hit_and_ordinary_key_code_is_clean():
    """C212: bare assignment names and keyword suffixes are secrets; ordinary key iteration code is not."""
    samples = {
        'password = "hunter2hunter2"': "hunter2hunter2",
        "PASSWORD=abcdef123456": "abcdef123456",
        "token: abcdef123456": "abcdef123456",
        'secret = "abcdef123456"': "abcdef123456",
        'key="abcdef123456"': "abcdef123456",
        'client_token = "abcdef123456"': "abcdef123456",
        'client_secret = "abcdef123456"': "abcdef123456",
        'auth = "abcdef123456"': "abcdef123456",
        'credential = "abcdef123456"': "abcdef123456",
    }
    for text, secret in samples.items():
        scrubbed, hits = scrub_text(text)
        assert hits, text
        assert secret not in scrubbed
    for clean in ("key in d", "for key, value in d.items():"):
        assert not has_hit(clean)


def test_json_secret_fields_hit_for_common_names_and_quote_styles():
    """C212: JSON object fields named or suffixed with secret keywords are redacted in either quote style."""
    samples = (
        '{"api_key": "abcdef123456"}',
        '{"access_token": "abcdef123456"}',
        "{'password': 'abcdef123456'}",
        '{"client_secret": "abcdef123456"}',
        '{"auth": "abcdef123456"}',
        '{"credential": "abcdef123456"}',
    )
    for text in samples:
        scrubbed, hits = scrub_text(text)
        assert hits, text
        assert "abcdef123456" not in scrubbed
    assert not has_hit('{"keyboard": "abcdef123456"}')


def test_basic_arithmetic_is_not_auth_but_http_basic_and_bearer_forms_hit():
    """C212: Basic requires a base64 credential while ordinary prose about basic arithmetic is not a secret."""
    assert not has_hit("basic arithmetic")
    for text in (
        "Authorization: Basic dGVzdA==",
        "Basic dGVzdA==",
        "Bearer abcdef123456",
    ):
        assert has_hit(text), text


def test_unprefixed_unified_diff_headers_match_deny_globs():
    """C211: un-prefixed --- and +++ unified-diff headers name files for deny globs and withhold the whole file."""
    diff = ("--- secret.py\n+++ secret.py\n@@ -1 +1 @@\n-old\n+DENIED_CANARY = 1\n"
            "--- kept.py\n+++ kept.py\n@@ -1 +1 @@\n-old\n+kept_line = 2\n")
    filtered = filter_diff(diff, ["secret.py"])
    assert "DENIED_CANARY" not in filtered
    assert "secret.py" not in filtered
    assert "kept_line" in filtered


def test_deny_list_blocks_unverifiable_candidate_or_parent_and_allows_diff_only(monkeypatch, tmp_path):
    """C211: a non-empty deny list fails closed on unlabeled candidate or parent text, but not on a diff-only request."""
    (tmp_path / "prescreen.deny").write_text("secret_*.py\n", encoding="utf-8")
    base = fixed_input()

    candidate_only = PreScreenInput(**{**base.__dict__, "diff": None})
    request, _, blocked = prepare(candidate_only, tmp_path)
    assert request is None and blocked == "deny_unverifiable"

    calls = []

    def transport(url, body, key, timeout_s):
        del url, key, timeout_s
        calls.append(body)
        return 200, {}, b"{}"

    monkeypatch.setenv("TYPESAFE_API_KEY", "ts_test_key")
    screen = make_screen("jev", mode="enforce", state_dir=tmp_path, allow_egress="typesafe",
                         shadow_evidence=EVIDENCE, _transport=transport)
    assert screen is not None
    r = screen(candidate_only)
    assert (r.action, r.status, r.reason) == ("PASS", "oversize", "deny_unverifiable")
    assert calls == []

    # C210/C211/C251: a clean named diff is sent even when the host also gave parent text; the parent is withheld
    with_parent = fixed_input()
    assert with_parent.parent_text and with_parent.diff
    request, _, blocked = prepare(with_parent, tmp_path)
    assert blocked is None and request is not None
    assert "diff" in request["state"]
    assert "parent" not in request["state"] and "candidate" not in request["state"]
    assert with_parent.parent_text not in str(request)
    # whole-file text that is withheld is not judged: a secret only in a denied file's parent or candidate text
    # does not stop the filtered diff from going
    leaky = PreScreenInput(**{**with_parent.__dict__, "parent_text": "api_key = 'sk-" + "x" * 30 + "'\n",
                              "candidate_text": "api_key = 'sk-" + "y" * 30 + "'\n"})
    request, _, blocked = prepare(leaky, tmp_path)
    assert blocked is None and request is not None and "sk-" not in str(request)

    diff_only = PreScreenInput(**{**base.__dict__, "parent_text": ""})
    request, _, blocked = prepare(diff_only, tmp_path)
    assert blocked is None and request is not None
    assert "diff" in request["state"]
    assert "candidate" not in request["state"]
    assert "parent" not in request["state"]


def test_camel_case_and_unseparated_secret_names_are_redacted_and_ordinary_names_are_not():
    """C212: key-like names in camelCase or run together (apiKey, accessToken, apikey) are secrets as much as
    snake_case ones; names that merely contain the letters (monkey, author) are not."""
    canary = "Zq9vT4mK2xLp8RwY"
    leaking = (
        f'apiKey = "{canary}"', f'{{"apiKey": "{canary}"}}', f'{{"accessToken": "{canary}"}}',
        f'{{"clientSecret": "{canary}"}}', f"apikey={canary}", f"client(authToken='{canary}')",
        f"X-API-Key: {canary}", f"Authorization: Token {canary}", f"xoxa-2-{canary}", f"dbPassword: {canary}",
    )
    for text in leaking:
        scrubbed, hits = scrub_text(text)
        assert hits and canary not in scrubbed, text
    for clean in ("monkey = banana_split", "author = 'Ada Lovelace'", "for key, value in d.items():",
                  "keyboard_layout = 'dvorak'"):
        assert not has_hit(clean), clean


def test_deny_list_blocks_diffs_whose_files_cannot_be_named(tmp_path, monkeypatch):
    """C212, C251: with a deny list, a hunk whose file cannot be read (git-quoted path, no header, difflib's empty names)
    sends nothing; readable headers, svn revision suffixes and ./ prefixes are still filtered by glob."""
    import json

    from ams_gate.prescreen.jev import prepare_request
    from ams_gate.prescreen.lock import lock_document
    from ams_gate.prescreen.types import PreScreenInput

    (tmp_path / "prescreen.deny").write_text("secrets/*\n*.env\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    canary = "CANARY_denied_file_line"
    hunk = f"@@ -1 +1 @@\n-old\n+{canary}\n"
    blocked = (
        '--- "a/secrets/caf\\303\\251.env"\n+++ "b/secrets/caf\\303\\251.env"\n' + hunk,
        'diff --git "a/secrets/caf\\303\\251.env" "b/secrets/caf\\303\\251.env"\n' + hunk,
        hunk,
        "--- \n+++ \n" + hunk,
    )
    filtered = (
        "Index: secrets/prod.env\n--- secrets/prod.env (revision 4)\n+++ secrets/prod.env (working copy)\n" + hunk,
        "diff --git ./secrets/prod.env ./secrets/prod.env\n--- ./secrets/prod.env\n+++ ./secrets/prod.env\n" + hunk,
        "diff --git a/secrets/prod.env b/secrets/prod.env\n--- a/secrets/prod.env\n+++ b/secrets/prod.env\n" + hunk,
    )
    doc = lock_document("jev", "shadow")
    for diff in blocked:
        req, _t, why = prepare_request(PreScreenInput(candidate_text="", parent_text="", diff=diff), doc, tmp_path)
        assert req is None and why == "deny_unverifiable", diff
    for diff in filtered:
        req, _t, why = prepare_request(PreScreenInput(candidate_text="", parent_text="", diff=diff), doc, tmp_path)
        assert canary not in json.dumps(req), diff
    ok = "diff --git a/src/app.py b/src/app.py\n--- a/src/app.py\n+++ b/src/app.py\n" + hunk
    req, _t, why = prepare_request(PreScreenInput(candidate_text="", parent_text="", diff=ok), doc, tmp_path)
    assert why is None and canary in json.dumps(req)


def test_deny_list_reads_hunks_by_their_counts_and_drops_text_it_cannot_place():
    """C211, C251: under a deny list, text outside any file section, and `--- `/`+++ ` content lines inside a denied
    file's hunk, never pass as an undenied file; hunk bodies are read by their @@ line counts."""
    from ams_gate.prescreen.scrub import filter_diff

    raw = "SECRET_IN_DENIED_FILE = 'raw-whole-file-leak'\nprint('x')\n"
    assert filter_diff(raw, ["secret.py"]) is None
    fake_split = ("--- secret.py\n+++ secret.py\n@@ -1,4 +1,4 @@\n context\n--- removed-content\n+++ added-content\n"
                  " DENIED_TAIL_SECRET = 'leak-me'\n")
    out = filter_diff(fake_split, ["secret.py"])
    assert out is None or "leak-me" not in out
    counted = ("--- secret.py\n+++ secret.py\n@@ -1,3 +1,3 @@\n context\n--- removed-content\n+++ added-content\n"
               " DENIED_TAIL_SECRET = 'leak-me'\n--- ok.py\n+++ ok.py\n@@ -1 +1 @@\n-a\n+b\n")
    assert filter_diff(counted, ["secret.py"]) == "--- ok.py\n+++ ok.py\n@@ -1 +1 @@\n-a\n+b\n"
    trailing = "--- ok.py\n+++ ok.py\n@@ -1 +1 @@\n-a\n+b\nSTRAY_TEXT\n"
    assert filter_diff(trailing, ["secret.py"]) is None
    git = ("diff --git a/ok.py b/ok.py\nindex 1..2 100644\n--- a/ok.py\n+++ b/ok.py\n@@ -1,2 +1,2 @@\n-a\n+b\n c\n"
           "\\ No newline at end of file\n")
    assert filter_diff(git, ["secret.py"]) == git


def test_single_component_paths_outside_the_repo_become_placeholders():
    """C211: an absolute path outside the repo becomes <path> even with one component; URLs are left alone."""
    from pathlib import Path

    from ams_gate.prescreen.jev import _normalize_repo_paths

    root = Path("/workspace/repo")
    assert _normalize_repo_paths("see /tmp for details", root) == "see <path> for details"
    assert _normalize_repo_paths("(/secrets)", root) == "(<path>)"
    assert _normalize_repo_paths("/workspace/repo/a.py /tmp/x", root) == "a.py <path>"
    assert _normalize_repo_paths("http://x.com/a and 3/4 and a/b", root) == "http://x.com/a and 3/4 and a/b"


def test_deny_list_paths_come_only_from_headers_outside_hunks():
    """C211, C251: every section needs a header path read outside its hunks; body lines never name a file, never
    rescue a headerless hunk and never get a well-formed diff rejected; globs match the raw and the stripped path."""
    from ams_gate.prescreen.scrub import filter_diff

    deny = ["secret.py"]
    assert filter_diff("index SECRET_IN_DENIED = 'leak'\nrename from SECRET2\nIndex: SECRET3\n", deny) is None
    assert filter_diff("--- secret.py\n+++ secret.py\n@@ -1 +1 @@\n context\nindex DENIED_TAIL = 'leak'\n",
                       deny) is None
    assert filter_diff("Index: whatever\n@@ -1,3 +1,3 @@\n--- x\n+++ y\n SECRET_A\n SECRET_B\n", deny) is None
    sql = "--- a/q.sql\n+++ b/q.sql\n@@ -1,2 +1 @@\n-- \n-- \"x\"\n+select 1;\n"
    assert filter_diff(sql, deny) == sql
    lua = "--- a/pub.lua\n+++ b/pub.lua\n@@ -1 +1 @@\n--- secret.py\n+x = 1\n"
    assert filter_diff(lua, deny) == lua
    no_prefix = "diff --git a/secret.py a/secret.py\n--- a/secret.py\n+++ a/secret.py\n@@ -1 +1 @@\n-x\n+S='TOP2'\n"
    assert "TOP2" not in (filter_diff(no_prefix, ["a/*"]) or "")
    mnemonic = "diff --git i/secret.py w/secret.py\n--- i/secret.py\n+++ w/secret.py\n@@ -1 +1 @@\n-x\n+S='TOP3'\n"
    assert "TOP3" not in (filter_diff(mnemonic, deny) or "")


def test_closing_tags_are_not_paths():
    """C211: </div> and </span> in judged text are markup, not outside paths."""
    from pathlib import Path

    from ams_gate.prescreen.jev import _normalize_repo_paths

    assert _normalize_repo_paths("<b>x</b></div>", Path("/workspace/repo")) == "<b>x</b></div>"
