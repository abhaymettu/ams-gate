"""Stage-0b scrubber (DESIGN-V03 6): conservative secret and home-path redaction before any egress.

The scrubber is a floor, never a guarantee. A hit in the text the screen must judge whole blocks the request; a hit in
a trace is replaced with ``<redacted:<kind>>`` and the request proceeds.
"""

from __future__ import annotations

import fnmatch
import re
from pathlib import Path

SCRUBBER_VERSION = "scrub-1"

_PEM = re.compile(r"-----BEGIN [A-Z0-9 ]+-----.*?(?:-----END [A-Z0-9 ]+-----|\Z)", re.DOTALL)
_CREDENTIALED_URI = re.compile(r"\b([A-Za-z][A-Za-z0-9+.-]{1,30}://)([^\s/@:]+):([^\s/@]+)@")
_BASE64_SECRET = r"(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{4}|[A-Za-z0-9+/]{3}=|[A-Za-z0-9+/]{2}==)"
_AUTH = re.compile(
    rf"\b(?:authorization\s*:\s*basic\s+(?=[A-Za-z0-9+/=]{{8,}}){_BASE64_SECRET}(?![A-Za-z0-9+/=])|"
    rf"(?i:basic)\s+(?=[A-Za-z0-9+/=]{{8,}})(?=[a-z]*[A-Z0-9+/=]){_BASE64_SECRET}(?![A-Za-z0-9+/=])|"
    r"(?i:bearer)\s+[A-Za-z0-9._~+/=-]{8,}|(?i:authorization)\s*:\s*(?i:token|apikey|key)\s+[A-Za-z0-9._~+/=-]{8,})"
)
_JWT = re.compile(r"\b[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")
# A name is secret-like when one of its parts (split at . _ - and at camelCase humps) is a secret word, or it runs
# such words together (apikey). "monkey" and "author" are not: the word must start and end at a part boundary.
_SECRET_WORDS = "token|secret|password|passwd|pwd|auth|credentials?|key|apikey|accesskey|privatekey|secretkey"
_SECRET_CAPS = "Token|Secret|Password|Passwd|Pwd|Auth|Credentials?|Key"
_SECRET_NAME = (
    r"[A-Za-z0-9_.-]*?"
    rf"(?:(?:(?<![A-Za-z0-9])|(?<=[._-]))(?i:{_SECRET_WORDS})|(?<=[a-z0-9])(?:{_SECRET_CAPS}))"
    r"(?=[A-Z0-9._-]|(?![A-Za-z0-9]))[A-Za-z0-9_.-]*"
)
_ASSIGNMENT = re.compile(
    rf"(?<![A-Za-z0-9._-]){_SECRET_NAME}"
    r"\s*[:=]\s*(?:\"[^\"\r\n]{4,}\"|'[^'\r\n]{4,}'|[^\s#]{4,})"
)
_JSON_FIELD = re.compile(
    rf"(([\"']){_SECRET_NAME}\2\s*:\s*)(\"[^\"\r\n]{{4,}}\"|'[^'\r\n]{{4,}}'|[^,\s}}\]]{{4,}})"
)
_PREFIXES = (
    "sk-",
    "ghp_",
    "gho_",
    "ghu_",
    "ghs_",
    "ghr_",
    "github_pat_",
    "AKIA",
    "ASIA",
    "AIza",
    "xoxb-",
    "xoxp-",
    "xoxa-",
    "xoxr-",
    "xoxs-",
    "hf_",
    "npm_",
    "pypi-",
)
_PREFIX_RE = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{8,}|gh[opusra]_[A-Za-z0-9_]{8,}|github_pat_[A-Za-z0-9_]{8,}|"
    r"A[KS]IA[0-9A-Z]{8,}|AIza[A-Za-z0-9_-]{8,}|xox[bpars]-[A-Za-z0-9-]{8,}|hf_[A-Za-z0-9]{8,}|"
    r"npm_[A-Za-z0-9]{8,}|pypi-[A-Za-z0-9_-]{8,})\b"
)
_HOME_PATH = re.compile(r"~/[^\s'\")]+|/(?:home|Users)/[^\s/'\")]+(?:/[^\s/'\")]+)*")

_ORDERED: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("pem", _PEM),
    ("credentialed_uri", _CREDENTIALED_URI),
    ("auth_header", _AUTH),
    ("jwt", _JWT),
    ("json_secret_field", _JSON_FIELD),
    ("key_assignment", _ASSIGNMENT),
    ("token_prefix", _PREFIX_RE),
    ("home_path", _HOME_PATH),
)


def _hits(text: str) -> list[str]:
    """The scrubber pattern kinds present in `text`, in pattern order without duplicates."""
    return [kind for kind, pat in _ORDERED if pat.search(text)]


def has_hit(text: str) -> bool:
    return bool(_hits(text))


def scrub_text(text: str) -> tuple[str, list[str]]:
    """Replace every pattern hit with ``<redacted:<kind>>`` and return (text, hit kinds)."""
    hits = _hits(text)
    out = text
    for kind in hits:
        pat = dict(_ORDERED)[kind]
        replacement = f"<redacted:{kind}>"
        if kind == "credentialed_uri":
            out = pat.sub(lambda m, rep=replacement: f"{m.group(1)}{rep}@", out)
        elif kind == "json_secret_field":
            out = pat.sub(lambda m, rep=replacement: f"{m.group(1)}{rep}", out)
        else:
            out = pat.sub(replacement, out)
    return out, hits


def read_deny_globs(state_dir: str | Path) -> list[str]:
    """`.ams-gate/prescreen.deny`, one fnmatch glob per line; blanks and `#` comments are ignored."""
    try:
        lines = (Path(state_dir) / "prescreen.deny").read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    except OSError:
        raise
    return [ln.strip() for ln in lines if ln.strip() and not ln.lstrip().startswith("#")]


def _header_paths(line: str) -> list[str] | None:
    """Paths named by a unified-diff file header line, as written. None when the line is a file header whose path
    cannot be read (git-quoted, empty); [] for /dev/null and for lines that are not headers."""
    if line.startswith("diff --git "):
        parts = line.split()
        if len(parts) != 4 or any(p.startswith('"') for p in parts[2:]):
            return None
        return parts[2:4]
    if line.startswith(("--- ", "+++ ")):
        raw = line[4:].rstrip("\r\n").split("\t", 1)[0].strip()
        raw = re.sub(r"\s+\((?:revision \d+|working copy|nonexistent)\)$", "", raw)
        raw = re.sub(r"\s+\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:\s*[+-]\d{4}|Z)?$", "", raw)
        if not raw or raw.startswith('"'):
            return None
        return [] if raw == "/dev/null" else [raw]
    return []


def _path_forms(path: str) -> tuple[str, ...]:
    """The path as written and without a one-letter diff prefix (a/, b/, i/, w/, c/, o/) or ./: a glob matching
    either form withholds the file, so a real directory named a/ is never stripped out of its own match."""
    m = re.match(r"(?:[abiwco]/|\./)(.+)", path)
    return (path, m.group(1)) if m else (path,)


_HUNK = re.compile(r"^@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@")
# lines that may sit between file sections without carrying file content (git extended headers, svn Index/====)
_PREAMBLE = re.compile(
    r"^(?:diff --git |index |old mode |new mode |deleted file mode |new file mode |similarity index |"
    r"dissimilarity index |rename from |rename to |copy from |copy to |Index: |={10,}\s*$)"
)


def filter_diff(diff: str, patterns: list[str]) -> str | None:
    """Withhold whole files whose diff headers match a deny glob. Fail closed: None (send nothing) when any line
    cannot be placed in a file section whose path can be read. Hunk bodies are read by their @@ line counts, and
    paths come only from header lines outside hunks, so a `--- `/`+++ ` content line never names a file."""
    if not diff or not patterns:
        return diff
    lines = diff.splitlines(keepends=True)
    sections: list[dict] = []  # {"lines": [...], "paths": [...], "hunk": bool}

    def new() -> dict:
        sections.append({"lines": [], "paths": [], "hunk": False})
        return sections[-1]

    def header(sec: dict, line: str) -> bool:
        got = _header_paths(line)
        if got is None:
            return False
        sec["paths"].extend(got)
        sec["lines"].append(line)
        return True

    old_left = new_left = 0
    i = 0
    while i < len(lines):
        line = lines[i]
        if old_left > 0 or new_left > 0:
            tag = line[:1]
            if tag == " " or line in ("\n", "\r\n"):
                old_left, new_left = old_left - 1, new_left - 1
            elif tag == "-":
                old_left -= 1
            elif tag == "+":
                new_left -= 1
            elif not line.startswith("\\ No newline"):
                return None
            if old_left < 0 or new_left < 0:
                return None
            sections[-1]["lines"].append(line)
        elif line.startswith("--- ") and i + 1 < len(lines) and lines[i + 1].startswith("+++ "):
            sec = sections[-1] if sections and not sections[-1]["hunk"] and not any(
                ln.startswith(("--- ", "+++ ")) for ln in sections[-1]["lines"]) else new()
            if not (header(sec, line) and header(sec, lines[i + 1])):
                return None
            i += 1
        elif (m := _HUNK.match(line)) and sections:
            old_left = 1 if m.group(1) is None else int(m.group(1))
            new_left = 1 if m.group(2) is None else int(m.group(2))
            sections[-1]["hunk"] = True
            sections[-1]["lines"].append(line)
        elif line.startswith("\\ No newline") and sections:
            sections[-1]["lines"].append(line)
        elif _PREAMBLE.match(line):
            starts = line.startswith(("diff --git ", "Index: "))
            sec = new() if starts or not sections or sections[-1]["hunk"] else sections[-1]
            if not header(sec, line):
                return None
        else:
            return None
        i += 1
    if old_left > 0 or new_left > 0 or not sections:
        return None
    kept: list[str] = []
    for sec in sections:
        if not sec["paths"]:  # a section with no readable file path cannot be checked against the list
            return None
        if any(fnmatch.fnmatch(form, pat) for path in sec["paths"] for form in _path_forms(path) for pat in patterns):
            continue
        kept.extend(sec["lines"])
    return "".join(kept)
