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


def _format_core(core, forced):
    """Format a bare word. `forced` means it must be capitalized (not a small word)."""
    # Handle possessives/contractions on acronyms, e.g. "NASA's" -> "NASA's".
    base, sep, suffix = core.partition("'")
    if base.upper() in _ACRONYMS:
        return base.upper() + (sep + suffix.lower() if sep else "")
    lower = core.lower()
    if lower in _SMALL_WORDS and not forced:
        return lower
    return lower[:1].upper() + lower[1:]


def _format_token(token, strong):
    """Format one space-separated token, handling hyphenated compounds.

    `strong` is True when the token is the first or last word of the title,
    or immediately follows a colon. For a hyphenated word, only its first and
    last parts (that contain text) are forced to capitalize; inner parts follow
    the small-word rule regardless of `strong`.
    """
    parts = token.split("-")
    matches = [_CORE_RE.match(p).groups() for p in parts]
    core_idx = [i for i, (_, core, _) in enumerate(matches) if core]
    if not core_idx:
        return token

    is_compound = len(parts) > 1
    first_core, last_core = core_idx[0], core_idx[-1]
    out = []
    for i, (lead, core, trail) in enumerate(matches):
        if not core:
            out.append(parts[i])
            continue
        if is_compound:
            forced = i == first_core or i == last_core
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