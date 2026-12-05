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

    # Letters and digits in any script (underscore excluded). A word may contain
    # internal apostrophes (don't, NASA's). A chunk is one word or several words
    # joined by single hyphens.
    word_pat = r"[^\W_]+(?:['\u2019][^\W_]+)*"
    word_re = re.compile(word_pat)
    chunk_re = re.compile(word_pat + r"(?:-" + word_pat + r")*")
    head_re = re.compile(r"[^\W_]+")

    def case_word(w, force):
        head = head_re.match(w).group()
        if head.upper() in acronyms:
            return head.upper() + w[len(head):].lower()
        lowered = w.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    text = " ".join(x.split())
    if not word_re.search(text):
        raise ValueError("title must contain at least one letter or digit")

    chunks = list(chunk_re.finditer(text))
    last_chunk = len(chunks) - 1
    result = []
    prev_end = 0
    for ci, cm in enumerate(chunks):
        # The text between words holds only punctuation and spaces. A colon there
        # means the first word of this chunk immediately follows a colon.
        gap = text[prev_end:cm.start()]
        after_colon = ":" in gap

        chunk = cm.group()
        parts = list(word_re.finditer(chunk))
        last_part = len(parts) - 1
        hyphenated = last_part > 0

        pieces = []
        pos = 0
        for j, pm in enumerate(parts):
            force = (
                (ci == 0 and j == 0)
                or (ci == last_chunk and j == last_part)
                or (j == 0 and after_colon)
                or (hyphenated and j in (0, last_part))
            )
            pieces.append(chunk[pos:pm.start()])
            pieces.append(case_word(pm.group(), force))
            pos = pm.end()
        pieces.append(chunk[pos:])

        result.append(gap)
        result.append("".join(pieces))
        prev_end = cm.end()

    result.append(text[prev_end:])
    return "".join(result)