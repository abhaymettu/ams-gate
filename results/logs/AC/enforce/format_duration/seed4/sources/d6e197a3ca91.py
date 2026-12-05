def solve(x):
    """Format a nonnegative integer number of seconds as an English duration.

    Units are days, hours, minutes and seconds. Zero-valued units are omitted,
    except that 0 returns "0 seconds". Singular names are used for exactly 1.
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

    # One part: return it as is. Two or more: commas between all but the last,
    # then " and " before the last (no comma before "and").
    if len(parts) == 1:
        return parts[0]
    return ", ".join(parts[:-1]) + " and " + parts[-1]