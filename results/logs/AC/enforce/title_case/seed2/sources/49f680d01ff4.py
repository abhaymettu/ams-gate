import re

SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
ACRONYMS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
_ENDS_WITH_COLON = re.compile(r":\W*\Z")


def _split_affixes(token):
    """Split a token into (leading punctuation, core word, trailing punctuation)."""
    start = 0
    while start < len(token) and not token[start].isalnum():
        start += 1
    end = len(token)
    while end > start and not token[end - 1].isalnum():
        end -= 1
    return token[:start], token[start:end], token[end:]


def _capitalize(word):
    """Uppercase the first alphanumeric character and lowercase the rest."""
    for i, ch in enumerate(word):
        if ch.isalnum():
            return word[:i] + ch.upper() + word[i + 1:].lower()
    return word.lower()


def _render_acronym(word):
    """Return the uppercase form if word is a known acronym (optionally possessive), else None."""
    upper = word.upper()
    if upper in ACRONYMS:
        return upper
    if upper.endswith("'S") and upper[:-2] in ACRONYMS:
        return upper[:-2] + "'s"
    return None


def _is_small(word):
    return word.lower() in SMALL_WORDS


def solve(x):
    """Format text as a title.

    Collapses whitespace, capitalizes the first and last word and principal
    words, keeps small words lowercase (except first, last, or directly after
    a colon), handles hyphenated words part by part, uppercases known
    acronyms, and preserves attached punctuation.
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
        prefix, core, suffix = affixes[i]
        ends_with_colon = _ENDS_WITH_COLON.search(token) is not None

        if not core:
            # Pure punctuation token: keep as-is, only track colons.
            out.append(token)
            after_colon = ends_with_colon
            continue

        force_cap = i == first or i == last or after_colon or ":" in prefix
        parts = core.split("-")
        n = len(parts)
        rendered = []

        for j, part in enumerate(parts):
            lead, word, trail = _split_affixes(part)
            if not word:
                rendered.append(part)
                continue

            acronym = _render_acronym(word)
            if acronym is not None:
                text = acronym
            elif n == 1:
                if force_cap or not _is_small(word):
                    text = _capitalize(word)
                else:
                    text = word.lower()
            elif j == 0 or j == n - 1:
                # First and last part of a hyphenated word are always capitalized.
                text = _capitalize(word)
            elif _is_small(word):
                # Middle parts follow the small-word rule.
                text = word.lower()
            else:
                text = _capitalize(word)

            rendered.append(lead + text + trail)

        out.append(prefix + "-".join(rendered) + suffix)
        after_colon = ends_with_colon

    return " ".join(out)