import re


def solve(x):
    """Return ``x`` formatted as a title using the style rules.

    Raises TypeError if ``x`` is not a str, and ValueError if it contains
    no letters or digits.
    """
    if not isinstance(x, str):
        raise TypeError(f"solve() expects a str, got {type(x).__name__}")

    small_words = frozenset({
        "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
        "of", "on", "or", "so", "the", "to", "up", "yet",
    })
    acronyms = frozenset({
        "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
    })

    # A word is a run of Unicode letters/digits (underscore excluded), optionally
    # with internal apostrophes (don't, NASA's, it\u2019s).
    word_re = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")
    stem_re = re.compile(r"[^\W_]+")
    # Text preceding a word that ends in a colon plus only non-word characters.
    after_colon_re = re.compile(r":\W*$")

    text = " ".join(x.split())
    matches = list(word_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")

    # Group words joined by exactly one hyphen, e.g. "state-of-the-art".
    groups = []
    for i, m in enumerate(matches):
        if i and text[matches[i - 1].end():m.start()] == "-":
            groups[-1].append(i)
        else:
            groups.append([i])

    # Decide which words must be capitalized regardless of the small-word rule.
    forced = [False] * len(matches)
    forced[0] = True                      # first word of the title
    forced[-1] = True                     # last word of the title
    for group in groups:
        if len(group) > 1:                # first and last part of a hyphenated word
            forced[group[0]] = True
            forced[group[-1]] = True
    for i, m in enumerate(matches):
        if after_colon_re.search(text[:m.start()]):
            forced[i] = True

    def cap_word(word, force):
        stem = stem_re.match(word).group()
        if stem.upper() in acronyms:
            return stem.upper() + word[len(stem):].lower()
        lower = word.lower()
        if not force and lower in small_words:
            return lower
        return lower[:1].upper() + lower[1:]

    # Rebuild the string, replacing only the words and keeping all other characters.
    pieces = []
    pos = 0
    for i, m in enumerate(matches):
        pieces.append(text[pos:m.start()])
        pieces.append(cap_word(m.group(), forced[i]))
        pos = m.end()
    pieces.append(text[pos:])
    return "".join(pieces)