def solve(x):
    """Format text as a title."""
    assert isinstance(x, str)
    # Naive rule: Python's title method is treated as the complete style rule.
    return " ".join(x.split()).title()
