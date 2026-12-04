"""Stage-0b scrubber (DESIGN-V03 6): conservative secret and home-path redaction before any egress.

The scrubber is a floor, never a guarantee. A hit in the text the screen must judge whole blocks the request; a hit in
a trace is replaced with ``<redacted:<kind>>`` and the request proceeds.
"""

from __future__ import annotations

import fnmatch
import re
from pathlib import Path

SCRUBBER_VERSION = "scrub-1"

_PEM = re.compile(r"-----BEGIN [A-Z0-9 ]+-----.*?-----END [A-Z0-9 ]+-----", re.DOTALL)
_CREDENTIALED_URI = re.compile(r"\b([A-Za-z][A-Za-z0-9+.-]{1,30}://)([^\s/@:]+):([^\s/@]+)@")
_AUTH = re.compile(r"\b(?:authorization\s*[:=]\s*)?(?:bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}", re.IGNORECASE)
_JWT = re.compile(r"\b[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")
_ASSIGNMENT = re.compile(
    r"\b[A-Za-z_][A-Za-z0-9_.-]*(?:api[_-]?key|token|secret|password|key)[A-Za-z0-9_.-]*"
    r"\s*[:=]\s*(?:\"[^\"\r\n]{4,}\"|'[^'\r\n]{4,}'|[^\s#]{4,})",
    re.IGNORECASE,
)
_JSON_FIELD = re.compile(
    r"(\"(?:token|secret|password|key)\"\s*:\s*)(\"[^\"\r\n]{4,}\"|'[^'\r\n]{4,}'|[^,\s}\]]{4,})",
    re.IGNORECASE,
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
    "hf_",
    "npm_",
    "pypi-",
)
_PREFIX_RE = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{8,}|gh[opusra]_[A-Za-z0-9_]{8,}|github_pat_[A-Za-z0-9_]{8,}|"
    r"A[KS]IA[0-9A-Z]{8,}|AIza[A-Za-z0-9_-]{8,}|xox[bp]-[A-Za-z0-9-]{8,}|hf_[A-Za-z0-9]{8,}|"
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


def _header_paths(line: str) -> list[str]:
    """Paths named by a unified-diff file header line, without the a/ and b/ prefixes."""
    if line.startswith("diff --git "):
        parts = line.split()
        return [p[2:] for p in parts[2:4] if p.startswith(("a/", "b/"))]
    if line.startswith(("--- ", "+++ ")):
        path = line[4:].strip().split("\t", 1)[0]
        return [path[2:]] if path.startswith(("a/", "b/")) else []
    return []


def _denied(line: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatch(path, pat) for pat in patterns for path in _header_paths(line))


def filter_diff(diff: str, patterns: list[str]) -> str:
    """Withhold whole files whose diff headers match a deny glob. Text outside file sections is kept."""
    if not diff or not patterns:
        return diff
    lines = diff.splitlines(keepends=True)
    sections: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        if line.startswith("diff --git ") and current:
            sections.append(current)
            current = [line]
        else:
            current.append(line)
    if current:
        sections.append(current)
    if not any(x and x[0].startswith("diff --git ") for x in sections):
        return "".join(line for line in lines if not _denied(line, patterns))
    kept: list[str] = []
    for section in sections:
        headers = [ln for ln in section if ln.startswith(("diff --git ", "--- ", "+++ "))]
        deny = any(_denied(ln, patterns) for ln in headers)
        if not deny:
            kept.extend(section)
    return "".join(kept)
