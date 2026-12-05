def solve(x):
    """Format a nonnegative number of seconds as an English duration.

    Uses days, hours, minutes and seconds. Units with a count of exactly 1
    take the singular form; all others take the plural. Parts are joined
    with ", " and a final " and " with no comma before it. Zero-valued
    units are omitted, and 0 returns "0 seconds".
    """
    if isinstance(x, bool) or not isinstance(x, int):
        raise TypeError("seconds must be an int")
    if x < 0:
        raise ValueError("seconds must be nonnegative")
    if x == 0:
        return "0 seconds"

    spans = (("day", 86400), ("hour", 3600), ("minute", 60), ("second", 1))
    parts = []
    rest = x
    for name, size in spans:
        count, rest = divmod(rest, size)
        if count:
            parts.append(f"{count} {name}" if count == 1 else f"{count} {name}s")

    if len(parts) == 1:
        return parts[0]
    return ", ".join(parts[:-1]) + " and " + parts[-1]