import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# Leading non-word chars, word core, trailing non-word chars.
_TOKEN_RE = re.compile(r"^(\W*)(.*?)(\W*)$", re.DOTALL)
# A letter or digit. Underscore is excluded so "_" alone does not count as a word.
_ALNUM_RE = re.compile(r"[^\W_]")


def _has_alnum(text):
    return _ALNUM_RE.search(text) is not None


def _bare(text):
    """Return the lowercased word core with attached punctuation removed."""
    return _TOKEN_RE.match(text).group(2).lower()


def _case_piece(piece, capitalize):
    """Case one hyphen-free segment, keeping any attached punctuation."""
    lead, core, trail = _TOKEN_RE.match(piece).groups()
    if not _has_alnum(core):
        return piece
    if core.upper() in _UPPERCASE_WORDS:
        return lead + core.upper() + trail
    text = core.lower()
    if capitalize:
        # Capitalize the first letter or digit, so quoted parts like 'n' become 'N'.
        i = _ALNUM_RE.search(text).start()
        text = text[:i] + text[i].upper() + text[i + 1:]
    return lead + text + trail


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")
    tokens = x.split()  # collapses all runs of whitespace to single spaces
    if not tokens:
        raise ValueError("x must contain at least one word")

    parts = [_TOKEN_RE.match(tok).groups() for tok in tokens]
    word_positions = [i for i, (_, core, _) in enumerate(parts) if _has_alnum(core)]
    if not word_positions:
        raise ValueError("x must contain at least one letter or digit")
    first, last = word_positions[0], word_positions[-1]

    out = []
    after_colon = False
    for i, (lead, core, trail) in enumerate(parts):
        if not _has_alnum(core):
            # Punctuation-only token: emit unchanged. A colon here means the next
            # word follows a colon. Other punctuation (dashes, quotes) keeps the state.
            out.append(tokens[i])
            if ":" in tokens[i]:
                after_colon = True
            continue

        follows_colon = after_colon or ":" in lead
        forced = i in (first, last) or follows_colon

        if "-" not in core:
            pieces = [_case_piece(core, forced or core.lower() not in _SMALL_WORDS)]
        else:
            pieces = core.split("-")
            live = [j for j, p in enumerate(pieces) if _has_alnum(p)]
            # The core starts and ends with a word character, so the first and last
            # pieces always contain alphanumerics.
            ends = {live[0], live[-1]}
            for j in live:
                # First and last parts are always capitalized. Inner parts follow the
                # small-word rule, and a hyphenated word right after a colon is capitalized.
                capitalize = j in ends or follows_colon or _bare(pieces[j]) not in _SMALL_WORDS
                pieces[j] = _case_piece(pieces[j], capitalize)

        out.append(lead + "-".join(pieces) + trail)
        after_colon = ":" in trail

    return " ".join(out)