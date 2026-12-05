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


def _format_token(token, strong_start, strong_end):
    """Format one space-separated token, handling hyphenated compounds.

    `strong_start` is True when the token is the first word of the title or
    immediately follows a colon. `strong_end` is True when the token is the
    last word of the title. Inside a hyphenated word, the first and last
    non-empty parts are always capitalized; middle parts follow the small-word
    rule unless they are the first or last word of the title (or follow a colon).
    """
    parts = token.split("-")
    pieces = [_CORE_RE.match(part).groups() for part in parts]
    content = [i for i, (_, core, _) in enumerate(pieces) if core]
    if not content:
        return token

    compound = len(parts) > 1
    first, last = content[0], content[-1]
    out = []
    for i, (lead, core, trail) in enumerate(pieces):
        if not core:
            out.append(lead + core + trail)
            continue
        forced = (i == first and (compound or strong_start)) or (
            i == last and (compound or strong_end)
        )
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
        strong_start = idx == 0 or bool(
            _ENDS_WITH_COLON_RE.search(tokens[idx - 1])
        )
        strong_end = idx == last_index
        formatted.append(_format_token(token, strong_start, strong_end))
    return " ".join(formatted)