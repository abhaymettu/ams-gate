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

    # A word is a run of Unicode letters/digits, optionally with internal
    # apostrophes (don't, NASA's). Underscore is treated as punctuation.
    word_re = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")
    head_re = re.compile(r"[^\W_]+")
    # Separator text that ends in a colon (plus any non-word characters after it).
    colon_sep_re = re.compile(r":\W*$")
    # Separator text that joins two words into one hyphenated word.
    hyphen_sep_re = re.compile(r"-+")

    text = " ".join(x.split())
    matches = list(word_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")
    n = len(matches)

    # Text between each word and the word before it ("" for the first word).
    seps = [""] + [
        text[matches[i - 1].end():matches[i].start()] for i in range(1, n)
    ]

    # Group words into hyphen chains: consecutive words joined only by hyphens.
    chain_of = []        # chain index for each word
    chain_bounds = []    # [first word index, last word index] for each chain
    for i in range(n):
        if i and hyphen_sep_re.fullmatch(seps[i]):
            chain_of.append(len(chain_bounds) - 1)
            chain_bounds[-1][1] = i
        else:
            chain_of.append(len(chain_bounds))
            chain_bounds.append([i, i])

    def case_word(word, force):
        head = head_re.match(word).group()
        if head.upper() in acronyms:
            return head.upper() + word[len(head):].lower()
        lowered = word.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    pieces = []
    pos = 0
    for i, m in enumerate(matches):
        first, last = chain_bounds[chain_of[i]]
        force = (
            i == 0                                   # first word of the title
            or i == n - 1                            # last word of the title
            or bool(colon_sep_re.search(seps[i]))    # immediately after a colon
            or (first != last and i in (first, last))  # first/last part of a hyphenated word
        )
        pieces.append(text[pos:m.start()])
        pieces.append(case_word(m.group(), force))
        pos = m.end()
    pieces.append(text[pos:])
    return "".join(pieces)