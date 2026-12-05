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
# A maximal run of letters/digits inside a core (used for acronyms like NASA's).
_WORD_RUN_RE = re.compile(r"[^\W_]+")


def _format_core(core, forced):
    """Format a bare word. `forced` means it must be capitalized (not a small word)."""
    lower = core.lower()
    if lower in _SMALL_WORDS and not forced:
        return lower

    def _fix_run(match):
        run = match.group(0)
        upper = run.upper()
        return upper if upper in _ACRONYMS else run.lower()

    body = _WORD_RUN_RE.sub(_fix_run, core)
    return body[:1].upper() + body[1:]


def _format_token(token, strong_start, strong_end):
    """Format one space-separated token, handling hyphenated compounds.

    `strong_start` is True when the token is the first word of the title or
    immediately follows a colon. `strong_end` is True when it is the last word.
    Only the first and last parts of a hyphenated word are forced to be
    capitalized; middle parts follow the small-word rule.
    """
    parts = token.split("-")
    matches = [_CORE_RE.match(part).groups() for part in parts]
    core_idx = [i for i, (_, core, _) in enumerate(matches) if core]
    if not core_idx:
        return token

    first_core, last_core = core_idx[0], core_idx[-1]
    multi = len(core_idx) > 1  # hyphenated word with more than one real part

    out = []
    for i, part in enumerate(parts):
        lead, core, trail = matches[i]
        if not core:
            out.append(part)
            continue
        forced = (
            (i == first_core and (strong_start or multi))
            or (i == last_core and (strong_end or multi))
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
    word_idx = [i for i, t in enumerate(tokens) if _HAS_WORD_RE.search(t)]
    first_word, last_word = word_idx[0], word_idx[-1]

    formatted = []
    for idx, token in enumerate(tokens):
        strong_start = idx == first_word or (
            idx > 0 and _ENDS_WITH_COLON_RE.search(tokens[idx - 1]) is not None
        )
        strong_end = idx == last_word
        formatted.append(_format_token(token, strong_start, strong_end))
    return " ".join(formatted)