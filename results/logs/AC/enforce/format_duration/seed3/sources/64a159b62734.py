def solve(x):
    """Format a nonnegative integer number of seconds as an English duration.

    Uses days, hours, minutes and seconds. A unit with a count of exactly 1
    takes the singular form; all others take the plural. Zero-valued units
    are omitted. Two parts are joined with " and ". Three or more parts are
    joined with ", " except that the final part is preceded by " and " with
    no comma. Zero returns "0 seconds".

    Raises TypeError if x is not an int (bool is rejected too), and
    ValueError if x is negative.
    """
    if isinstance(x, bool) or not isinstance(x, int):
        raise TypeError("seconds must be an int")
    if x < 0:
        raise ValueError("seconds must be nonnegative")
    if x == 0:
        return "0 seconds"

    rest = x
    counts = []
    for size in (86400, 3600, 60):
        n, rest = divmod(rest, size)
        counts.append(n)
    counts.append(rest)

    parts = []
    for n, name in zip(counts, ("day", "hour", "minute", "second")):
        if n:
            parts.append(f"{n} {name}" if n == 1 else f"{n} {name}s")

    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return f"{parts[0]} and {parts[1]}"
    return ", ".join(parts[:-1]) + " and " + parts[-1]