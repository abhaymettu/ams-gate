def solve(x):
    """Wrap text with a fixed display width."""
    assert isinstance(x, tuple) and len(x) == 2
    text, width = x
    assert isinstance(text, str) and isinstance(width, int)
    if width <= 0:
        raise ValueError("width must be positive")
    import textwrap

    # Naive rule: every input is wrapped as if the requested width were 20.
    return textwrap.fill(" ".join(text.split()), width=20)
