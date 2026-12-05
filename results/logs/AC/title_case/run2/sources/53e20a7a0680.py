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


def _case_word(word, capitalize):
    if word.upper() in _UPPERCASE_WORDS:
        return word.upper()
    if capitalize:
        return word[:1].upper() + word[1:].lower()
    return word.lower()


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")
    tokens = x.split()  # also collapses all whitespace to single spaces when rejoined
    if not tokens:
        raise ValueError("x must contain at least one word")

    parts_per_token = [_TOKEN_RE.match(tok).groups() for tok in tokens]
    word_positions = [i for i, (_, core, _) in enumerate(parts_per_token) if core]
    if not word_positions:
        raise ValueError("x must contain at least one letter or digit")
    first, last = word_positions[0], word_positions[-1]

    out = []
    after_colon = False
    for i, (lead, core, trail) in enumerate(parts_per_token):
        if not core:
            # Punctuation-only token: keep as is, but remember a trailing colon.
            out.append(tokens[i])
            after_colon = ":" in tokens[i]
            continue

        forced = i in (first, last) or after_colon or ":" in lead
        pieces = core.split("-")
        nonempty = [j for j, p in enumerate(pieces) if p]
        ends = {nonempty[0], nonempty[-1]}

        for j in nonempty:
            piece = pieces[j]
            if len(nonempty) > 1:
                # Hyphenated: first and last parts always capitalized;
                # inner parts follow the small-word rule.
                capitalize = j in ends or piece.lower() not in _SMALL_WORDS
            else:
                # Single word: small words stay lowercase unless first, last,
                # or immediately after a colon.
                capitalize = forced or piece.lower() not in _SMALL_WORDS
            pieces[j] = _case_word(piece, capitalize)

        out.append(lead + "-".join(pieces) + trail)
        after_colon = ":" in trail

    return " ".join(out)