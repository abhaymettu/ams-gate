import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# Leading punctuation, word core (starts and ends with a word character), trailing punctuation.
_TOKEN_RE = re.compile(r"^(\W*)(.*?)(\W*)$")
# Possessive suffix on a word, e.g. "NASA's" or "CPU’s".
_POSSESSIVE_RE = re.compile(r"^(.+?)(['’]s)$", re.IGNORECASE)


def _case_word(word, capitalize):
    upper = word.upper()
    if upper in _UPPERCASE_WORDS:
        return upper
    m = _POSSESSIVE_RE.match(word)
    if m and m.group(1).upper() in _UPPERCASE_WORDS:
        return m.group(1).upper() + m.group(2).lower()
    if capitalize:
        return word[:1].upper() + word[1:].lower()
    return word.lower()


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")
    tokens = x.split()  # collapses all whitespace runs to single spaces when rejoined
    if not tokens:
        raise ValueError("x must contain at least one word")

    parts = [_TOKEN_RE.match(tok).groups() for tok in tokens]
    word_idx = [i for i, (_, core, _) in enumerate(parts) if core]
    if not word_idx:
        raise ValueError("x must contain at least one letter or digit")
    first, last = word_idx[0], word_idx[-1]

    out = []
    after_colon = False
    for i, (lead, core, trail) in enumerate(parts):
        if not core:
            # Punctuation-only token: keep as is; track whether it ends a colon.
            out.append(tokens[i])
            after_colon = ":" in tokens[i]
            continue

        forced = i in (first, last) or after_colon or ":" in lead
        pieces = core.split("-")
        nonempty = [j for j, p in enumerate(pieces) if p]

        if len(nonempty) > 1:
            # Hyphenated: first and last parts are always capitalized;
            # inner parts follow the small-word rule.
            ends = (nonempty[0], nonempty[-1])
            for j in nonempty:
                capitalize = j in ends or pieces[j].lower() not in _SMALL_WORDS
                pieces[j] = _case_word(pieces[j], capitalize)
        else:
            # Single word: small words stay lowercase unless forced.
            j = nonempty[0]
            capitalize = forced or pieces[j].lower() not in _SMALL_WORDS
            pieces[j] = _case_word(pieces[j], capitalize)

        out.append(lead + "-".join(pieces) + trail)
        after_colon = ":" in trail

    return " ".join(out)