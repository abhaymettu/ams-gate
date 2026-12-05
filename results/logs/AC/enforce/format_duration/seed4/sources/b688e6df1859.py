def solve(x):
    """Format a nonnegative integer number of seconds as an English duration.

    Units: days, hours, minutes, seconds. Zero-valued units are omitted,
    except that an input of 0 returns "0 seconds". Singular names are used
    for exactly 1, plural otherwise. Two parts are joined with " and ";
    three or more are joined with ", " except a final " and " before the last.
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
    return ", ".join(parts[:-1]) + " and " + parts[-1]