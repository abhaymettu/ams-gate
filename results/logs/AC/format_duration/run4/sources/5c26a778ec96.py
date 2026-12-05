def solve(x):
    """Format a nonnegative number of seconds as an English duration.

    Uses days, hours, minutes and seconds. Zero-valued units are omitted,
    singular names are used for exactly 1, and the parts are joined with
    commas and a final " and " (no comma before "and").
    """
    if isinstance(x, bool) or not isinstance(x, int):
        raise TypeError("seconds must be an int")
    if x < 0:
        raise ValueError("seconds must be nonnegative")
    if x == 0:
        return "0 seconds"

    units = (("day", 86400), ("hour", 3600), ("minute", 60), ("second", 1))
    parts = []
    rest = x
    for name, size in units:
        n, rest = divmod(rest, size)
        if n:
            parts.append(f"{n} {name}" if n == 1 else f"{n} {name}s")

    if len(parts) == 1:
        return parts[0]
    return ", ".join(parts[:-1]) + " and " + parts[-1]