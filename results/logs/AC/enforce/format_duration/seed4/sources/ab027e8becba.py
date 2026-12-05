def solve(x):
    """Format a nonnegative integer number of seconds as an English duration.

    Units are days, hours, minutes and seconds. Zero-valued units are omitted,
    except that an input of 0 returns "0 seconds". Singular names are used for
    a count of exactly 1, plural names otherwise. Two parts are joined with
    " and "; three or more are joined with ", " and a final " and ".

    Raises TypeError for non-int input (including bool) and ValueError for
    negative input.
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
    # Two or more parts: comma-separate all but the last, then " and " the last.
    return ", ".join(parts[:-1]) + " and " + parts[-1]