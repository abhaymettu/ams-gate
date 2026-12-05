import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})

# A word is a run of letters/digits, optionally joined by apostrophes (don't, NASA's).
_WORD_PATTERN = r"[^\W_]+(?:['\u2019][^\W_]+)*"
# A group is one word or several words joined by hyphens (well-known).
_GROUP_RE = re.compile(_WORD_PATTERN + r"(?:-" + _WORD_PATTERN + r")*")
_ALNUM_RUN_RE = re.compile(r"[^\W_]+")


def _case_piece(piece, capitalize):
    """Case one hyphen part. Acronyms are uppercased even when they carry attached punctuation."""
    text = piece.lower()
    text = _ALNUM_RUN_RE.sub(
        lambda m: m.group(0).upper() if m.group(0).upper() in _UPPERCASE_WORDS else m.group(0),
        text,
    )
    if capitalize:
        # Pieces always start with a letter or digit, so the first character is the one to capitalize.
        text = text[:1].upper() + text[1:]
    return text


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")

    # Collapse all whitespace runs to single spaces.
    text = " ".join(x.split())
    if not text:
        raise ValueError("x must contain at least one word")

    groups = list(_GROUP_RE.finditer(text))
    if not groups:
        raise ValueError("x must contain at least one letter or digit")

    out = []
    pos = 0
    last_index = len(groups) - 1
    for idx, match in enumerate(groups):
        # Text between the previous group and this one: spaces and attached punctuation.
        separator = text[pos:match.start()]
        out.append(separator)

        # Forced capitalization: first or last word of the title, or immediately after a colon.
        after_colon = ":" in separator
        forced = idx == 0 or idx == last_index or after_colon

        pieces = match.group(0).split("-")
        if len(pieces) == 1:
            capitalize = forced or pieces[0].lower() not in _SMALL_WORDS
            out.append(_case_piece(pieces[0], capitalize))
        else:
            # Hyphenated: first and last parts always capitalized; inner parts follow the small-word rule.
            last_piece = len(pieces) - 1
            for j, piece in enumerate(pieces):
                capitalize = j == 0 or j == last_piece or piece.lower() not in _SMALL_WORDS
                pieces[j] = _case_piece(piece, capitalize)
            out.append("-".join(pieces))

        pos = match.end()

    # Trailing punctuation after the last word.
    out.append(text[pos:])
    return "".join(out)