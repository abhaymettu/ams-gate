import re


def solve(x):
    """Return ``x`` formatted as a title using the style rules.

    Whitespace is collapsed, the first and last words and principal words are
    capitalized, small words stay lowercase unless forced, hyphenated words
    have their first and last parts capitalized, and listed acronyms are
    uppercased. Punctuation attached to words is preserved.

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

    # Unicode-aware word: a run of letters/digits, optionally with internal
    # apostrophes (don't, NASA's, O'Neil).
    word_re = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")
    head_re = re.compile(r"[^\W_]+")

    def case_word(word, force):
        head = head_re.match(word).group()
        rest = word[len(head):].lower()
        if head.upper() in acronyms:
            return head.upper() + rest
        lowered = word.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    text = " ".join(x.split())
    matches = list(word_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")

    last = len(matches) - 1
    out = []
    pos = 0
    for i, m in enumerate(matches):
        # Text between neighbouring words; "-" alone means the words are
        # parts of one hyphenated word.
        gap_before = text[matches[i - 1].end():m.start()] if i > 0 else ""
        gap_after = text[m.end():matches[i + 1].start()] if i < last else ""

        joined_before = i > 0 and gap_before == "-"
        joined_after = i < last and gap_after == "-"
        after_colon = i > 0 and ":" in gap_before

        # Forced: first/last word of the title, word after a colon, or the
        # first/last part of a hyphenated word (not its middle parts).
        force = (
            i == 0
            or i == last
            or after_colon
            or (joined_before != joined_after)
        )

        out.append(text[pos:m.start()])
        out.append(case_word(m.group(), force))
        pos = m.end()
    out.append(text[pos:])

    return "".join(out)