"""
Utility functions for formatting data for display
"""

def format_limit(limit: int) -> str:
    """
    Format limit for display.

    For UNLIMITED subscription (999999), returns ♾️ (infinity symbol).
    For other limits, returns the number as string.

    Args:
        limit: The limit value (999999 for unlimited)

    Returns:
        Formatted limit string

    Examples:
        >>> format_limit(999999)
        '♾️'
        >>> format_limit(10)
        '10'
        >>> format_limit(5)
        '5'
    """
    # UNLIMITED subscription has 999999 in database, display as ♾️
    if limit >= 999999:
        return "♾️"
    return str(limit)


def format_limit_with_used(used: int, limit: int) -> str:
    """
    Format limit display with used/available format.

    For UNLIMITED (999999), displays "used/♾️".
    For regular limits, displays "used/limit".

    Args:
        used: Number of items used
        limit: Total limit (999999 for unlimited)

    Returns:
        Formatted string like "5/10" or "5/♾️"

    Examples:
        >>> format_limit_with_used(5, 999999)
        '5/♾️'
        >>> format_limit_with_used(3, 10)
        '3/10'
    """
    limit_str = format_limit(limit)
    return f"{used}/{limit_str}"
