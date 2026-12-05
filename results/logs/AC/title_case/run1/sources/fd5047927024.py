import re


def solve(x):
    """Format a string as a title using title-case style rules.

    - Whitespace is collapsed to single spaces.
    - The first and last word are always capitalized.
    - Small words stay lowercase unless first, last, or right after a colon.
    - In a hyphenated word, the first and last parts are always capitalized;
      inner parts follow the small-word rule regardless of where the word
      sits in the title.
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
    alnum_re = re.compile(r"[^\W_]")
    # Text ending in a colon, optionally followed by spaces or opening quotes/brackets.
    after_colon_re = re.compile(r":[\s\"'\u2018\u201c(\[]*$")

    text = " ".join(x.split())
    if not text:
        raise ValueError("title must contain at least one non-whitespace character")

    matches = list(part_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")

    def word_span(pos):
        """Character span of the whitespace-delimited word containing pos."""
        start = text.rfind(" ", 0, pos) + 1
        end = text.find(" ", pos)
        return start, (len(text) if end == -1 else end)

    first_start, first_end = word_span(matches[0].start())
    last_start, last_end = word_span(matches[-1].start())

    def cased(part, force):
        head = head_re.match(part).group(0)
        rest = part[len(head):]
        if head.upper() in acronyms:
            return head.upper() + rest.lower()
        if force or part.lower() not in small_words:
            return head[:1].upper() + head[1:].lower() + rest.lower()
        return part.lower()

    out = []
    pos = 0
    for m in matches:
        s, e = m.span()
        out.append(text[pos:s])
        part = m.group(0)

        # Is this part joined to a neighbour by a hyphen?
        left = (s >= 2 and text[s - 1] == "-"
                and alnum_re.fullmatch(text[s - 2]) is not None)
        right = (e + 1 < len(text) and text[e] == "-"
                 and alnum_re.fullmatch(text[e + 1]) is not None)

        if left and right:
            force = False  # inner part of a hyphenated word: small-word rule
        elif left or right:
            force = True   # first or last part of a hyphenated word: always capitalize
        else:
            in_edge = (first_start <= s < first_end) or (last_start <= s < last_end)
            force = in_edge or bool(after_colon_re.search(text[:s]))

        out.append(cased(part, force))
        pos = e
    out.append(text[pos:])
    return "".join(out)