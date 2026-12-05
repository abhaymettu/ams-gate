import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# Leading punctuation, word core, trailing punctuation. Used with fullmatch.
_TOKEN_RE = re.compile(r"(\W*)(.*?)(\W*)", re.DOTALL)


def _is_word(core):
    """A core is a real word only if it contains a letter or digit."""
    return any(ch.isalnum() for ch in core)


def _case_word(word, capitalize):
    upper = word.upper()
    if upper in _UPPERCASE_WORDS:
        return upper
    if capitalize:
        return word[:1].upper() + word[1:].lower()
    return word.lower()


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")

    tokens = x.split()  # collapses all whitespace runs to single separators
    if not tokens:
        raise ValueError("x must contain at least one word")

    parts = [_TOKEN_RE.fullmatch(tok).groups() for tok in tokens]
    word_positions = [i for i, (_, core, _) in enumerate(parts) if _is_word(core)]
    if not word_positions:
        raise ValueError("x must contain at least one letter or digit")
    first, last = word_positions[0], word_positions[-1]

    out = []
    after_colon = False
    for i, (lead, core, trail) in enumerate(parts):
        if not _is_word(core):
            # Punctuation-only token: keep verbatim. It does not reset
            # the after-colon state, but a colon in it sets the state.
            out.append(tokens[i])
            if ":" in tokens[i]:
                after_colon = True
            continue

        # Position rules apply to every part of the word, including hyphenated ones.
        forced = i in (first, last) or after_colon or ":" in lead

        pieces = core.split("-")
        nonempty = [j for j, p in enumerate(pieces) if p]
        ends = {nonempty[0], nonempty[-1]}
        hyphenated = len(nonempty) > 1

        for j in nonempty:
            piece = pieces[j]
            if hyphenated:
                # First and last parts are always capitalized; inner parts
                # follow the small-word rule (and the position rule).
                capitalize = forced or j in ends or piece.lower() not in _SMALL_WORDS
            else:
                capitalize = forced or piece.lower() not in _SMALL_WORDS
            pieces[j] = _case_word(piece, capitalize)

        out.append(lead + "-".join(pieces) + trail)
        after_colon = ":" in trail

    return " ".join(out)