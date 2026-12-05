SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
ACRONYMS = frozenset({"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"})

_OPENERS = frozenset("\"'([{<“‘«")
_CLOSERS = "\"')]}>”’»"


def _split_affixes(token):
    """Split a token into (leading punctuation, core word, trailing punctuation)."""
    start = 0
    while start < len(token) and not token[start].isalnum():
        start += 1
    end = len(token)
    while end > start and not token[end - 1].isalnum():
        end -= 1
    return token[:start], token[start:end], token[end:]


def _ends_with_colon(token):
    """True if the token ends with a colon, ignoring trailing closing quotes/brackets."""
    return token.rstrip(_CLOSERS).endswith(":")


def _render_acronym(core):
    """Return the uppercase form if core is a known acronym (optionally possessive), else None."""
    upper = core.upper()
    if upper in ACRONYMS:
        return upper
    for apos in ("'", "’"):
        if len(core) > 2 and core[-2] == apos and core[-1] in "sS":
            base = core[:-2].upper()
            if base in ACRONYMS:
                return base + apos + "s"
    return None


def _render_core(core, force):
    """Render a single word core. Capitalize if forced or not a small word."""
    acronym = _render_acronym(core)
    if acronym is not None:
        return acronym
    lower = core.lower()
    if force or lower not in SMALL_WORDS:
        return core.capitalize()
    return lower


def _render_token(core_token, force_cap):
    """Render a word that may contain hyphens. force_cap applies to non-hyphenated words."""
    parts = core_token.split("-")
    split = [_split_affixes(p) for p in parts]
    word_parts = [j for j, (_, c, _) in enumerate(split) if c]
    multi = len(parts) > 1
    first_part, last_part = word_parts[0], word_parts[-1]

    rendered = []
    for j, (pre, core, suf) in enumerate(split):
        if not core:
            rendered.append(parts[j])
            continue
        if multi:
            # First and last part of a hyphenated word are always capitalized;
            # middle parts follow the small-word rule.
            force = j in (first_part, last_part)
        else:
            force = force_cap
        rendered.append(pre + _render_core(core, force) + suf)
    return "-".join(rendered)


def solve(x):
    """Format text as a title.

    Collapses whitespace, capitalizes the first and last word and principal
    words, keeps small words lowercase, handles hyphenated words, uppercases
    known acronyms, and preserves attached punctuation.
    """
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")
    for ch in x:
        if not ch.isspace() and not ch.isprintable():
            raise ValueError(f"title contains non-printable character {ch!r}")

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
        prefix, core, suffix = affixes[i]

        if not core:
            # Pure punctuation token: keep as-is, track colons.
            out.append(token)
            if _ends_with_colon(token):
                after_colon = True
            elif not set(token) <= _OPENERS:
                after_colon = False
            continue

        force_cap = i in (first, last) or after_colon or ":" in prefix
        out.append(prefix + _render_token(core, force_cap) + suffix)
        after_colon = _ends_with_colon(token)

    return " ".join(out)