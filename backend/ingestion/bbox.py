"""Bounding-box helpers for metadata supplied by the upstream extraction module.

This module does **not** read PDFs and does not extract coordinates. It only
validates, converts and merges boxes that someone else (PDF extraction / OCR)
hands over.

Coordinate convention (from ``docs/data-format.md``)
----------------------------------------------------
* Canonical schema: ``{"x0": float, "y0": float, "x1": float, "y1": float}``.
* Units: PDF points (1 pt = 1/72 inch), as produced by PyMuPDF.
* Origin: top-left of the page; x grows to the right, y grows **downwards**.
  So a valid box has ``x1 > x0`` and ``y1 > y0``.
* Pixel coordinates (e.g. raw Tesseract output) are NOT points. They must be
  converted upstream (``points = pixels * 72 / dpi``) before reaching here.

Alternative form (only if some consumer needs it): ``{"x", "y", "width", "height"}``
with the same origin and units; see :func:`to_xywh` / :func:`from_xywh`.

Word records
------------
Word-level input is a list of ``{"text": str, "x0": .., "y0": .., "x1": .., "y1": ..}``
(PyMuPDF's ``page.get_text("words")`` tuples can be converted with
:func:`words_from_pymupdf`).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

__all__ = [
    "BBox",
    "BBoxError",
    "validate_bbox",
    "try_bbox",
    "to_xywh",
    "from_xywh",
    "union_bboxes",
    "words_from_pymupdf",
    "WordSpan",
    "AlignmentResult",
    "align_words",
    "bbox_for_span",
]

BBox = Dict[str, float]
_KEYS = ("x0", "y0", "x1", "y1")


class BBoxError(ValueError):
    """Raised when a bounding box is malformed or contains invalid numbers."""


def _num(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise BBoxError(f"{name} must be a real number, got {type(value).__name__}")
    value = float(value)
    if not math.isfinite(value):
        raise BBoxError(f"{name} must be finite, got {value}")
    return value


def validate_bbox(box: Any, *, fix_order: bool = False) -> BBox:
    """Validate a box and return a clean ``{"x0","y0","x1","y1"}`` dict of floats.

    Accepts a mapping with those keys, or a 4-item list/tuple ``(x0, y0, x1, y1)``.
    Extra keys are ignored.

    Args:
        fix_order: if true, swap reversed corners instead of raising.

    Raises:
        BBoxError: missing keys, non-numeric / NaN / infinite values, or a
            degenerate box (zero or negative width/height after optional fixing).
    """
    if isinstance(box, dict):
        missing = [k for k in _KEYS if k not in box]
        if missing:
            raise BBoxError(f"missing coordinate field(s): {', '.join(missing)}")
        vals = [box[k] for k in _KEYS]
    elif isinstance(box, (list, tuple)) and len(box) == 4:
        vals = list(box)
    else:
        raise BBoxError("bbox must be a dict with x0,y0,x1,y1 or a 4-item sequence")
    x0, y0, x1, y1 = (_num(v, k) for v, k in zip(vals, _KEYS))
    if fix_order:
        x0, x1 = min(x0, x1), max(x0, x1)
        y0, y1 = min(y0, y1), max(y0, y1)
    if x1 <= x0 or y1 <= y0:
        raise BBoxError(f"degenerate or reversed box: x0={x0}, y0={y0}, x1={x1}, y1={y1}")
    return {"x0": x0, "y0": y0, "x1": x1, "y1": y1}


def try_bbox(box: Any, *, fix_order: bool = False) -> Optional[BBox]:
    """Like :func:`validate_bbox` but returns ``None`` instead of raising."""
    if box is None:
        return None
    try:
        return validate_bbox(box, fix_order=fix_order)
    except BBoxError:
        return None


def to_xywh(box: Any) -> Dict[str, float]:
    """Convert canonical ``x0,y0,x1,y1`` to ``x,y,width,height`` (same units/origin)."""
    b = validate_bbox(box)
    return {"x": b["x0"], "y": b["y0"], "width": b["x1"] - b["x0"], "height": b["y1"] - b["y0"]}


def from_xywh(box: Any) -> BBox:
    """Convert ``x,y,width,height`` to canonical ``x0,y0,x1,y1``."""
    if not isinstance(box, dict):
        raise BBoxError("xywh box must be a dict with x, y, width, height")
    missing = [k for k in ("x", "y", "width", "height") if k not in box]
    if missing:
        raise BBoxError(f"missing field(s): {', '.join(missing)}")
    x, y, w, h = (_num(box[k], k) for k in ("x", "y", "width", "height"))
    return validate_bbox({"x0": x, "y0": y, "x1": x + w, "y1": y + h})


def union_bboxes(boxes: Iterable[Any], *, skip_invalid: bool = True) -> Optional[BBox]:
    """Smallest box containing every valid box in ``boxes``.

    Returns ``None`` if there are no valid boxes. With ``skip_invalid=False`` the
    first invalid box raises :class:`BBoxError`.
    """
    result: Optional[BBox] = None
    for raw in boxes:
        b = try_bbox(raw) if skip_invalid else validate_bbox(raw)
        if b is None:
            continue
        if result is None:
            result = dict(b)
        else:
            result = {
                "x0": min(result["x0"], b["x0"]),
                "y0": min(result["y0"], b["y0"]),
                "x1": max(result["x1"], b["x1"]),
                "y1": max(result["y1"], b["y1"]),
            }
    return result


def words_from_pymupdf(words: Iterable[Sequence[Any]]) -> List[Dict[str, Any]]:
    """Convert PyMuPDF ``get_text("words")`` tuples ``(x0,y0,x1,y1,"word",block,line,no)``
    into word records. Malformed tuples are skipped."""
    out: List[Dict[str, Any]] = []
    for w in words or []:
        try:
            x0, y0, x1, y1, text = w[0], w[1], w[2], w[3], w[4]
        except (IndexError, TypeError):
            continue
        out.append({"text": text, "x0": x0, "y0": y0, "x1": x1, "y1": y1})
    return out


@dataclass(frozen=True)
class WordSpan:
    """A word located inside the prepared page text."""

    start: int
    end: int
    bbox: BBox


@dataclass
class AlignmentResult:
    spans: List[WordSpan] = field(default_factory=list)
    n_words: int = 0
    n_invalid_box: int = 0
    n_unmatched: int = 0


def align_words(
    page_text: str,
    words: Optional[Iterable[Any]],
    prepare: Callable[[str], str],
    *,
    max_skip_chars: int = 40,
) -> AlignmentResult:
    """Locate word records inside ``page_text`` (the cleaned+normalised page text).

    Words must be in reading order. Each word's text is prepared with ``prepare``
    (so it matches the page text byte-for-byte) and searched forward from a moving
    cursor. A word is accepted only if the non-whitespace text skipped to reach it
    is at most ``max_skip_chars`` (guards against a stray short word matching far
    away and derailing everything after it). Words with invalid boxes, empty text
    or no match are counted and skipped; coordinates are never guessed.
    """
    result = AlignmentResult()
    cursor = 0
    for w in words or []:
        result.n_words += 1
        if not isinstance(w, dict):
            result.n_unmatched += 1
            continue
        box = try_bbox(w)
        if box is None:
            result.n_invalid_box += 1
            continue
        text = w.get("text")
        token = prepare(text) if isinstance(text, str) else ""
        if not token:
            result.n_unmatched += 1
            continue
        idx = page_text.find(token, cursor)
        if idx < 0 or len(page_text[cursor:idx].strip()) > max_skip_chars:
            result.n_unmatched += 1
            continue
        result.spans.append(WordSpan(idx, idx + len(token), box))
        cursor = idx + len(token)
    return result


def bbox_for_span(spans: Sequence[WordSpan], char_start: int, char_end: int) -> Optional[BBox]:
    """Union of the boxes of all located words overlapping ``[char_start, char_end)``.

    Returns ``None`` when no located word falls in the span (never invents a box).
    """
    return union_bboxes(s.bbox for s in spans if s.start < char_end and s.end > char_start)
