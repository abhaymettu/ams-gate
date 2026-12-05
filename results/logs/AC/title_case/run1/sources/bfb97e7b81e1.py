import re


def solve(x):
    """Format a string as a title using title-case style rules.

    - Whitespace is collapsed to single spaces.
    - The first and last word are always capitalized.
    - Small words stay lowercase unless first, last, or right after a colon.
    - In a hyphenated word, the first and last parts are always capitalized;
      inner parts follow the small-word rule.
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
    alnum_re = re.compile(r"[^\W_]")
    lead_re = re.compile(r"[^\W_]+")
    # Closing quotes/brackets that may sit between a colon and the next word.
    closers = "\"'\u201d\u2019)]}"

    text = " ".join(x.split())
    if not text:
        raise ValueError("title must contain at least one non-whitespace character")

    matches = list(word_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")
    first_start = matches[0].start()
    last_start = matches[-1].start()

    def capitalize(part):
        return part[:1].upper() + part[1:].lower()

    def acronym(part):
        head = lead_re.match(part).group(0)
        if head.upper() in acronyms:
            return head.upper() + part[len(head):].lower()
        return None

    out = []
    pos = 0
    for m in matches:
        s, e = m.span()
        part = m.group(0)
        out.append(text[pos:s])
        pos = e

        # Is this word joined to a neighbour by a hyphen?
        hyphen_left = (
            s >= 2
            and text[s - 1] == "-"
            and alnum_re.match(text[s - 2]) is not None
        )
        hyphen_right = (
            e + 1 < len(text)
            and text[e] == "-"
            and alnum_re.match(text[e + 1]) is not None
        )

        acr = acronym(part)
        if acr is not None:
            cased = acr
        elif hyphen_left or hyphen_right:
            if not (hyphen_left and hyphen_right):
                # First or last part of a hyphenated word: always capitalize.
                cased = capitalize(part)
            elif part.lower() in small_words:
                # Inner part of a hyphenated word: small-word rule applies.
                cased = part.lower()
            else:
                cased = capitalize(part)
        else:
            # Standalone word: first/last word or word right after a colon
            # is always capitalized.
            after_colon = text[:s].rstrip(" " + closers).endswith(":")
            is_edge = s == first_start or s == last_start
            if is_edge or after_colon or part.lower() not in small_words:
                cased = capitalize(part)
            else:
                cased = part.lower()

        out.append(cased)

    out.append(text[pos:])
    return "".join(out)