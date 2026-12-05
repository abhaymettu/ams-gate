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
# True when a part ends with a colon, optionally followed by closing punctuation.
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

    # Each space-separated token is split into hyphen-separated parts.
    tokens = [token.split("-") for token in normalized.split(" ")]
    cores = [[_CORE_RE.match(part).groups() for part in parts] for parts in tokens]

    # (token, part) positions of every part that contains a word core.
    word_positions = [
        (t, j)
        for t, parts in enumerate(cores)
        for j, (_, core, _) in enumerate(parts)
        if core
    ]
    first_word = word_positions[0]
    last_word = word_positions[-1]

    formatted = []
    after_colon = False  # True when the current word immediately follows a colon.
    for t, parts in enumerate(cores):
        core_idx = [j for j, (_, core, _) in enumerate(parts) if core]
        # In a hyphenated word, the first and last word parts are always capitalized.
        if len(parts) > 1 and core_idx:
            compound_edges = {core_idx[0], core_idx[-1]}
        else:
            compound_edges = set()

        out = []
        for j, (lead, core, trail) in enumerate(parts):
            raw = tokens[t][j]
            if not core:
                # Pure punctuation: keep it as-is. A colon here still marks what follows.
                out.append(raw)
                if _ENDS_WITH_COLON_RE.search(raw):
                    after_colon = True
                continue
            forced = (
                (t, j) == first_word
                or (t, j) == last_word
                or after_colon
                or j in compound_edges
            )
            out.append(lead + _format_core(core, forced) + trail)
            after_colon = _ENDS_WITH_COLON_RE.search(raw) is not None
        formatted.append("-".join(out))

    return " ".join(formatted)