import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# A word is letters/digits, optionally joined by internal apostrophes (don't, NASA's).
# Underscores and other punctuation are separators, so they are preserved untouched.
_WORD_RE = re.compile(r"[^\W_]+(?:['’][^\W_]+)*")
# Text between two words that ends in a colon, allowing opening quotes/brackets before the word.
_AFTER_COLON_RE = re.compile(r":[\s\"'(\[{“‘«]*$")
# Possessive or contraction-style "'s" suffix, so acronyms like NASA's are still recognised.
_POSSESSIVE_RE = re.compile(r"['’][sS]$")


def _case_word(word, capitalize):
    stem = _POSSESSIVE_RE.sub("", word)
    suffix = word[len(stem):]
    if stem.upper() in _UPPERCASE_WORDS:
        return stem.upper() + suffix.lower()
    lowered = word.lower()
    if capitalize:
        # Words always start with a letter or digit, so capitalising the first character is safe.
        return lowered[:1].upper() + lowered[1:]
    return lowered


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")
    text = " ".join(x.split())  # collapse all whitespace runs to single spaces
    if not text:
        raise ValueError("x must contain at least one word")

    matches = list(_WORD_RE.finditer(text))
    if not matches:
        raise ValueError("x must contain at least one letter or digit")

    words = [m.group() for m in matches]
    n = len(words)
    # Text separating word k from the word before it (empty string context for the first word).
    gaps = [
        text[(matches[k - 1].end() if k else 0):matches[k].start()]
        for k in range(n)
    ]
    after_colon = [k > 0 and bool(_AFTER_COLON_RE.search(gaps[k])) for k in range(n)]

    # Group words joined directly by a single hyphen into compounds (state-of-the-art).
    groups = [[0]]
    for k in range(1, n):
        if gaps[k] == "-":
            groups[-1].append(k)
        else:
            groups.append([k])

    cased = [""] * n
    for group in groups:
        for pos, k in enumerate(group):
            word = words[k]
            if len(group) > 1:
                # Hyphenated: first and last parts are always capitalised;
                # inner parts follow the small-word rule.
                edge = pos in (0, len(group) - 1)
                capitalize = edge or word.lower() not in _SMALL_WORDS
            else:
                # Single word: capitalised if first, last, or immediately after a colon.
                forced = k in (0, n - 1) or after_colon[k]
                capitalize = forced or word.lower() not in _SMALL_WORDS
            cased[k] = _case_word(word, capitalize)

    # Rebuild the string, keeping every separator and attached punctuation exactly as written.
    out = []
    prev = 0
    for k, m in enumerate(matches):
        out.append(text[prev:m.start()])
        out.append(cased[k])
        prev = m.end()
    out.append(text[prev:])
    return "".join(out)