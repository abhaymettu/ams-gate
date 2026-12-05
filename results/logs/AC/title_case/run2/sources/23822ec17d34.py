import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# Leading punctuation, word core, trailing punctuation.
# The core is empty or starts and ends with a word character.
_TOKEN_RE = re.compile(r"(\W*)(.*?)(\W*)", re.DOTALL)


def _case_word(word, capitalize):
    """Case a single alphanumeric segment (no hyphens, no surrounding punctuation)."""
    upper = word.upper()
    if upper in _UPPERCASE_WORDS:
        return upper
    # Possessive or contraction of an acronym, e.g. "nasa's" -> "NASA's".
    head, sep, tail = word.partition("'")
    if sep and head.upper() in _UPPERCASE_WORDS:
        return head.upper() + "'" + tail.lower()
    if capitalize:
        return word[:1].upper() + word[1:].lower()
    return word.lower()


def solve(x):
    """Format text as a title using title-case style rules.

    Raises TypeError if x is not a str, and ValueError if x has no words
    or no letters/digits.
    """
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")

    tokens = x.split()  # collapses all whitespace runs to single separators
    if not tokens:
        raise ValueError("x must contain at least one word")

    parts = [_TOKEN_RE.fullmatch(tok).groups() for tok in tokens]
    word_idx = [i for i, (_, core, _) in enumerate(parts) if core]
    if not word_idx:
        raise ValueError("x must contain at least one letter or digit")
    first, last = word_idx[0], word_idx[-1]

    out = []
    after_colon = False  # True when the previous word-bearing token ended with ":"
    for i, (lead, core, trail) in enumerate(parts):
        if not core:
            # Punctuation-only token: keep verbatim. Only a colon changes the state.
            out.append(tokens[i])
            if ":" in tokens[i]:
                after_colon = True
            continue

        forced = i == first or i == last or after_colon
        pieces = core.split("-")
        nonempty = [j for j, p in enumerate(pieces) if p]

        if len(nonempty) > 1:
            # Hyphenated word: first and last parts are always capitalized;
            # inner parts follow the small-word list only.
            edges = {nonempty[0], nonempty[-1]}
            for j in nonempty:
                p = pieces[j]
                capitalize = j in edges or p.lower() not in _SMALL_WORDS
                pieces[j] = _case_word(p, capitalize)
        else:
            # Single word: small words stay lowercase unless forced.
            j = nonempty[0]
            p = pieces[j]
            pieces[j] = _case_word(p, forced or p.lower() not in _SMALL_WORDS)

        out.append(lead + "-".join(pieces) + trail)
        after_colon = ":" in trail

    return " ".join(out)