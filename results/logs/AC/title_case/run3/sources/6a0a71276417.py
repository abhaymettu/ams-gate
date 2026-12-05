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
# A possessive or contraction suffix such as 's or ’s, so that NASA's still matches NASA.
_POSSESSIVE_RE = re.compile(r"(.*?)(['\u2019][sS])", re.DOTALL)
# True when a token ends with a colon, optionally followed by closing punctuation.
_ENDS_WITH_COLON_RE = re.compile(r":\W*$")
# At least one letter or digit must be present for the title to be valid.
_HAS_WORD_RE = re.compile(r"[^\W_]")


def _format_core(core, forced):
    """Format a bare word. `forced` means it must be capitalized (not a small word)."""
    match = _POSSESSIVE_RE.fullmatch(core)
    if match:
        base, suffix = match.group(1), core[len(match.group(1)):]
    else:
        base, suffix = core, ""

    upper = base.upper()
    if upper and upper in _ACRONYMS:
        return upper + suffix.lower()

    lower = core.lower()
    if lower in _SMALL_WORDS and not forced:
        return lower
    return lower[:1].upper() + lower[1:]


def _format_token(token, strong):
    """Format one space-separated token, handling hyphenated compounds.

    `strong` is True when the token is the first or last word of the title,
    or immediately follows a colon. In a hyphenated word, `strong` forces
    capitalization only on the first and last parts; middle parts follow
    the small-word rule.
    """
    parts = token.split("-")
    pieces = [_CORE_RE.match(part).groups() for part in parts]
    core_idx = [i for i, (_, core, _) in enumerate(pieces) if core]
    if not core_idx:
        return token

    first, last = core_idx[0], core_idx[-1]
    is_hyphenated = len(parts) > 1

    out = []
    for i, part in enumerate(parts):
        lead, core, trail = pieces[i]
        if not core:
            out.append(part)
            continue
        if is_hyphenated:
            forced = i == first or i == last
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