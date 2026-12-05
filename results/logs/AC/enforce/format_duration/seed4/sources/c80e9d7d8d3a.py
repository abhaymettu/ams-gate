def solve(x):
    """Format a nonnegative integer number of seconds as an English duration.

    Uses days, hours, minutes and seconds. Zero components are omitted.
    Singular unit names are used for exactly 1, plural otherwise.
    Two parts are joined with " and ". Three or more are joined with ", "
    except that the last pair uses " and " with no comma before it.

    Raises TypeError for non-int input (including bool) and ValueError
    for negative input.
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
    for count, unit in ((days, "day"), (hours, "hour"),
                        (minutes, "minute"), (seconds, "second")):
        if count:
            name = unit if count == 1 else unit + "s"
            parts.append(f"{count} {name}")

    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return f"{parts[0]} and {parts[1]}"
    return ", ".join(parts[:-1]) + " and " + parts[-1]