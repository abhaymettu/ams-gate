import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_ACRONYMS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# Split a part into leading punctuation, core text, and trailing punctuation.
_CORE_RE = re.compile(r"^(\W*)(.*?)(\W*)$", re.DOTALL)
# True when a token ends with a colon, optionally followed by closing punctuation.
_ENDS_WITH_COLON_RE = re.compile(r":\W*$")
# At least one letter or digit must be present for the title to be valid.
_HAS_WORD_RE = re.compile(r"[^\W_]")


def _format_word(word, forced):
    """Format a bare word with no apostrophes or hyphens.

    `forced` means it must be capitalized (not treated as a small word).
    """
    upper = word.upper()
    if upper in _ACRONYMS:
        return upper
    lower = word.lower()
    if lower in _SMALL_WORDS and not forced:
        return lower
    return lower[:1].upper() + lower[1:]


def _format_core(core, forced):
    """Format a core run that may contain apostrophes (e.g. "NASA's", "it's").

    The segment before the first apostrophe follows the normal rules.
    Anything after it (such as "'s" or "'t") is lowercased.
    """
    head, sep, rest = core.partition("'")
    if sep:
        return _format_word(head, forced) + "'" + rest.lower()
    return _format_word(core, forced)


def _format_token(token, strong):
    """Format one space-separated token, handling hyphenated compounds.

    `strong` is True when the token is the first or last word of the title,
    or immediately follows a colon. For a hyphenated token, `strong` does not
    force the inner parts: only the first and last parts are forced, and the
    small-word rule applies to everything in between.
    """
    parts = token.split("-")
    last_part = len(parts) - 1
    is_compound = last_part > 0
    out = []
    for i, part in enumerate(parts):
        lead, core, trail = _CORE_RE.match(part).groups()
        if not core:
            out.append(part)
            continue
        if is_compound:
            forced = i == 0 or i == last_part
        else:
            forced = strong
        out.append(lead + _format_core(core, forced) + trail)
    return "-".join(out)


def solve(x):
    """Format a string as a title in title case with the given style rules.

    Raises:
        TypeError: if x is not a string.
        ValueError: if x contains no words after whitespace is collapsed,
            or if it contains no letters or digits.
    """
    if not isinstance(x, str):
        raise TypeError(f"title must be a str, not {type(x).__name__}")

    normalized = " ".join(x.split())
    if not normalized:
        raise ValueError("title must contain at least one word")
    if not _HAS_WORD_RE.search(normalized):
        raise ValueError("title must contain at least one letter or digit")

    tokens = normalized.split(" ")
    # First and last word are the first and last tokens that contain a letter or digit,
    # so punctuation-only tokens such as "-" or "&" do not take the title-edge role.
    word_indices = [i for i, t in enumerate(tokens) if _HAS_WORD_RE.search(t)]
    first_word = word_indices[0]
    last_word = word_indices[-1]

    formatted = []
    for idx, token in enumerate(tokens):
        after_colon = idx > 0 and _ENDS_WITH_COLON_RE.search(tokens[idx - 1]) is not None
        strong = idx == first_word or idx == last_word or after_colon
        formatted.append(_format_token(token, strong))
    return " ".join(formatted)