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
    # Possessive acronyms such as "NASA's" keep the acronym uppercase.
    if len(core) > 2 and core[-2:].lower() == "'s" and core[:-2].upper() in _ACRONYMS:
        return core[:-2].upper() + core[-2:].lower()
    lower = core.lower()
    if lower in _SMALL_WORDS and not forced:
        return lower
    return lower[:1].upper() + lower[1:]


def _format_token(token, start_strong, end_strong):
    """Format one space-separated token, handling hyphenated compounds.

    `start_strong` is True when the token is the first word of the title or
    immediately follows a colon. `end_strong` is True when the token is the
    last word of the title. Each flag applies only to the token's own edge
    part, so inner small words in a compound stay lowercase.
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
        is_first = i == 0
        is_last = i == last_part
        # Edge parts of a compound are always capitalized. For a plain word,
        # the start/end flags decide. Inner compound parts follow the small-word rule.
        forced = (
            (is_first and start_strong)
            or (is_last and end_strong)
            or (is_compound and (is_first or is_last))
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
        after_colon = idx > 0 and _ENDS_WITH_COLON_RE.search(tokens[idx - 1]) is not None
        start_strong = idx == 0 or after_colon
        end_strong = idx == last_index
        formatted.append(_format_token(token, start_strong, end_strong))
    return " ".join(formatted)