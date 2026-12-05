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
        "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU",
        "USA", "NATO",
    })

    # A word is a run of Unicode letters/digits (underscore excluded),
    # optionally with internal apostrophes (don't, NASA's).
    word_re = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")
    apostrophe_re = re.compile(r"['\u2019]")
    # Characters that may sit between a colon and the word it introduces.
    opener_chars = " \t\"'\u2018\u2019\u201c([{"

    def case_word(word, force):
        head = apostrophe_re.split(word, maxsplit=1)[0]
        if head.upper() in acronyms:
            return head.upper() + word[len(head):].lower()
        lowered = word.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    def after_colon(start):
        return text[:start].rstrip(opener_chars).endswith(":")

    text = " ".join(x.split())
    matches = list(word_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")

    last = len(matches) - 1
    pieces = []
    pos = 0
    for i, m in enumerate(matches):
        # A word is linked to its neighbour when only a single hyphen sits between them.
        prev_linked = i > 0 and text[matches[i - 1].end():m.start()] == "-"
        next_linked = i < last and text[m.end():matches[i + 1].start()] == "-"
        # Forced: first or last word of the title, after a colon, or the first
        # or last part of a hyphenated word (exactly one link means an edge).
        force = (
            i == 0
            or i == last
            or after_colon(m.start())
            or prev_linked != next_linked
        )
        pieces.append(text[pos:m.start()])
        pieces.append(case_word(m.group(), force))
        pos = m.end()
    pieces.append(text[pos:])
    return "".join(pieces)