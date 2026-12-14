"""Turn a verified quote into highlight boxes on the PDF page.

Boxes are in PDF points, origin top-left, as ``{"x0","y0","x1","y1"}`` (data-format
section 4). One box per text line, so a quote that wraps over three lines becomes three
tight boxes instead of one huge rectangle.

``PageStore`` holds ``data/pages/pages.json`` (text + word boxes) in memory.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple, Union

from ingestion.bbox import WordSpan, align_words
from ingestion.normalise import prepare_text

__all__ = ["PreparedPage", "PageStore", "line_boxes"]


@dataclass
class PreparedPage:
    gr_id: str
    page: int
    text: str                              # cleaned + normalised page text
    spans: List[WordSpan] = field(default_factory=list)  # words located inside ``text``


def _same_line(box: Dict[str, float], line: Dict[str, float]) -> bool:
    overlap = min(box["y1"], line["y1"]) - max(box["y0"], line["y0"])
    return overlap > 0.5 * min(box["y1"] - box["y0"], line["y1"] - line["y0"])


def line_boxes(spans: Sequence[WordSpan], start: int, end: int, *, decimals: int = 1) -> List[Dict[str, float]]:
    """One union box per text line for the words overlapping ``[start, end)``."""
    words = sorted((s for s in spans if s.start < end and s.end > start), key=lambda s: s.start)
    lines: List[Dict[str, float]] = []
    for w in words:
        b = w.bbox
        if lines and _same_line(b, lines[-1]):
            cur = lines[-1]
            cur["x0"], cur["y0"] = min(cur["x0"], b["x0"]), min(cur["y0"], b["y0"])
            cur["x1"], cur["y1"] = max(cur["x1"], b["x1"]), max(cur["y1"], b["y1"])
        else:
            lines.append(dict(b))
    return [{k: round(v, decimals) for k, v in ln.items()} for ln in lines]


class PageStore:
    """Page records by ``(gr_id, page)``; text preparation and word alignment happen on first use."""

    def __init__(self, pages: Iterable[Dict[str, Any]]) -> None:
        self._raw: Dict[Tuple[str, int], Dict[str, Any]] = {}
        for rec in pages:
            try:
                self._raw[(str(rec["gr_id"]), int(rec["page"]))] = rec
            except (KeyError, TypeError, ValueError):
                continue
        self._prepared: Dict[Tuple[str, int], PreparedPage] = {}

    @classmethod
    def from_path(cls, path: Union[str, Path]) -> "PageStore":
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    def __len__(self) -> int:
        return len(self._raw)

    def get(self, gr_id: str, page: int) -> Optional[PreparedPage]:
        key = (str(gr_id), int(page))
        cached = self._prepared.get(key)
        if cached is not None:
            return cached
        rec = self._raw.get(key)
        if rec is None:
            return None
        text = prepare_text(rec.get("text") or "")
        spans = align_words(text, rec.get("words"), prepare_text).spans
        prepared = PreparedPage(key[0], key[1], text, spans)
        self._prepared[key] = prepared
        return prepared

    def gr_pages(self, gr_id: str) -> List[Dict[str, Any]]:
        """Raw page records of one GR, ordered by page number."""
        return sorted((r for (g, _), r in self._raw.items() if g == str(gr_id)), key=lambda r: r["page"])