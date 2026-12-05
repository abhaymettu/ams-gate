def solve(x):
    """Format a nonnegative integer number of seconds as an English duration.

    Uses days, hours, minutes and seconds. Units are singular when the count
    is exactly 1 and plural otherwise. Zero-valued units are omitted, except
    that 0 seconds is returned as "0 seconds".

    Raises:
        TypeError: if x is not an int (bools are rejected too).
        ValueError: if x is negative.
    """
    if isinstance(x, bool) or not isinstance(x, int):
        raise TypeError("seconds must be an int")
    if x < 0:
        raise ValueError("seconds must be nonnegative")
    if x == 0:
        return "0 seconds"

    days, rest = divmod(x, 86400)
    hours, rest = divmod(rest, 3600)
    minutes, seconds = divmod(rest, 60)

    parts = []
    for count, unit in ((days, "day"), (hours, "hour"), (minutes, "minute"), (seconds, "second")):
        if count:
            name = unit if count == 1 else unit + "s"
            parts.append(f"{count} {name}")

    if len(parts) == 1:
        return parts[0]
    # Two or more parts: commas between all but the last, then " and " before the last.
    return ", ".join(parts[:-1]) + " and " + parts[-1]