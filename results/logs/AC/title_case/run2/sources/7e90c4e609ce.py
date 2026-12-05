import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# Leading non-word chars, core, trailing non-word chars. Core starts with a word char when non-empty.
_TOKEN_RE = re.compile(r"(\W*)(.*?)(\W*)")
_ALNUM_RE = re.compile(r"[^\W_]")
_POSSESSIVE_RE = re.compile(r"['\u2019][sS]\Z")


def _is_small(piece):
    core = _TOKEN_RE.fullmatch(piece).group(2)
    return core.lower() in _SMALL_WORDS


def _case_word(piece, capitalize):
    lead, core, trail = _TOKEN_RE.fullmatch(piece).groups()
    if not _ALNUM_RE.search(core):
        return piece

    # Known acronyms keep their form, including a possessive ending ('s).
    stem = _POSSESSIVE_RE.sub("", core)
    if stem and stem.upper() in _UPPERCASE_WORDS:
        return lead + stem.upper() + core[len(stem):].lower() + trail

    if capitalize:
        # Uppercase the first letter or digit, not a leading quote or bracket.
        m = _ALNUM_RE.search(core)
        i = m.start()
        core = core[:i] + core[i].upper() + core[i + 1:].lower()
    else:
        core = core.lower()
    return lead + core + trail


def solve(x):
    """Format text as a title using title-case style rules.

    Whitespace runs collapse to single spaces. The first and last words, and
    every principal word, are capitalized. Small words stay lowercase unless
    they are first, last, or immediately follow a colon. Hyphenated words
    capitalize their first and last parts, and apply the small-word rule to
    the parts between. Known acronyms are rendered uppercase. Attached
    punctuation is preserved.
    """
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")
    tokens = x.split()  # splitting on any whitespace and rejoining collapses runs to one space
    if not tokens:
        raise ValueError("x must contain at least one word")

    parts = [_TOKEN_RE.fullmatch(tok).groups() for tok in tokens]
    word_positions = [i for i, (_, core, _) in enumerate(parts) if _ALNUM_RE.search(core)]
    if not word_positions:
        raise ValueError("x must contain at least one letter or digit")
    first, last = word_positions[0], word_positions[-1]

    out = []
    after_colon = False
    for i, (lead, core, trail) in enumerate(parts):
        if not _ALNUM_RE.search(core):
            # Punctuation-only token: keep as is, but remember whether it ends a colon clause.
            out.append(tokens[i])
            after_colon = ":" in tokens[i]
            continue

        forced = i in (first, last) or after_colon or ":" in lead
        pieces = core.split("-")
        active = [j for j, p in enumerate(pieces) if _ALNUM_RE.search(p)]

        if len(active) > 1:
            # Hyphenated: first and last parts always capitalized;
            # inner parts follow the small-word rule.
            ends = {active[0], active[-1]}
            for j in active:
                capitalize = j in ends or not _is_small(pieces[j])
                pieces[j] = _case_word(pieces[j], capitalize)
        else:
            # Single word: small words stay lowercase unless forced.
            j = active[0]
            pieces[j] = _case_word(pieces[j], forced or not _is_small(pieces[j]))

        out.append(lead + "-".join(pieces) + trail)
        after_colon = ":" in trail

    return " ".join(out)