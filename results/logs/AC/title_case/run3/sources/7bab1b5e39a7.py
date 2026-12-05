import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_ACRONYMS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# Split a part into leading punctuation, core text, and trailing punctuation.
_CORE_RE = re.compile(r"^(\W*)(.*?)(\W*)$", re.DOTALL)
# True when a token ends with a colon, optionally followed by closing punctuation.
_ENDS_WITH_COLON_RE = re.compile(r":\W*$")
# At least one letter or digit must be present for the title to be valid.
_HAS_WORD_RE = re.compile(r"[^\W_]")
# An acronym with a possessive ending, e.g. "NASA's" or "NATO’s".
_POSSESSIVE_RE = re.compile(r"^(.+?)(['\u2019]s)$", re.IGNORECASE)


def _format_core(core, forced):
    """Format a bare word. `forced` means it must be capitalized (not a small word)."""
    upper = core.upper()
    if upper in _ACRONYMS:
        return upper
    m = _POSSESSIVE_RE.match(core)
    if m and m.group(1).upper() in _ACRONYMS:
        return m.group(1).upper() + m.group(2).lower()
    lower = core.lower()
    if lower in _SMALL_WORDS and not forced:
        return lower
    return lower[:1].upper() + lower[1:]


def _format_token(token, strong):
    """Format one space-separated token, handling hyphenated compounds.

    `strong` is True when the token is the first or last word of the title,
    or immediately follows a colon.
    """
    parts = token.split("-")
    cores = [_CORE_RE.match(p).group(2) for p in parts]
    core_idx = [i for i, c in enumerate(cores) if c]
    if not core_idx:
        return token

    first_core, last_core = core_idx[0], core_idx[-1]
    compound = first_core != last_core

    out = []
    for i, part in enumerate(parts):
        lead, core, trail = _CORE_RE.match(part).groups()
        if not core:
            out.append(part)
            continue
        if compound:
            # Hyphenated word: first and last parts are always capitalized.
            # Middle parts follow the small-word rule and are never forced.
            forced = i in (first_core, last_core)
        else:
            forced = strong
        out.append(lead + _format_core(core, forced) + trail)
    return "-".join(out)


def solve(x):
    """Format a string as a title in title case with the given style rules.

    Raises:
        TypeError: if x is not a string.
        ValueError: if x contains no words after whitespace is collapsed,
            or if it contains no letters or digits.
    """
    if not isinstance(x, str):
        raise TypeError(f"title must be a str, not {type(x).__name__}")

    normalized = " ".join(x.split())
    if not normalized:
        raise ValueError("title must contain at least one word")
    if not _HAS_WORD_RE.search(normalized):
        raise ValueError("title must contain at least one letter or digit")

    tokens = normalized.split(" ")
    last_index = len(tokens) - 1
    formatted = []
    for idx, token in enumerate(tokens):
        strong = (
            idx == 0
            or idx == last_index
            or (idx > 0 and _ENDS_WITH_COLON_RE.search(tokens[idx - 1]) is not None)
        )
        formatted.append(_format_token(token, strong))
    return " ".join(formatted)