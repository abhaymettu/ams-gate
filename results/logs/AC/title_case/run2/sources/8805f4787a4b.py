import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# Leading punctuation, the word core, trailing punctuation.
_EDGE_RE = re.compile(r"^(\W*)(.*?)(\W*)$")
# Colons are split out as their own markers so the word after one can be detected.
_COLON_RE = re.compile(r"(:)")


def _is_word(core):
    return any(ch.isalnum() for ch in core)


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
    tokens = x.split()  # also collapses all whitespace to single spaces
    if not tokens:
        raise ValueError("x must contain at least one word")
    if not any(ch.isalnum() for ch in x):
        raise ValueError("x must contain at least one letter or digit")

    # rows[r] holds the segments of whitespace-separated token r.
    # A segment is either the marker ":" or a (lead, core, trail) tuple.
    rows = []
    for tok in tokens:
        row = []
        for part in _COLON_RE.split(tok):
            if part == "":
                continue
            if part == ":":
                row.append(":")
            else:
                row.append(_EDGE_RE.match(part).groups())
        rows.append(row)

    word_slots = [
        (r, s)
        for r, row in enumerate(rows)
        for s, seg in enumerate(row)
        if seg != ":" and _is_word(seg[1])
    ]
    if not word_slots:
        raise ValueError("x must contain at least one letter or digit")
    first, last = word_slots[0], word_slots[-1]

    out_rows = []
    after_colon = False
    for r, row in enumerate(rows):
        rendered = []
        for s, seg in enumerate(row):
            if seg == ":":
                rendered.append(":")
                after_colon = True
                continue
            lead, core, trail = seg
            if not _is_word(core):
                # Punctuation-only piece: keep as is; does not clear the after-colon state.
                rendered.append(lead + core + trail)
                continue

            forced = (r, s) in (first, last) or after_colon
            pieces = core.split("-")
            nonempty = [j for j, p in enumerate(pieces) if p]
            ends = (nonempty[0], nonempty[-1])

            for j in nonempty:
                if len(nonempty) > 1:
                    # Hyphenated: first and last parts always capitalized;
                    # inner parts follow the small-word rule.
                    capitalize = j in ends or pieces[j].lower() not in _SMALL_WORDS
                else:
                    # Single word: small words stay lowercase unless first, last,
                    # or immediately after a colon.
                    capitalize = forced or pieces[j].lower() not in _SMALL_WORDS
                pieces[j] = _case_word(pieces[j], capitalize)

            rendered.append(lead + "-".join(pieces) + trail)
            after_colon = False
        out_rows.append("".join(rendered))

    return " ".join(out_rows)