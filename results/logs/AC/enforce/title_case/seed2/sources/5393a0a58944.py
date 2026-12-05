SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
ACRONYMS = frozenset({"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"})


def _split_affixes(token):
    """Split a token into (leading punctuation, core word, trailing punctuation)."""
    start = 0
    while start < len(token) and not token[start].isalnum():
        start += 1
    end = len(token)
    while end > start and not token[end - 1].isalnum():
        end -= 1
    return token[:start], token[start:end], token[end:]


def _render_acronym(piece):
    """Return the uppercase form if piece is a known acronym (optionally possessive), else None."""
    upper = piece.upper()
    if upper in ACRONYMS:
        return upper
    if upper.endswith("'S") and upper[:-2] in ACRONYMS:
        return upper[:-2] + "'s"
    return None


def _render_core(core, force_cap):
    """Render a core word (no surrounding punctuation), handling hyphenated parts."""
    pieces = core.split("-")
    n = len(pieces)
    rendered = []
    for j, piece in enumerate(pieces):
        acronym = _render_acronym(piece)
        if acronym is not None:
            rendered.append(acronym)
            continue
        lower = piece.lower()
        if n == 1:
            # Whole word: capitalize if first/last/after colon, or if not a small word.
            keep_cap = force_cap or lower not in SMALL_WORDS
        elif j == 0 or j == n - 1:
            # First and last part of a hyphenated word are always capitalized.
            keep_cap = True
        else:
            # Middle parts follow the small-word rule.
            keep_cap = lower not in SMALL_WORDS
        rendered.append(piece.capitalize() if keep_cap else lower)
    return "-".join(rendered)


def solve(x):
    """Format text as a title.

    Collapses whitespace, capitalizes the first and last word and principal
    words, keeps small words lowercase (unless first, last, or immediately
    after a colon), handles hyphenated words, uppercases known acronyms, and
    preserves attached punctuation.
    """
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")
    if any(not c.isprintable() and not c.isspace() for c in x):
        raise ValueError("title contains non-printable control characters")

    tokens = x.split()
    if not tokens:
        raise ValueError("title must contain at least one word")

    # Split each whitespace token at colons so every colon is a boundary.
    # Each entry is one segment; a segment after a colon is marked after_colon
    # if no alphanumeric word has been seen since that colon. Punctuation-only
    # segments do not clear the flag.
    entries = []
    pending_colon = False
    for ti, token in enumerate(tokens):
        for si, seg in enumerate(token.split(":")):
            if si > 0:
                pending_colon = True
            prefix, core, suffix = _split_affixes(seg)
            entries.append({
                "token": ti,
                "text": seg,
                "prefix": prefix,
                "core": core,
                "suffix": suffix,
                "after_colon": pending_colon,
            })
            if core:
                pending_colon = False

    core_idx = [k for k, e in enumerate(entries) if e["core"]]
    if not core_idx:
        raise ValueError("title must contain at least one alphanumeric word")
    first, last = core_idx[0], core_idx[-1]

    token_parts = [[] for _ in tokens]
    for k, e in enumerate(entries):
        if e["core"]:
            force_cap = k == first or k == last or e["after_colon"]
            rendered = e["prefix"] + _render_core(e["core"], force_cap) + e["suffix"]
        else:
            rendered = e["text"]
        token_parts[e["token"]].append(rendered)

    return " ".join(":".join(parts) for parts in token_parts)