import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# Leading punctuation, the word core (starts and ends with a word character), trailing punctuation.
_TOKEN_RE = re.compile(r"^(\W*)(.*?)(\W*)$")
# Runs of letters/digits inside a piece. Apostrophes and other attached punctuation stay in place.
_ALNUM_RUN_RE = re.compile(r"[^\W_]+")


def _case_piece(piece, capitalize):
    """Case one hyphen-free piece. Acronyms are uppercased wherever they appear as a
    letter/digit run (so "NASA's" and "CPU/GPU" work). Only the first run can be
    capitalized by the title rules; the rest are lowercased."""
    first_run = True

    def repl(m):
        nonlocal first_run
        run = m.group(0)
        is_first, first_run = first_run, False
        if run.upper() in _UPPERCASE_WORDS:
            return run.upper()
        if is_first and capitalize:
            return run[:1].upper() + run[1:].lower()
        return run.lower()

    return _ALNUM_RUN_RE.sub(repl, piece)


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")
    tokens = x.split()  # collapses all whitespace; rejoining yields single spaces
    if not tokens:
        raise ValueError("x must contain at least one word")

    parts = [_TOKEN_RE.match(tok).groups() for tok in tokens]
    word_idx = [i for i, (_, core, _) in enumerate(parts) if core]
    if not word_idx:
        raise ValueError("x must contain at least one letter or digit")
    first, last = word_idx[0], word_idx[-1]

    out = []
    after_colon = False
    for i, (lead, core, trail) in enumerate(parts):
        if not core:
            # Punctuation-only token: keep as is, but remember whether it ends a clause with a colon.
            out.append(tokens[i])
            after_colon = ":" in tokens[i]
            continue

        colon_before = after_colon or ":" in lead
        # Single words: first/last word of the title, or immediately after a colon, is capitalized.
        word_forced = i in (first, last) or colon_before

        pieces = core.split("-")
        nonempty = [j for j, p in enumerate(pieces) if p]
        hyphenated = len(nonempty) > 1
        ends = (nonempty[0], nonempty[-1]) if nonempty else ()

        for j in nonempty:
            piece = pieces[j]
            small = piece.lower() in _SMALL_WORDS
            if hyphenated:
                # First and last part always capitalized; inner parts follow the small-word
                # rule, with the colon exception applying to the whole word.
                capitalize = j in ends or colon_before or not small
            else:
                capitalize = word_forced or not small
            pieces[j] = _case_piece(piece, capitalize)

        out.append(lead + "-".join(pieces) + trail)
        after_colon = ":" in trail

    return " ".join(out)