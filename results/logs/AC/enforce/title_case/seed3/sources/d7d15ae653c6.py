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

    # A word is a run of Unicode letters/digits, optionally with internal
    # apostrophes (don't, NASA's). Underscores and all other characters are
    # treated as punctuation and preserved unchanged.
    word_re = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")
    head_re = re.compile(r"[^\W_]+")
    # A colon followed only by non-alphanumeric characters, ending at the word.
    colon_re = re.compile(r":[\W_]*$")

    def case_word(word, force):
        head = head_re.match(word).group()
        if head.upper() in acronyms:
            return head.upper() + word[len(head):].lower()
        lowered = word.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    # Validate and collapse all whitespace runs to single spaces.
    text = " ".join(x.split())
    words = list(word_re.finditer(text))
    if not words:
        raise ValueError("title must contain at least one letter or digit")

    # Group words joined by a single hyphen (no spaces) into hyphenated compounds.
    groups = []
    for i, m in enumerate(words):
        if i > 0 and text[words[i - 1].end():m.start()] == "-":
            groups[-1].append(i)
        else:
            groups.append([i])

    # Decide which words must be capitalized regardless of the small-word list.
    last = len(words) - 1
    force_flags = [False] * len(words)
    for group in groups:
        first_idx = group[0]
        after_colon = colon_re.search(text[:words[first_idx].start()]) is not None
        for j, wi in enumerate(group):
            hyphen_edge = len(group) > 1 and (j == 0 or j == len(group) - 1)
            force_flags[wi] = (
                wi == 0
                or wi == last
                or hyphen_edge
                or (j == 0 and after_colon)
            )

    # Rebuild the text, replacing only word spans and keeping all punctuation.
    pieces = []
    pos = 0
    for i, m in enumerate(words):
        pieces.append(text[pos:m.start()])
        pieces.append(case_word(m.group(), force_flags[i]))
        pos = m.end()
    pieces.append(text[pos:])
    return "".join(pieces)