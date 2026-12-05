def solve(x):
    """Return ``x`` formatted as a title using the style rules.

    Raises TypeError if ``x`` is not a str, and ValueError if it contains
    no letters or digits.
    """
    import re

    if not isinstance(x, str):
        raise TypeError(f"solve() expects a str, got {type(x).__name__}")

    small_words = frozenset({
        "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
        "of", "on", "or", "so", "the", "to", "up", "yet",
    })
    acronyms = frozenset({
        "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
    })

    # A word is a run of Unicode letters/digits (no underscore), optionally
    # with internal apostrophes (don't, NASA's).
    word = r"[^\W_]+(?:['\u2019][^\W_]+)*"
    word_re = re.compile(word)
    # A hyphenated chain is words joined directly by hyphens (state-of-the-art).
    chain_re = re.compile(word + r"(?:-" + word + r")*")
    # Text before a word ends in a colon plus optional non-word characters (e.g. ': "').
    after_colon_re = re.compile(r":\W*\Z")
    apostrophe_re = re.compile(r"['\u2019]")

    def case_word(w, force):
        base = apostrophe_re.split(w, maxsplit=1)[0]
        if base.upper() in acronyms:
            return base.upper() + w[len(base):].lower()
        lowered = w.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    text = " ".join(x.split())
    if not word_re.search(text):
        raise ValueError("title must contain at least one letter or digit")

    # Record every word as (start, end, hyphen-part index, parts in its chain).
    words = []
    for ch in chain_re.finditer(text):
        parts = list(word_re.finditer(ch.group()))
        for pi, p in enumerate(parts):
            words.append((ch.start() + p.start(), ch.start() + p.end(), pi, len(parts)))

    last = len(words) - 1
    pieces = []
    pos = 0
    for k, (start, end, pi, n_parts) in enumerate(words):
        hyphen_edge = n_parts > 1 and pi in (0, n_parts - 1)
        after_colon = pi == 0 and after_colon_re.search(text[:start]) is not None
        force = k == 0 or k == last or hyphen_edge or after_colon
        pieces.append(text[pos:start])
        pieces.append(case_word(text[start:end], force))
        pos = end
    pieces.append(text[pos:])
    return "".join(pieces)