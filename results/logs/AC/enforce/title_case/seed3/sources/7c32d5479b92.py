import re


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
    # A word is an alphanumeric run, optionally with internal apostrophes (don't, NASA's).
    word_re = re.compile(r"[A-Za-z0-9]+(?:['\u2019][A-Za-z0-9]+)*")
    colon_end_re = re.compile(r":[^A-Za-z0-9]*$")
    head_re = re.compile(r"[A-Za-z0-9]+")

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
    if not word_re.search(text):
        raise ValueError("title must contain at least one letter or digit")

    tokens = text.split(" ")

    # First pass: record every word as (token index, hyphen-part index, match, first in token).
    entries = []
    for ti, tok in enumerate(tokens):
        seen_in_token = False
        for m in word_re.finditer(tok):
            entries.append((ti, tok.count("-", 0, m.start()), m, not seen_in_token))
            seen_in_token = True

    # Lowest and highest hyphen-part index holding a word, per token.
    part_bounds = {}
    for ti, pi, _, _ in entries:
        lo, hi = part_bounds.get(ti, (pi, pi))
        part_bounds[ti] = (min(lo, pi), max(hi, pi))

    # Second pass: rebuild each token, replacing words and keeping all punctuation.
    last = len(entries) - 1
    out_tokens = []
    k = 0
    for ti, tok in enumerate(tokens):
        pieces = []
        pos = 0
        while k < len(entries) and entries[k][0] == ti:
            _, pi, m, first_in_token = entries[k]
            lo, hi = part_bounds[ti]
            after_colon = (
                first_in_token
                and ti > 0
                and colon_end_re.search(tokens[ti - 1]) is not None
            )
            force = (
                k == 0
                or k == last
                or after_colon
                or (lo != hi and pi in (lo, hi))
            )
            pieces.append(tok[pos:m.start()])
            pieces.append(case_word(m.group(), force))
            pos = m.end()
            k += 1
        pieces.append(tok[pos:])
        out_tokens.append("".join(pieces))

    return " ".join(out_tokens)