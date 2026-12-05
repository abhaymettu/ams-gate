import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# Leading punctuation, the word core (starts and ends with a word character), trailing punctuation.
_TOKEN_RE = re.compile(r"^(\W*)(.*?)(\W*)$")
# Splits an optional possessive suffix ('s or ’s) off a word so "NASA's" is handled as "NASA" + "'s".
_POSSESSIVE_RE = re.compile(r"^(.*?)((?:['’]s)?)$", re.IGNORECASE)


def _case_word(word, capitalize):
    stem, possessive = _POSSESSIVE_RE.match(word).groups()
    if stem.upper() in _UPPERCASE_WORDS:
        return stem.upper() + possessive.lower()
    if capitalize:
        return word[:1].upper() + word[1:].lower()
    return word.lower()


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")
    tokens = x.split()  # collapses all whitespace; rejoined with single spaces below
    if not tokens:
        raise ValueError("x must contain at least one word")

    parts = [_TOKEN_RE.match(tok).groups() for tok in tokens]
    word_positions = [i for i, (_, core, _) in enumerate(parts) if core]
    if not word_positions:
        raise ValueError("x must contain at least one letter or digit")
    first, last = word_positions[0], word_positions[-1]

    out = []
    after_colon = False
    for i, (lead, core, trail) in enumerate(parts):
        if not core:
            # Punctuation-only token: keep as is, but remember whether it contains a colon.
            out.append(tokens[i])
            after_colon = ":" in tokens[i]
            continue

        forced = i in (first, last) or after_colon or ":" in lead
        pieces = core.split("-")
        nonempty = [j for j, p in enumerate(pieces) if p]
        ends = {nonempty[0], nonempty[-1]}
        hyphenated = len(nonempty) > 1

        for j in nonempty:
            piece = pieces[j]
            if hyphenated:
                # First and last parts are always capitalized; inner parts follow the small-word rule.
                capitalize = j in ends or piece.lower() not in _SMALL_WORDS
            else:
                # Single word: small words stay lowercase unless first, last, or after a colon.
                capitalize = forced or piece.lower() not in _SMALL_WORDS
            pieces[j] = _case_word(piece, capitalize)

        out.append(lead + "-".join(pieces) + trail)
        after_colon = ":" in tokens[i]

    return " ".join(out)