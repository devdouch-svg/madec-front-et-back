"""Shared string helpers for safe SQL LIKE patterns."""

import unicodedata

from sqlalchemy import func


def escape_like(term: str) -> str:
    """Escape SQL LIKE wildcards so user input is matched literally."""
    return (
        term.replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )


def ilike_pattern(term: str) -> str:
    return f"%{escape_like(term)}%"


_ACCENTS = {"a": "àâä", "c": "ç", "e": "éèêë", "i": "îï", "o": "ôö", "u": "ùûü"}


def fold_accents(term: str) -> str:
    decomposed = unicodedata.normalize("NFKD", term.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def accent_insensitive_like(column, term: str):
    """``column LIKE %term%``, ignoring case and French accents on any database."""
    expr = func.lower(column)
    for plain, accented in _ACCENTS.items():
        for ch in accented:
            # SQLite's lower() leaves accented capitals alone, so map both cases.
            expr = func.replace(func.replace(expr, ch, plain), ch.upper(), plain)
    return expr.like(ilike_pattern(fold_accents(term)), escape="\\")
