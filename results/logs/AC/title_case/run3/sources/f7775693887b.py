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
    # Acronyms may carry a possessive or contraction suffix, e.g. "NASA's".
    head, sep, tail = core.partition("'")
    if head.upper() in _ACRONYMS:
        return head.upper() + sep + tail.lower()
    lower = core.lower()
    if lower in _SMALL_WORDS and not forced:
        return lower
    return lower[:1].upper() + lower[1:]


def _format_token(token, strong):
    """Format one space-separated token, handling hyphenated compounds.

    `strong` is True when the token is the first or last word of the title,
    or immediately follows a colon. In a hyphenated compound, `strong` only
    forces the first and last parts; middle parts follow the small-word rule.
    """
    parts = token.split("-")
    is_compound = len(parts) > 1
    # Indices of parts that contain at least one letter or digit.
    core_indices = [
        i for i, part in enumerate(parts)
        if _CORE_RE.match(part).group(2)
    ]
    if not core_indices:
        return token
    first_core, last_core = core_indices[0], core_indices[-1]

    out = []
    for i, part in enumerate(parts):
        lead, core, trail = _CORE_RE.match(part).groups()
        if not core:
            out.append(part)
            continue
        if is_compound:
            # First and last parts of a hyphenated word are always capitalized.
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
    # First and last tokens that contain a letter or digit.
    word_indices = [i for i, t in enumerate(tokens) if _HAS_WORD_RE.search(t)]
    first_word, last_word = word_indices[0], word_indices[-1]

    formatted = []
    for idx, token in enumerate(tokens):
        strong = (
            idx == first_word
            or idx == last_word
            or (idx > 0 and _ENDS_WITH_COLON_RE.search(tokens[idx - 1]) is not None)
        )
        formatted.append(_format_token(token, strong))
    return " ".join(formatted)