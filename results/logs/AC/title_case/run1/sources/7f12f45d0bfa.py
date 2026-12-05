import re


def solve(x):
    """Format a string as a title using title-case style rules.

    - Whitespace is collapsed to single spaces.
    - The first and last word are always capitalized.
    - Small words stay lowercase unless first, last, or right after a colon.
    - In a hyphenated word, the first and last parts are always capitalized;
      inner parts follow the small-word rule (position does not override it).
    - Listed acronyms are rendered uppercase.
    - Punctuation attached to words is preserved.
    """
    if not isinstance(x, str):
        raise TypeError(f"title must be a str, not {type(x).__name__}")

    small_words = {
        "a", "an", "and", "as", "at", "but", "by", "for", "in",
        "nor", "of", "on", "or", "so", "the", "to", "up", "yet",
    }
    acronyms = {
        "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL",
        "GPU", "CPU", "USA", "NATO",
    }

    # A word is a run of letters/digits, allowing internal apostrophes.
    word_re = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")
    head_re = re.compile(r"[^\W_]+")
    alnum_re = re.compile(r"[^\W_]")
    # Matches text (ending at the given position) that ends with a colon,
    # optional whitespace, and optional opening punctuation.
    after_colon_re = re.compile(r":\s*[^\w\s]*\Z")

    text = " ".join(x.split())
    if not text:
        raise ValueError("title must contain at least one non-whitespace character")

    matches = list(word_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")
    last_index = len(matches) - 1

    def titlecase(word):
        head = head_re.match(word).group(0)
        return head[:1].upper() + head[1:].lower() + word[len(head):].lower()

    def render(word, idx, start, left, right):
        head = head_re.match(word).group(0)
        if head.upper() in acronyms:
            return head.upper() + word[len(head):].lower()

        if left or right:
            if left != right:
                # First or last part of a hyphenated word: always capitalize.
                return titlecase(word)
            # Inner part of a hyphenated word: small-word rule only,
            # position in the title does not override it.
            if word.lower() in small_words:
                return word.lower()
            return titlecase(word)

        # Standalone word: first, last, or after a colon forces capitalization.
        special = (
            idx == 0
            or idx == last_index
            or after_colon_re.search(text, 0, start) is not None
        )
        if word.lower() in small_words and not special:
            return word.lower()
        return titlecase(word)

    out = []
    pos = 0
    for idx, m in enumerate(matches):
        s, e = m.span()
        word = m.group(0)
        # Hyphen joins this word to a neighbour on the left/right.
        left = s >= 2 and text[s - 1] == "-" and alnum_re.fullmatch(text[s - 2]) is not None
        right = e + 1 < len(text) and text[e] == "-" and alnum_re.fullmatch(text[e + 1]) is not None
        out.append(text[pos:s])
        out.append(render(word, idx, s, left, right))
        pos = e
    out.append(text[pos:])
    return "".join(out)