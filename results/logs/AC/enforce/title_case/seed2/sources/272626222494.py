SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
ACRONYMS = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}
_APOSTROPHES = ("'", "\u2019")


def _split_affixes(token):
    """Split a token into (leading punctuation, core word, trailing punctuation)."""
    start = 0
    while start < len(token) and not token[start].isalnum():
        start += 1
    end = len(token)
    while end > start and not token[end - 1].isalnum():
        end -= 1
    return token[:start], token[start:end], token[end:]


def _render_acronym(core):
    """Return the uppercase form if core is a known acronym (optionally possessive), else None."""
    upper = core.upper()
    if upper in ACRONYMS:
        return upper
    for apos in _APOSTROPHES:
        suffix = apos + "S"
        if upper.endswith(suffix) and upper[:-len(suffix)] in ACRONYMS:
            return upper[:-len(suffix)] + apos + "s"
    return None


def _is_small(part):
    """True if the core word of part (ignoring attached punctuation) is a small word."""
    _, core, _ = _split_affixes(part)
    return core.lower() in SMALL_WORDS


def _render_part(part, capitalize):
    """Render one hyphen-free piece, keeping its attached punctuation."""
    pre, core, suf = _split_affixes(part)
    if not core:
        return part
    word = _render_acronym(core)
    if word is None:
        if capitalize:
            word = core[0].upper() + core[1:].lower()
        else:
            word = core.lower()
    return pre + word + suf


def solve(x):
    """Format text as a title.

    Collapses whitespace, capitalizes the first and last word and principal
    words, keeps small words lowercase, handles hyphenated words, uppercases
    known acronyms, and preserves attached punctuation.

    Raises TypeError for non-string input and ValueError for input with no
    words or no alphanumeric content.
    """
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")

    tokens = x.split()
    if not tokens:
        raise ValueError("title must contain at least one word")

    affixes = [_split_affixes(t) for t in tokens]
    word_idx = [i for i, (_, core, _) in enumerate(affixes) if core]
    if not word_idx:
        raise ValueError("title must contain at least one alphanumeric word")
    first, last = word_idx[0], word_idx[-1]

    out = []
    after_colon = False
    for i, token in enumerate(tokens):
        pre, core, suf = affixes[i]

        if not core:
            # Pure punctuation token: keep as-is. A colon sets the flag;
            # other punctuation leaves it unchanged.
            out.append(token)
            if ":" in token:
                after_colon = True
            continue

        is_edge = i == first or i == last or after_colon or ":" in pre
        after_colon = ":" in suf

        parts = core.split("-")
        n = len(parts)
        rendered = []
        for j, part in enumerate(parts):
            if n == 1:
                cap = is_edge or not _is_small(part)
            else:
                # First and last parts of a hyphenated word are always capitalized;
                # middle parts follow the small-word rule only.
                cap = j in (0, n - 1) or not _is_small(part)
            rendered.append(_render_part(part, cap))

        out.append(pre + "-".join(rendered) + suf)

    return " ".join(out)