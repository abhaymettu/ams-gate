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


def _format_token(token, strong):
    """Format one space-separated token, handling hyphenated compounds.

    `strong` is True when the token is the first or last word of the title,
    or immediately follows a colon. For a hyphenated token, `strong` does not
    force the middle parts; only the first and last word-bearing parts are
    forced, and the rest follow the small-word rule.
    """
    parts = token.split("-")
    cores = [_CORE_RE.match(part).groups() for part in parts]
    word_idx = [
        i for i, (_, core, _) in enumerate(cores)
        if core and _HAS_WORD_RE.search(core)
    ]
    if not word_idx:
        return token

    compound = len(word_idx) > 1
    first, last = word_idx[0], word_idx[-1]
    out = []
    for i, (lead, core, trail) in enumerate(cores):
        if i not in word_idx:
            out.append(parts[i])
            continue
        if compound:
            # Edge parts of a hyphenated word are always capitalized.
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
    # Only tokens containing a letter or digit count as words for
    # first/last and after-colon positions.
    word_positions = [i for i, t in enumerate(tokens) if _HAS_WORD_RE.search(t)]
    first_word = word_positions[0]
    last_word = word_positions[-1]

    formatted = []
    pending_colon = False  # True when the previous word-less run ended with a colon
    for idx, token in enumerate(tokens):
        ends_colon = _ENDS_WITH_COLON_RE.search(token) is not None
        if _HAS_WORD_RE.search(token):
            strong = idx == first_word or idx == last_word or pending_colon
            formatted.append(_format_token(token, strong))
            pending_colon = ends_colon
        else:
            formatted.append(token)
            pending_colon = pending_colon or ends_colon
    return " ".join(formatted)