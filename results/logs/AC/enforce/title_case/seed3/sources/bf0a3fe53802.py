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

    # Letters and digits in any script (underscore excluded), so "café" is one word.
    alnum = r"[^\W_]"
    # A word is an alphanumeric run with optional internal apostrophes (don't, NASA's).
    word_re = re.compile(rf"{alnum}+(?:['\u2019]{alnum}+)*")
    head_re = re.compile(rf"{alnum}+")
    # True when only non-alphanumeric characters separate the text end from a colon.
    after_colon_re = re.compile(r":[\W_]*\Z")

    def case_word(word, force):
        head = head_re.match(word).group()
        rest = word[len(head):]
        if head.upper() in acronyms:
            return head.upper() + rest.lower()
        lowered = word.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    text = " ".join(x.split())
    words = list(word_re.finditer(text))
    if not words:
        raise ValueError("title must contain at least one letter or digit")

    # For each word: its whitespace-token start and hyphen-segment index within that token.
    info = []
    # Per token: lowest and highest hyphen-segment index that holds a word.
    bounds = {}
    for m in words:
        token_start = text.rfind(" ", 0, m.start()) + 1
        seg = text.count("-", token_start, m.start())
        info.append((token_start, seg))
        lo, hi = bounds.get(token_start, (seg, seg))
        bounds[token_start] = (min(lo, seg), max(hi, seg))

    last = len(words) - 1
    pieces = []
    pos = 0
    for i, m in enumerate(words):
        token_start, seg = info[i]
        lo, hi = bounds[token_start]
        after_colon = after_colon_re.search(text[:m.start()]) is not None
        force = (
            i == 0
            or i == last
            or after_colon
            # First or last hyphen part of a hyphenated word.
            or (lo != hi and seg in (lo, hi))
        )
        pieces.append(text[pos:m.start()])
        pieces.append(case_word(m.group(), force))
        pos = m.end()
    pieces.append(text[pos:])

    return "".join(pieces)