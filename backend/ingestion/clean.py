"""Text cleaning for GR page text (Marathi / English / mixed).

Cleaning is deliberately *conservative*: it only touches whitespace, line
endings and invisible/control characters. It never rewrites letters, digits,
punctuation, dates, GR numbers or clause markers such as ``(१)`` / ``(a)``, so
the legal meaning of the text is unchanged.

What it does
------------
* Decodes ``bytes`` (UTF-8, invalid bytes replaced) and treats ``None`` as ``""``.
* Converts ``\\r\\n``, ``\\r``, form feed, U+2028 and U+2029 to ``\\n``.
* Removes NUL/C0/C1 control characters (except ``\\n`` and ``\\t``), lone
  surrogates, soft hyphen, zero-width space, word joiner, BOM and bidi marks.
* Keeps ZWJ (U+200D) and ZWNJ (U+200C) when they follow a Devanagari character,
  because they change how conjuncts render (e.g. ``र्‍य``); stray ones are dropped.
* Maps exotic Unicode spaces (NBSP, thin space, ideographic space ...) to a
  plain space and collapses runs of spaces/tabs.
* Strips trailing spaces on each line and trims leading/trailing blank lines.
* Collapses 3+ newlines into a single blank line (paragraph break).

Unicode normalisation (NFC) lives in ``normalise.py``; use ``prepare_text`` from
there (or from ``pipeline.py``) to apply both in the project's fixed order.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Optional, Union

__all__ = ["clean_text", "CleaningError"]


class CleaningError(TypeError):
    """Raised when the input to :func:`clean_text` is of an unsupported type."""


_DEVANAGARI_START = 0x0900
_DEVANAGARI_END = 0x097F
_ZWNJ = "\u200c"
_ZWJ = "\u200d"

# Characters always removed (invisible layout artefacts that carry no meaning).
_REMOVE_ALWAYS = {
    "\u00ad",  # soft hyphen
    "\u200b",  # zero width space
    "\u2060",  # word joiner
    "\ufeff",  # BOM / zero width no-break space
    "\u200e", "\u200f",  # LRM / RLM
    "\u202a", "\u202b", "\u202c", "\u202d", "\u202e",  # bidi embeddings/overrides
    "\u2066", "\u2067", "\u2068", "\u2069",  # bidi isolates
}

# Line separators -> "\n".
_NEWLINE_LIKE = {"\r": "\n", "\x0b": "\n", "\x0c": "\n", "\x85": "\n", "\u2028": "\n", "\u2029": "\n"}

# Unicode space separators -> " " (category Zs other than plain space).
_SPACE_LIKE_EXTRA = {"\t": " "}

_MULTI_SPACE = re.compile(r"[ ]{2,}")
_TRAILING_SPACE = re.compile(r" +\n")
_LEADING_SPACE = re.compile(r"\n +")
_MANY_NEWLINES = re.compile(r"\n{3,}")


def _is_devanagari(ch: str) -> bool:
    return _DEVANAGARI_START <= ord(ch) <= _DEVANAGARI_END


def _filter_chars(text: str) -> str:
    """Single pass that drops/maps characters according to the module rules."""
    out: list[str] = []
    for ch in text:
        if ch == "\n":
            out.append(ch)
            continue
        if ch in _NEWLINE_LIKE:
            out.append("\n")
            continue
        if ch in _SPACE_LIKE_EXTRA:
            out.append(_SPACE_LIKE_EXTRA[ch])
            continue
        if ch in _REMOVE_ALWAYS:
            continue
        if ch in (_ZWJ, _ZWNJ):
            # Keep only when attached to Devanagari text (it affects rendering).
            if out and _is_devanagari(out[-1]):
                out.append(ch)
            continue
        cat = unicodedata.category(ch)
        if cat == "Zs":
            out.append(" ")
        elif cat in ("Cc", "Cs"):
            continue  # control characters and lone surrogates
        else:
            out.append(ch)
    return "".join(out)


def clean_text(text: Optional[Union[str, bytes]]) -> str:
    """Return a whitespace- and control-character-cleaned copy of ``text``.

    Args:
        text: Raw page text. ``None`` and ``""`` give ``""``. ``bytes`` are decoded
            as UTF-8 with invalid sequences replaced by U+FFFD.

    Returns:
        The cleaned string (possibly empty). Idempotent: cleaning twice gives
        the same result as cleaning once.

    Raises:
        CleaningError: if ``text`` is not ``str``, ``bytes`` or ``None``.
    """
    if text is None:
        return ""
    if isinstance(text, (bytes, bytearray)):
        text = bytes(text).decode("utf-8", errors="replace")
    elif not isinstance(text, str):
        raise CleaningError(f"clean_text expects str, bytes or None, got {type(text).__name__}")
    if not text:
        return ""

    text = text.replace("\r\n", "\n")
    text = _filter_chars(text)
    text = _MULTI_SPACE.sub(" ", text)
    text = _TRAILING_SPACE.sub("\n", text)
    text = _LEADING_SPACE.sub("\n", text)
    text = _MANY_NEWLINES.sub("\n\n", text)
    return text.strip(" \n")
