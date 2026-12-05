import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# Leading punctuation, the word core, trailing punctuation.
_TOKEN_RE = re.compile(r"^(\W*)(.*?)(\W*)$")


def _case_segment(seg, capitalize):
    if seg.upper() in _UPPERCASE_WORDS:
        return seg.upper()
    if capitalize:
        return seg[:1].upper() + seg[1:].lower()
    return seg.lower()


def _case_word(word, capitalize):
    # Apostrophes split the word so "NASA's" keeps its acronym and
    # "don't" becomes "Don't" (only the first segment takes the capital).
    segments = word.split("'")
    out = []
    for k, seg in enumerate(segments):
        if not seg:
            out.append(seg)
        else:
            out.append(_case_segment(seg, capitalize if k == 0 else False))
    return "'".join(out)


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")
    tokens = x.split()  # collapses all whitespace runs to single spaces on rejoin
    if not tokens:
        raise ValueError("x must contain at least one word")

    parts_per_token = [_TOKEN_RE.match(tok).groups() for tok in tokens]
    word_positions = [
        i for i, (_, core, _) in enumerate(parts_per_token)
        if any(ch.isalnum() for ch in core)
    ]
    if not word_positions:
        raise ValueError("x must contain at least one letter or digit")
    first, last = word_positions[0], word_positions[-1]

    out = []
    after_colon = False
    for i, (lead, core, trail) in enumerate(parts_per_token):
        if i not in word_positions:
            # Punctuation-only token: keep as is, but remember a colon for the next word.
            out.append(tokens[i])
            after_colon = ":" in tokens[i]
            continue

        forced = i in (first, last) or after_colon or ":" in lead
        pieces = core.split("-")
        nonempty = [j for j, p in enumerate(pieces) if p]
        hyphenated = len(nonempty) > 1
        edges = {nonempty[0], nonempty[-1]} if hyphenated else set()

        for j in nonempty:
            if hyphenated and j in edges:
                # First and last part of a hyphenated word are always capitalized.
                capitalize = True
            else:
                # Inner or single parts: small words stay lowercase unless
                # the word is first, last, or follows a colon.
                capitalize = forced or pieces[j].lower() not in _SMALL_WORDS
            pieces[j] = _case_word(pieces[j], capitalize)

        out.append(lead + "-".join(pieces) + trail)
        after_colon = ":" in trail

    return " ".join(out)