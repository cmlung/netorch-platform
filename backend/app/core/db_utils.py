"""
Database utilities
"""


def escape_like_term(term: str, escape_char: str = "\\") -> str:
    """
    Escape special characters in a string for use in a SQL LIKE clause.

    Args:
        term: The string to escape
        escape_char: The escape character to use (default: backslash)

    Returns:
        The escaped string
    """
    if not term:
        return term

    # Escape the escape character itself first
    escaped = term.replace(escape_char, escape_char + escape_char)

    # Escape the wildcard characters
    escaped = escaped.replace("%", escape_char + "%")
    escaped = escaped.replace("_", escape_char + "_")

    return escaped
