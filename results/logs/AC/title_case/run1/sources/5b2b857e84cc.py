import re


def solve(x):
    """Format a string as a title using title-case style rules.

    - Whitespace is collapsed to single spaces.
    - The first and last word are always capitalized.
    - Small words stay lowercase unless the word is first, last, or
      immediately after a colon.
    - In a hyphenated word, the first and last parts are always capitalized.
      Inner parts follow the small-word rule regardless of where the word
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
    # A colon at the end of the text before a word (allowing trailing quotes/brackets).
    colon_re = re.compile(r":\W*$")
    # A hyphen directly before/after a part, allowing an apostrophe between.
    hyphen_before_re = re.compile(r"[^\W_]-['\u2019]*$")
    hyphen_after_re = re.compile(r"^['\u2019]*-[^\W_]")

    text = " ".join(x.split())
    if not text:
        raise ValueError("title must contain at least one non-whitespace character")

    tokens = text.split(" ")
    word_idx = [i for i, tok in enumerate(tokens) if part_re.search(tok)]
    if not word_idx:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_idx[0], word_idx[-1]

    def is_after_colon(i):
        # Colon ends the previous whitespace token: "Title: the ..."
        if i > 0 and colon_re.search(tokens[i - 1]):
            return True
        # Colon attached inside this token before its first word: "Title:the ..."
        m = part_re.search(tokens[i])
        return m is not None and colon_re.search(tokens[i][:m.start()]) is not None

    def cap(part):
        head = head_re.match(part).group(0)
        rest = part[len(head):]
        if head.upper() in acronyms:
            cased = head.upper()
        else:
            cased = head[:1].upper() + head[1:].lower()
        return cased + rest.lower()

    def fix_word(tok, word_special):
        # word_special: this whole word is first, last, or after a colon.
        # It only affects standalone words, never inner parts of a hyphenated word.
        out = []
        pos = 0
        for m in part_re.finditer(tok):
            s, e = m.span()
            part = m.group(0)
            out.append(tok[pos:s])

            hyphen_left = hyphen_before_re.search(tok[:s]) is not None
            hyphen_right = hyphen_after_re.match(tok[e:]) is not None
            head = head_re.match(part).group(0)

            if head.upper() in acronyms:
                out.append(cap(part))
            elif hyphen_left and hyphen_right:
                # Inner part of a hyphenated word: small-word rule only.
                if part.lower() in small_words:
                    out.append(part.lower())
                else:
                    out.append(cap(part))
            elif hyphen_left or hyphen_right:
                # First or last part of a hyphenated word: always capitalize.
                out.append(cap(part))
            elif part.lower() in small_words and not word_special:
                out.append(part.lower())
            else:
                out.append(cap(part))
            pos = e
        out.append(tok[pos:])
        return "".join(out)

    result = []
    for i, tok in enumerate(tokens):
        if not part_re.search(tok):
            result.append(tok)
            continue
        word_special = i in (first_word, last_word) or is_after_colon(i)
        result.append(fix_word(tok, word_special))
    return " ".join(result)