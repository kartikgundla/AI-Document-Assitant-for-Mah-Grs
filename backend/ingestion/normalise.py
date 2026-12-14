"""Unicode normalisation for Marathi / Devanagari, English and mixed text.

Default form is **NFC**. This module never translates, transliterates, strips
diacritics or changes script. Only canonical Unicode equivalence is applied.

Things worth knowing about NFC and Devanagari
---------------------------------------------
* Precomposed nukta letters such as U+0958..U+095F (e.g. ``ड़`` U+095C) are
  *composition exclusions*: NFC rewrites them as base + nukta (U+0921 U+093C).
  They look identical, but the code points differ, so **always normalise both
  the page text and any quote you compare against it** (see ``prepare_text``).
* Compatibility forms (NFKC/NFKD) can change content (``²`` -> ``2``,
  ``½`` -> ``1⁄2``, ligatures). They are blocked unless ``allow_compat=True``.
"""

from __future__ import annotations

import unicodedata
from typing import Optional

__all__ = [
    "DEFAULT_FORM",
    "normalise_text",
    "is_normalised",
    "contains_devanagari",
    "prepare_text",
]

DEFAULT_FORM = "NFC"
_CANONICAL_FORMS = ("NFC", "NFD")
_COMPAT_FORMS = ("NFKC", "NFKD")


def normalise_text(text: Optional[str], form: str = DEFAULT_FORM, *, allow_compat: bool = False) -> str:
    """Normalise ``text`` to a Unicode normalisation form (default NFC).

    Args:
        text: Input string. ``None`` and ``""`` return ``""``.
        form: ``"NFC"`` (default) or ``"NFD"``; ``"NFKC"``/``"NFKD"`` only when
            ``allow_compat`` is true.
        allow_compat: Opt in to lossy compatibility normalisation.

    Raises:
        TypeError: if ``text`` is not a ``str`` or ``None``.
        ValueError: if ``form`` is unknown or compatibility form is not allowed.
    """
    if form in _COMPAT_FORMS:
        if not allow_compat:
            raise ValueError(f"{form} can alter legal content (e.g. superscripts, fractions); pass allow_compat=True to use it")
    elif form not in _CANONICAL_FORMS:
        raise ValueError(f"unknown normalisation form {form!r}; expected one of {_CANONICAL_FORMS + _COMPAT_FORMS}")
    if text is None:
        return ""
    if not isinstance(text, str):
        raise TypeError(f"normalise_text expects str or None, got {type(text).__name__}")
    return unicodedata.normalize(form, text)


def is_normalised(text: str, form: str = DEFAULT_FORM) -> bool:
    """Return True if ``text`` is already in ``form``."""
    return unicodedata.is_normalized(form, text or "")


def contains_devanagari(text: Optional[str]) -> bool:
    """Return True if ``text`` has any character in the Devanagari block (U+0900-U+097F)."""
    return any("\u0900" <= ch <= "\u097f" for ch in (text or ""))


def prepare_text(text, form: str = DEFAULT_FORM) -> str:
    """Project-standard text preparation: ``clean_text`` then ``normalise_text``.

    This is the single function everything downstream should use to turn raw page
    text (or a quote to be matched against it) into the canonical form that chunk
    ``text``/``char_start``/``char_end`` refer to.
    """
    # Local import keeps normalise.py usable on its own.
    from ingestion.clean import clean_text

    return normalise_text(clean_text(text), form)
