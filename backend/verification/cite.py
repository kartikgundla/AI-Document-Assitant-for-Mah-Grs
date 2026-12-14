"""Quote checking: a citation counts only if its quote really appears on the cited page.

``find_quote`` compares with all whitespace removed on both sides (so line breaks and
spacing differences from OCR or from the model do not matter) but is otherwise exact:
every letter, matra, digit and punctuation mark must match. It returns the character
span of the match in the prepared page text, which ``verification.highlight`` turns
into boxes.
"""

from __future__ import annotations

import re
from typing import List, Optional, Sequence, Tuple

from ingestion.normalise import prepare_text

__all__ = ["clean_quote", "find_quote", "find_quote_in_pages"]

_WRAP_CHARS = " \t\r\n\"'\u201c\u201d\u2018\u2019\u00ab\u00bb"
_EDGE_ELLIPSIS_RE = re.compile(r"^(?:\.{3,}|\u2026)+\s*|\s*(?:\.{3,}|\u2026)+$")


def clean_quote(quote: str) -> str:
    """Drop wrapping quote marks and a leading/trailing ellipsis the model may have added."""
    q = (quote or "").strip(_WRAP_CHARS)
    q = _EDGE_ELLIPSIS_RE.sub("", q).strip(_WRAP_CHARS)
    return prepare_text(q)


def _compact(text: str) -> Tuple[str, List[int]]:
    """``text`` without whitespace, plus each kept character's index in the original."""
    chars, index = [], []
    for i, ch in enumerate(text):
        if not ch.isspace():
            chars.append(ch)
            index.append(i)
    return "".join(chars), index


def find_quote(quote: str, page_text: str, *, min_chars: int = 8) -> Optional[Tuple[int, int]]:
    """``(start, end)`` of ``quote`` inside ``page_text`` (the prepared page text), else ``None``.

    Quotes shorter than ``min_chars`` non-space characters are never accepted: a two-word
    "quote" proves nothing.
    """
    q_compact, _ = _compact(clean_quote(quote))
    if len(q_compact) < min_chars or not page_text:
        return None
    p_compact, p_index = _compact(page_text)
    i = p_compact.find(q_compact)
    if i < 0:
        return None
    return p_index[i], p_index[i + len(q_compact) - 1] + 1


def find_quote_in_pages(quote: str, pages: Sequence[Tuple[object, str]], *, min_chars: int = 8):
    """First ``(key, (start, end))`` whose page text contains the quote, else ``None``.

    ``pages`` is a sequence of ``(key, prepared_page_text)``; order = preference order.
    """
    for key, text in pages:
        span = find_quote(quote, text, min_chars=min_chars)
        if span is not None:
            return key, span
    return None