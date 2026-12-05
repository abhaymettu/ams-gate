import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# A word is a run of letters/digits, optionally with internal apostrophes ("don't", "it's").
# Everything else (hyphens, brackets, trailing punctuation) is a separator that is left untouched.
_WORD_RE = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")
_APOSTROPHE_RE = re.compile(r"['\u2019]")
# Text between two words that joins them into one hyphenated word: only hyphens and
# non-word punctuation, no whitespace and no colon.
_HYPHEN_JOIN_RE = re.compile(r"[^\w\s:]*-[^\w\s:]*")


def _is_small(word):
    return word.lower() in _SMALL_WORDS


def _case_word(word, capitalize):
    # Acronyms are matched on the part before any apostrophe, so "NASA's" -> "NASA's".
    base = _APOSTROPHE_RE.split(word, maxsplit=1)[0]
    if base.upper() in _UPPERCASE_WORDS:
        return base.upper() + word[len(base):].lower()
    if capitalize:
        return word[:1].upper() + word[1:].lower()
    return word.lower()


def solve(x):
    """Format text as a title using title-case style rules.

    - Runs of whitespace collapse to single spaces; leading and trailing space is dropped.
    - The first and last word are capitalized.
    - Small words stay lowercase unless first, last, or immediately after a colon.
    - Hyphenated words: the first and last parts are always capitalized; inner parts
      follow the small-word rule.
    - Listed acronyms are rendered uppercase.
    - Punctuation attached to words is preserved.
    """
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")

    text = " ".join(x.split())
    matches = list(_WORD_RE.finditer(text))
    if not matches:
        raise ValueError("x must contain at least one letter or digit")

    # Group matches into units. A unit is one title word, or several words joined by
    # hyphens. Each unit records whether it immediately follows a colon.
    units = []  # list of (list_of_matches, after_colon)
    prev_end = 0
    for m in matches:
        gap = text[prev_end:m.start()]
        if units and _HYPHEN_JOIN_RE.fullmatch(gap):
            units[-1][0].append(m)
        else:
            units.append(([m], ":" in gap))
        prev_end = m.end()

    last_unit = len(units) - 1
    replacements = []  # (start, end, new_text)
    for u_idx, (pieces, after_colon) in enumerate(units):
        if len(pieces) == 1:
            word = pieces[0].group()
            forced = u_idx == 0 or u_idx == last_unit or after_colon
            new_words = [_case_word(word, forced or not _is_small(word))]
        else:
            new_words = []
            last_piece = len(pieces) - 1
            for p_idx, m in enumerate(pieces):
                word = m.group()
                edge = p_idx == 0 or p_idx == last_piece
                new_words.append(_case_word(word, edge or not _is_small(word)))
        for m, new_word in zip(pieces, new_words):
            replacements.append((m.start(), m.end(), new_word))

    out = []
    pos = 0
    for start, end, new_word in replacements:
        out.append(text[pos:start])
        out.append(new_word)
        pos = end
    out.append(text[pos:])
    return "".join(out)