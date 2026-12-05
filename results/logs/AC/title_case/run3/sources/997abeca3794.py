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
# At least one letter or digit must be present for a token or title to count as a word.
_HAS_WORD_RE = re.compile(r"[^\W_]")


def _format_core(core, forced):
    """Format a bare word. `forced` means it must be capitalized (not a small word)."""
    upper = core.upper()
    if upper in _ACRONYMS:
        return upper
    lower = core.lower()
    if lower in _SMALL_WORDS and not forced:
        return lower
    return lower[:1].upper() + lower[1:]


def _format_token(token, strong):
    """Format one space-separated token, handling hyphenated compounds.

    `strong` is True when the token is the first or last word of the title,
    or immediately follows a colon. For a hyphenated compound, only the first
    and last core-bearing parts are forced to capitalize; `strong` does not
    reach the interior parts, which follow the small-word rule.
    """
    parts = token.split("-")
    matches = [_CORE_RE.match(part).groups() for part in parts]
    core_idx = [i for i, (_, core, _) in enumerate(matches) if core]
    is_compound = len(core_idx) > 1

    out = []
    for i, part in enumerate(parts):
        lead, core, trail = matches[i]
        if not core:
            out.append(part)
            continue
        if is_compound:
            forced = i == core_idx[0] or i == core_idx[-1]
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
    # First and last words are the first and last tokens that contain a letter
    # or digit, so trailing punctuation tokens do not steal the "last word" role.
    word_idx = [i for i, t in enumerate(tokens) if _HAS_WORD_RE.search(t)]
    first_word = word_idx[0]
    last_word = word_idx[-1]

    formatted = []
    for idx, token in enumerate(tokens):
        strong = (
            idx == first_word
            or idx == last_word
            or (idx > 0 and _ENDS_WITH_COLON_RE.search(tokens[idx - 1]) is not None)
        )
        formatted.append(_format_token(token, strong))
    return " ".join(formatted)