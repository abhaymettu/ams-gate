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


def _render_acronym(core):
    """Return the rendered acronym for core (optionally possessive), or None."""
    upper = core.upper()
    if upper in ACRONYMS:
        return upper
    # Possessive: NASA's / NASA’s. Keep the apostrophe character the input used.
    if len(core) > 2 and core[-2] in "'\u2019" and core[-1].lower() == "s":
        base = core[:-2].upper()
        if base in ACRONYMS:
            return base + core[-2] + "s"
    return None


def _capitalize_core(core):
    """Uppercase the first character of core and lowercase the rest."""
    return core[:1].upper() + core[1:].lower()


def _render_token(token, force_cap):
    """Render one whitespace-delimited token, handling hyphenated parts."""
    parts = token.split("-")
    cored = [j for j, part in enumerate(parts) if _split_affixes(part)[1]]
    if not cored:
        return token
    first_j, last_j = cored[0], cored[-1]

    rendered = []
    for j, part in enumerate(parts):
        prefix, core, suffix = _split_affixes(part)
        if not core:
            rendered.append(part)
            continue

        acronym = _render_acronym(core)
        if acronym is not None:
            text = acronym
        elif len(cored) == 1:
            # Not hyphenated: principal words and forced positions are capitalized.
            keep_cap = force_cap or core.lower() not in SMALL_WORDS
            text = _capitalize_core(core) if keep_cap else core.lower()
        elif j in (first_j, last_j):
            # First and last part of a hyphenated word are always capitalized.
            text = _capitalize_core(core)
        elif core.lower() in SMALL_WORDS:
            # Middle parts follow the small-word rule.
            text = core.lower()
        else:
            text = _capitalize_core(core)

        rendered.append(prefix + text + suffix)

    return "-".join(rendered)


def solve(x):
    """Format text as a title.

    Collapses whitespace, capitalizes the first and last word and principal
    words, keeps small words lowercase (except after a colon), handles
    hyphenated words, uppercases known acronyms, and preserves attached
    punctuation.
    """
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")
    if any(not ch.isprintable() and not ch.isspace() for ch in x):
        raise ValueError("title contains control characters")

    tokens = x.split()
    if not tokens:
        raise ValueError("title must contain at least one word")

    word_positions = [i for i, t in enumerate(tokens) if _split_affixes(t)[1]]
    if not word_positions:
        raise ValueError("title must contain at least one alphanumeric word")
    first, last = word_positions[0], word_positions[-1]

    out = []
    after_colon = False
    for i, token in enumerate(tokens):
        prefix, core, suffix = _split_affixes(token)

        if not core:
            # Pure punctuation token: keep as-is and track whether it is a colon.
            out.append(token)
            after_colon = ":" in token
            continue

        force_cap = i in (first, last) or after_colon or ":" in prefix
        out.append(_render_token(token, force_cap))
        after_colon = ":" in suffix

    return " ".join(out)