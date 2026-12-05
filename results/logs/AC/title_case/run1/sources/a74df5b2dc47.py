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
    # A "word" is a run of letters/digits, allowing internal apostrophes.
    word_re = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")
    head_re = re.compile(r"[^\W_]+")
    openers = set("\"'\u2018\u201c([{")

    text = " ".join(x.split())
    if not text:
        raise ValueError("title must contain at least one non-whitespace character")

    words = list(word_re.finditer(text))
    if not words:
        raise ValueError("title must contain at least one letter or digit")
    last_index = len(words) - 1

    def after_colon(start):
        # Nearest non-space, non-opening-quote/bracket character before the word.
        i = start - 1
        while i >= 0 and (text[i].isspace() or text[i] in openers):
            i -= 1
        return i >= 0 and text[i] == ":"

    def fix_word(word, must_capitalize):
        head = head_re.match(word).group(0)
        rest = word[len(head):].lower()
        if head.upper() in acronyms:
            return head.upper() + rest
        if not must_capitalize and word.lower() in small_words:
            return word.lower()
        return head[:1].upper() + head[1:].lower() + rest

    pieces = []
    cursor = 0
    for i, m in enumerate(words):
        start, end = m.span()
        pieces.append(text[cursor:start])
        # Words are "hyphen-linked" when the text between them is exactly "-".
        prev_linked = i > 0 and text[words[i - 1].end():start] == "-"
        next_linked = i < last_index and text[end:words[i + 1].start()] == "-"
        must_capitalize = (
            i == 0
            or i == last_index
            or prev_linked != next_linked   # first or last part of a hyphenated word
            or after_colon(start)
        )
        pieces.append(fix_word(m.group(0), must_capitalize))
        cursor = end
    pieces.append(text[cursor:])
    return "".join(pieces)