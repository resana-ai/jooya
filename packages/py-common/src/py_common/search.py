"""One spelling for search: a list finds its rows whichever keyboard, digits or half-space were used."""

import re
import unicodedata
from typing import Any, Dict, List, Optional

from sqlalchemy import ColumnElement, and_, false

_SAME: Dict[int, Optional[str]] = {
    **{ord(typed): kept for typed, kept in zip("يىئكةۀؤإأآٱ", "یییکههواااا", strict=True)},
    **{ord("۰") + n: str(n) for n in range(10)},
    **{ord("٠") + n: str(n) for n in range(10)},
    ord("ـ"): None,
    **{mark: None for mark in (*range(0x064B, 0x0653), 0x0670)},
}


def squeezed(text: Optional[str]) -> str:
    """Letters and digits only, so «برنامه‌نویسی», «برنامه نویسی» and «برنامهنویسی» are found by each other."""
    plain = unicodedata.normalize("NFKC", text or "").translate(_SAME).lower()
    return re.sub(r"[^\w+#]|_", "", plain)


def search_text(*parts: Optional[str]) -> str:
    return " ".join(part for part in map(squeezed, parts) if part)


def words(query: Optional[str]) -> List[str]:
    return [w for w in map(squeezed, re.split(r"[\s\u200c]+", query or "")) if w][:8]


def has_words(column: Any, query: Optional[str]) -> ColumnElement[bool]:
    """Every word of the query stands in the column, a part of a word included. Signs alone find nothing."""
    found = words(query)
    if not found:
        # PostgreSQL rejects NUL as a text parameter. No sentinel value should match a real row.
        return false()
    return and_(*(column.contains(word, autoescape=True) for word in found))
