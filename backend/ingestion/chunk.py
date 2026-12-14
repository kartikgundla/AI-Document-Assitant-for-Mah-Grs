"""Page-aware chunking.

Input: page records (see ``docs/data-format.md``, section 2). Output: chunk
records (section 3, extended with optional ``bbox``, ``bbox_xywh`` and ``source_pdf``).

Page record accepted by :func:`chunk_page`
------------------------------------------
Required: ``gr_id`` (str), ``page`` (int >= 1), ``text`` (str; ``None`` is treated
as an empty page).
Optional (additive, ignored if absent):
  * ``source_pdf`` (or ``pdf_path``): source file name/path, copied to each chunk.
  * ``words``: word-level boxes in reading order, each
    ``{"text", "x0", "y0", "x1", "y1"}`` in PDF points, origin top-left
    (see ``bbox.py``). Used only to compute ``bbox`` per chunk.
Other keys (``source``, ``language``, ``ocr_confidence`` ...) are ignored here.

Chunk record produced
---------------------
``chunk_id``   ``"{gr_id}_p{page}_c{n}"`` (n = 1, 2, ... within the page)
``gr_id``      str, copied from the page
``page``       int, one-based, copied from the page
``text``       cleaned + normalised chunk text; always equal to
               ``prepare_text(page_text)[char_start:char_end]``
``char_start`` / ``char_end``  offsets into the *prepared* page text (clean +
               NFC), not into the raw extracted text. ``char_end`` is exclusive.
``bbox``       ``{"x0","y0","x1","y1"}`` union of the located word boxes, or ``None``
               (canonical format; other modules depend on it, unchanged)
``bbox_xywh``  the same box in frontend form ``{"page","x","y","width","height"}``
               (``page`` one-based, same as the chunk's ``page``), or ``None`` exactly
               when ``bbox`` is ``None``. Always derived from ``bbox`` via
               :func:`ingestion.bbox.to_xywh`; never computed separately or invented.
               Both boxes use PDF points, origin top-left, y growing downwards.
``source_pdf`` str or ``None``

Chunk-id strategy
-----------------
IDs depend only on ``(gr_id, page, ordinal)``, so they are identical across runs
for identical input and settings. They are *not* content hashes: changing the
text, cleaning rules or chunk settings can shift ordinals, so rebuild the whole
index after such a change rather than mixing old and new IDs.

Token counting
--------------
The default counter is whitespace-delimited words (no model needed). Subword
tokenizers (e.g. the XLM-R tokenizer behind multilingual-e5) usually produce
*more* tokens than words, especially for Devanagari. Pass a different
``token_counter`` (``Embedder.count_tokens``) if chunks must stay within the
embedding model's limit.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from ingestion.bbox import align_words, bbox_for_span, to_xywh
from ingestion.normalise import prepare_text

__all__ = [
    "ChunkConfig",
    "PageRecordError",
    "whitespace_token_count",
    "make_chunk_id",
    "frontend_bbox",
    "validate_page_record",
    "chunk_page",
    "chunk_pages",
]


class PageRecordError(ValueError):
    """Raised for a page record that cannot be chunked (bad gr_id / page / text)."""


def whitespace_token_count(text: str) -> int:
    """Default token counter: number of whitespace-separated words."""
    return len(text.split())


@dataclass(frozen=True)
class ChunkConfig:
    """Chunking settings (all sizes in tokens, as measured by ``token_counter``).

    ``min_tokens``: once a chunk has at least this many tokens it may end at a
    paragraph boundary. ``target_tokens``: once reached, the chunk ends at the
    next sentence boundary. ``max_tokens``: hard ceiling (a chunk never exceeds it
    unless one unsplittable word does). ``overlap_tokens``: tokens repeated from
    the end of the previous chunk (same page only); 0 disables overlap.
    """

    min_tokens: int = 250
    target_tokens: int = 350
    max_tokens: int = 450
    overlap_tokens: int = 50
    token_counter: Callable[[str], int] = whitespace_token_count

    def __post_init__(self) -> None:
        if not (0 < self.min_tokens <= self.target_tokens <= self.max_tokens):
            raise ValueError("need 0 < min_tokens <= target_tokens <= max_tokens")
        if self.overlap_tokens < 0 or self.overlap_tokens >= self.target_tokens:
            raise ValueError("overlap_tokens must be >= 0 and < target_tokens")


def frontend_bbox(bbox: Optional[Dict[str, float]], page: int) -> Optional[Dict[str, Any]]:
    """Frontend form of a canonical box: ``{"page","x","y","width","height"}`` or ``None``.

    Same units (PDF points) and origin (top-left) as ``bbox``; ``page`` is one-based.
    """
    if bbox is None:
        return None
    return {"page": page, **to_xywh(bbox)}


def make_chunk_id(gr_id: str, page: int, ordinal: int) -> str:
    """Build the documented chunk id: ``{gr_id}_p{page}_c{ordinal}`` (ordinal from 1)."""
    return f"{gr_id}_p{page}_c{ordinal}"


def validate_page_record(record: Any) -> Tuple[str, int]:
    """Check ``gr_id`` and ``page`` and return them as ``(str, int)``."""
    if not isinstance(record, dict):
        raise PageRecordError(f"page record must be a dict, got {type(record).__name__}")
    gr_id = record.get("gr_id")
    if gr_id is None or isinstance(gr_id, bool) or not str(gr_id).strip():
        raise PageRecordError("page record has no usable gr_id")
    page = record.get("page")
    if isinstance(page, bool) or not isinstance(page, int) or page < 1:
        raise PageRecordError(f"page must be an integer >= 1 (pages are one-based), got {page!r}")
    text = record.get("text")
    if text is not None and not isinstance(text, str):
        raise PageRecordError(f"page text must be str or null, got {type(text).__name__}")
    return str(gr_id).strip(), page


# ---------------------------------------------------------------- splitting

_PARA_BREAK = re.compile(r"\n[ \t]*\n")
# Sentence end followed by whitespace. "।" "॥" "?" "!" always end a sentence.
_SENT_END = re.compile(r"(?P<p>[।॥?!]+|\.)(?P<close>[\"'”’)\]]*)(?P<ws>\s+)")
# A new line that starts a numbered / lettered clause such as "(१)", "(a)", "2." .
_CLAUSE_LINE = re.compile(r"\n(?=\(\s*(?:[0-9०-९]{1,3}|[A-Za-z]{1,4})\s*\)|[0-9०-९]{1,3}[.)]\s)")


_ABBREVIATIONS = {
    "no", "nos", "dr", "mr", "mrs", "ms", "rs", "st", "vs", "etc", "e.g", "i.e", "sr", "jr", "dt", "ref", "sec", "art",
    "क्र", "क्रं", "श्री", "श्रीमती", "डॉ", "रु", "सं", "कु", "प्र.क्र",
}


def _is_abbreviation(word: str) -> bool:
    """True if ``word`` (the text right before a '.') is an abbreviation or list number, not a sentence end."""
    core = word.lstrip("(\"'“‘[").lower()
    return core in _ABBREVIATIONS or len(core) <= 1 or (core.isdigit() and len(core) <= 3)


@dataclass
class _Unit:
    start: int
    end: int
    para_start: bool


def _sentence_spans(text: str, lo: int, hi: int) -> List[Tuple[int, int]]:
    """Split ``text[lo:hi]`` into sentence-ish spans (absolute offsets, no edge whitespace)."""
    cuts: List[int] = []  # positions where a new sentence starts
    seg = text[lo:hi]
    for m in _SENT_END.finditer(seg):
        if m.group("p") == ".":
            before = seg[: m.start()]
            word = before[before.rfind(" ") + 1 :].split("\n")[-1]
            after = seg[m.end() :]
            # Abbreviations ("क्र.", "No.", "Dr."), list numbers ("1.") and decimals/dates
            # followed by a digit or lowercase letter do not end a sentence.
            if _is_abbreviation(word) or after[:1].isdigit() or after[:1].islower():
                continue
        cuts.append(lo + m.end())
    for m in _CLAUSE_LINE.finditer(seg):
        cuts.append(lo + m.end())
    spans: List[Tuple[int, int]] = []
    prev = lo
    for c in sorted(set(cuts)) + [hi]:
        s, e = prev, c
        piece = text[s:e]
        stripped = piece.strip()
        if stripped:
            s += len(piece) - len(piece.lstrip())
            e -= len(piece) - len(piece.rstrip())
            spans.append((s, e))
        prev = c
    return spans


def _split_long(text: str, start: int, end: int, cfg: ChunkConfig) -> List[Tuple[int, int]]:
    """Split an over-long sentence into word-boundary pieces of about ``target_tokens``."""
    pieces: List[Tuple[int, int]] = []
    piece_start: Optional[int] = None
    last_end = start
    for m in re.finditer(r"\S+", text[start:end]):
        ws, we = start + m.start(), start + m.end()
        if piece_start is None:
            piece_start, last_end = ws, we
            continue
        if cfg.token_counter(text[piece_start:we]) > cfg.target_tokens:
            pieces.append((piece_start, last_end))
            piece_start = ws
        last_end = we
    if piece_start is not None:
        pieces.append((piece_start, last_end))
    return pieces


def _build_units(text: str, cfg: ChunkConfig) -> List[_Unit]:
    units: List[_Unit] = []
    pos = 0
    bounds = [(m.start(), m.end()) for m in _PARA_BREAK.finditer(text)]
    para_ranges: List[Tuple[int, int]] = []
    for bs, be in bounds:
        para_ranges.append((pos, bs))
        pos = be
    para_ranges.append((pos, len(text)))
    for lo, hi in para_ranges:
        first = True
        for s, e in _sentence_spans(text, lo, hi):
            pieces = [(s, e)]
            if cfg.token_counter(text[s:e]) > cfg.max_tokens:
                pieces = _split_long(text, s, e, cfg)
            for ps, pe in pieces:
                units.append(_Unit(ps, pe, first))
                first = False
    return units


def _overlap_start(text: str, units: List[_Unit], i0: int, j0: int, prev_start: int, prev_end: int, cfg: ChunkConfig) -> Optional[int]:
    """Start offset for the overlap taken from the previous chunk (units ``i0..j0-1``)."""
    if cfg.overlap_tokens <= 0:
        return None
    count = cfg.token_counter
    # 1) prefer a sentence boundary giving 50%..100% of the requested overlap
    for k in range(i0 + 1, j0):
        s = units[k].start
        n = count(text[s:prev_end])
        if n <= cfg.overlap_tokens:
            if n >= cfg.overlap_tokens * 0.5:
                return s
            break  # shorter than half: fall back to a word-level overlap
    # 2) word-level overlap, as many trailing words as fit
    starts = [prev_start + m.start() for m in re.finditer(r"\S+", text[prev_start:prev_end])]
    best: Optional[int] = None
    for s in reversed(starts[1:]):  # never the whole previous chunk
        if count(text[s:prev_end]) <= cfg.overlap_tokens:
            best = s
        else:
            break
    return best


def _pack(text: str, units: List[_Unit], cfg: ChunkConfig) -> List[Tuple[int, int]]:
    count = cfg.token_counter
    spans: List[Tuple[int, int]] = []
    n = len(units)
    i = 0
    prev: Optional[Tuple[int, int, int, int]] = None  # (start, end, i0, j0)
    while i < n:
        start = units[i].start
        if prev is not None:
            ov = _overlap_start(text, units, prev[2], prev[3], prev[0], prev[1], cfg)
            if ov is not None and count(text[ov : units[i].end]) <= cfg.max_tokens:
                start = ov
        end = units[i].end
        tokens = count(text[start:end])
        j = i + 1
        while j < n:
            u = units[j]
            new_tokens = count(text[start : u.end])
            if new_tokens > cfg.max_tokens:
                break
            if tokens >= cfg.target_tokens:
                break
            if u.para_start and tokens >= cfg.min_tokens:
                break
            tokens, end = new_tokens, u.end
            j += 1
        spans.append((start, end))
        prev = (start, end, i, j)
        i = j
    return spans


# ---------------------------------------------------------------- public API


def chunk_page(
    record: Dict[str, Any],
    config: Optional[ChunkConfig] = None,
    *,
    prepare: Callable[[str], str] = prepare_text,
    stats: Optional[Dict[str, int]] = None,
) -> List[Dict[str, Any]]:
    """Chunk one page record. Chunks never span pages.

    Empty / whitespace-only / ``None`` text yields ``[]``. A page shorter than the
    target becomes a single chunk. If ``stats`` is given, word-alignment counters
    (``words``, ``words_invalid_box``, ``words_unmatched``) are added into it.

    Raises:
        PageRecordError: invalid ``gr_id`` / ``page`` / ``text`` type.
    """
    cfg = config or ChunkConfig()
    gr_id, page = validate_page_record(record)
    text = prepare(record.get("text"))
    if not text:
        return []

    source_pdf = record.get("source_pdf") or record.get("pdf_path")
    if not isinstance(source_pdf, str) or not source_pdf:
        source_pdf = None

    spans_words = None
    if record.get("words"):
        alignment = align_words(text, record["words"], prepare)
        spans_words = alignment.spans
        if stats is not None:
            stats["words"] = stats.get("words", 0) + alignment.n_words
            stats["words_invalid_box"] = stats.get("words_invalid_box", 0) + alignment.n_invalid_box
            stats["words_unmatched"] = stats.get("words_unmatched", 0) + alignment.n_unmatched

    units = _build_units(text, cfg)
    chunks: List[Dict[str, Any]] = []
    for ordinal, (s, e) in enumerate(_pack(text, units, cfg), start=1):
        bbox = bbox_for_span(spans_words, s, e) if spans_words else None
        chunks.append(
            {
                "chunk_id": make_chunk_id(gr_id, page, ordinal),
                "gr_id": gr_id,
                "page": page,
                "text": text[s:e],
                "char_start": s,
                "char_end": e,
                "bbox": bbox,
                "bbox_xywh": frontend_bbox(bbox, page),
                "source_pdf": source_pdf,
            }
        )
    return chunks


def chunk_pages(pages: Iterable[Dict[str, Any]], config: Optional[ChunkConfig] = None, **kwargs: Any) -> List[Dict[str, Any]]:
    """Chunk many page records (order preserved). Invalid records raise :class:`PageRecordError`;
    use ``pipeline.ingest_pages`` for the lenient, reporting variant."""
    out: List[Dict[str, Any]] = []
    for rec in pages:
        out.extend(chunk_page(rec, config, **kwargs))
    return out
