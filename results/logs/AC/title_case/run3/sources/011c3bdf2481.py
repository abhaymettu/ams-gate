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
    upper = core.upper()
    if upper in _ACRONYMS:
        return upper
    lower = core.lower()
    if lower in _SMALL_WORDS and not forced:
        return lower
    return lower[:1].upper() + lower[1:]


def _format_token(token, first_of_title, last_of_title, after_colon):
    """Format one space-separated token, handling hyphenated compounds.

    Title-position flags apply only to the parts they describe:
      - first_of_title / after_colon force the token's first part.
      - last_of_title forces the token's last part.
    In a hyphenated word, the first and last parts are always forced.
    Middle parts follow the small-word rule.
    """
    parts = token.split("-")
    last_part = len(parts) - 1
    is_compound = last_part > 0
    out = []
    for i, part in enumerate(parts):
        lead, core, trail = _CORE_RE.match(part).groups()
        if not core:
            out.append(part)
            continue
        forced = False
        if is_compound and (i == 0 or i == last_part):
            forced = True
        if i == 0 and (first_of_title or after_colon):
            forced = True
        if i == last_part and last_of_title:
            forced = True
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
        after_colon = idx > 0 and _ENDS_WITH_COLON_RE.search(tokens[idx - 1]) is not None
        formatted.append(_format_token(
            token,
            first_of_title=idx == 0,
            last_of_title=idx == last_index,
            after_colon=after_colon,
        ))
    return " ".join(formatted)