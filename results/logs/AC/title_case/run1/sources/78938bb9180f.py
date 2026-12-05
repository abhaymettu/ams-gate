import re


def solve(x):
    """Format a string as a title using title-case style rules.

    - Whitespace is collapsed to single spaces.
    - The first and last word are always capitalized.
    - Small words stay lowercase unless first, last, or right after a colon.
    - In a hyphenated word, the first and last parts are always capitalized;
      inner parts follow the small-word rule. A hyphenated word right after a
      colon keeps its inner small parts capitalized.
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
    # A "part" is a run of letters/digits, allowing internal apostrophes.
    part_re = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")
    head_re = re.compile(r"[^\W_]+")

    text = " ".join(x.split())
    if not text:
        raise ValueError("title must contain at least one non-whitespace character")

    matches = list(part_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")

    # Group parts into hyphen-joined words: "state-of-the-art" is one word of 4 parts.
    words = []
    for m in matches:
        if words and text[words[-1][-1].end():m.start()] == "-":
            words[-1].append(m)
        else:
            words.append([m])

    def is_after_colon(pos):
        i = pos - 1
        while i >= 0 and text[i] == " ":
            i -= 1
        return i >= 0 and text[i] == ":"

    def cap(part):
        head = head_re.match(part).group(0)
        rest = part[len(head):]
        if head.upper() in acronyms:
            cased = head.upper()
        else:
            cased = head[:1].upper() + head[1:].lower()
        return cased + rest.lower()

    pieces = []
    pos = 0
    last_word = len(words) - 1
    for wi, word in enumerate(words):
        after_colon = is_after_colon(word[0].start())
        edge = wi == 0 or wi == last_word or after_colon
        hyphenated = len(word) > 1
        for j, m in enumerate(word):
            part = m.group(0)
            head = head_re.match(part).group(0)
            if head.upper() in acronyms:
                new = cap(part)
            elif not hyphenated:
                if part.lower() in small_words and not edge:
                    new = part.lower()
                else:
                    new = cap(part)
            elif j == 0 or j == len(word) - 1:
                # First or last part of a hyphenated word: always capitalize.
                new = cap(part)
            elif part.lower() in small_words and not after_colon:
                new = part.lower()
            else:
                new = cap(part)
            pieces.append(text[pos:m.start()])
            pieces.append(new)
            pos = m.end()
    pieces.append(text[pos:])
    return "".join(pieces)