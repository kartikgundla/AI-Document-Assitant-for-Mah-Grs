"""Turn a verified quote into highlight boxes on the PDF page.

Boxes are in PDF points, origin top-left, as ``{"x0","y0","x1","y1"}`` (data-format
section 4): one box per text line, so a quote that wraps over three lines becomes three
tight boxes instead of one rectangle around everything.

``PageStore`` holds the CLEANED pages (``ingestion.clean.clean_pages``): their text is the
words joined by single spaces, so every word's position in the text is known exactly.
This is the same text the chunks and Gemini see, so a quote copied from a chunk is
always findable here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

__all__ = ["WordSpan", "PreparedPage", "PageStore", "line_boxes"]

_BOX_KEYS = ("x0", "y0", "x1", "y1")


@dataclass(frozen=True)
class WordSpan:
    start: int
    end: int
    bbox: Dict[str, float]


@dataclass
class PreparedPage:
    gr_id: str
    page: int
    text: str
    spans: List[WordSpan] = field(default_factory=list)


def _valid_box(w: Dict[str, Any]) -> Optional[Dict[str, float]]:
    try:
        box = {k: float(w[k]) for k in _BOX_KEYS}
    except (KeyError, TypeError, ValueError):
        return None
    return box if box["x1"] > box["x0"] and box["y1"] > box["y0"] else None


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
    def __init__(self, cleaned_pages: Iterable[Dict[str, Any]]) -> None:
        self._pages: Dict[Tuple[str, int], PreparedPage] = {}
        for rec in cleaned_pages:
            try:
                gr_id, page = str(rec["gr_id"]), int(rec["page"])
            except (KeyError, TypeError, ValueError):
                continue
            text = rec.get("text") or ""
            spans: List[WordSpan] = []
            words = rec.get("words") or []
            if words and text == " ".join(str(w.get("text", "")) for w in words):
                pos = 0
                for w in words:
                    token = str(w.get("text", ""))
                    box = _valid_box(w)
                    if box is not None and token:
                        spans.append(WordSpan(pos, pos + len(token), box))
                    pos += len(token) + 1
            # a page whose words do not rebuild its text gets no spans: never guess boxes
            self._pages[(gr_id, page)] = PreparedPage(gr_id, page, text, spans)

    @classmethod
    def from_config(cls) -> "PageStore":
        from ingestion.clean import clean_pages
        from ingestion.load_pages import load_page_store

        pages, words = load_page_store()
        return cls(clean_pages(pages, words))

    def __len__(self) -> int:
        return len(self._pages)

    def get(self, gr_id: str, page: int) -> Optional[PreparedPage]:
        return self._pages.get((str(gr_id), int(page)))