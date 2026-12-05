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
        "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU",
        "USA", "NATO",
    })

    # A "letter" is any Unicode letter or digit, or a combining mark.
    # A word is a run of these, optionally with internal apostrophes (don't, NASA's).
    letter = r"(?:[^\W_]|[\u0300-\u036f])"
    word_re = re.compile(letter + r"+(?:['\u2019]" + letter + r"+)*")
    head_re = re.compile(letter + r"+")

    def case_word(word, forced):
        head = head_re.match(word).group()
        tail = word[len(head):].lower()
        if head.upper() in acronyms:
            return head.upper() + tail
        lowered = word.lower()
        if forced or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    # Collapse all runs of whitespace to single spaces.
    text = " ".join(x.split())

    matches = list(word_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")

    # Group words into hyphenated compounds: consecutive words whose
    # separator is exactly "-".
    groups = []
    for i, m in enumerate(matches):
        if i > 0 and text[matches[i - 1].end():m.start()] == "-":
            groups[-1].append(i)
        else:
            groups.append([i])

    # Decide which words must be capitalized regardless of the small-word list.
    n = len(matches)
    force = [False] * n
    force[0] = True          # first word of the title
    force[-1] = True         # last word of the title
    for group in groups:
        force[group[0]] = True   # first part of a hyphenated word
        force[group[-1]] = True  # last part of a hyphenated word
    for i in range(1, n):
        # Word immediately after a colon (only punctuation between them).
        if ":" in text[matches[i - 1].end():matches[i].start()]:
            force[i] = True

    # Rebuild the string, replacing each word and keeping all other characters.
    pieces = []
    pos = 0
    for i, m in enumerate(matches):
        pieces.append(text[pos:m.start()])
        pieces.append(case_word(m.group(), force[i]))
        pos = m.end()
    pieces.append(text[pos:])
    return "".join(pieces)