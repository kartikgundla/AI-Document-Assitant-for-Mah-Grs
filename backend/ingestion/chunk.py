"""Split cleaned pages into chunks. A chunk never crosses a page, and carries its
bounding box (PDF points, origin top-left) so the frontend can jump straight to it."""
from collections import defaultdict

from config import CHUNK_MAX_CHARS, CHUNK_OVERLAP_WORDS, CHUNK_TARGET_CHARS

SENTENCE_END = (".", "ред", "?", "!", ":", ";")


def box_from_words(words: list, page: int):
    """One box around all words: {page, x, y, width, height}."""
    if not words:
        return None
    x0 = min(w["x0"] for w in words)
    y0 = min(w["y0"] for w in words)
    x1 = max(w["x1"] for w in words)
    y1 = max(w["y1"] for w in words)
    return {"page": page, "x": round(x0, 1), "y": round(y0, 1),
            "width": round(x1 - x0, 1), "height": round(y1 - y0, 1)}


def line_boxes_from_words(words: list) -> list:
    """One box per text line (so highlights don't cover the margins)."""
    lines = defaultdict(list)
    for w in words:
        lines[w.get("line", 0)].append(w)
    out = []
    for ws in lines.values():
        b = box_from_words(ws, 0)
        out.append({k: b[k] for k in ("x", "y", "width", "height")})
    return out


def chunk_page(page: dict, target=CHUNK_TARGET_CHARS, max_chars=CHUNK_MAX_CHARS,
               overlap_words=CHUNK_OVERLAP_WORDS) -> list:
    words = page.get("words") or []
    has_boxes = bool(words)
    if not has_boxes:                                # text-only page: no coordinates
        words = [{"text": t} for t in (page.get("text") or "").split()]
    n = len(words)
    if n == 0:
        return []

    starts, pos = [], 0
    for w in words:
        starts.append(pos)
        pos += len(w["text"]) + 1

    def span(a, b):                                  # characters in words[a:b]
        return starts[b - 1] + len(words[b - 1]["text"]) - starts[a]

    chunks, i = [], 0
    while i < n:
        j = i + 1
        while j < n and span(i, j + 1) <= max_chars and span(i, j) < target:
            j += 1
        if j < n and span(i, j) >= target:           # prefer to stop at a sentence end
            for k in range(j, i, -1):
                if words[k - 1]["text"].endswith(SENTENCE_END) and span(i, k) >= 0.6 * target:
                    j = k
                    break
        if j < n and span(j, n) < 0.3 * target and span(i, n) <= 1.3 * max_chars:
            j = n                                    # don't leave a tiny tail chunk
        part = words[i:j]
        c = {
            "chunk_id": f"{page['gr_id']}_p{page['page']}_c{len(chunks) + 1}",
            "gr_id": page["gr_id"],
            "page": page["page"],
            "text": " ".join(w["text"] for w in part),
            "char_start": starts[i],
            "char_end": starts[j - 1] + len(words[j - 1]["text"]),
            "bbox": box_from_words(part, page["page"]) if has_boxes else None,
            "line_boxes": line_boxes_from_words(part) if has_boxes else [],
            "source": page.get("source"),
            "ocr_confidence": page.get("ocr_confidence"),
            "low_confidence": bool(page.get("low_confidence")),
        }
        chunks.append(c)
        if j >= n:
            break
        i = max(j - overlap_words, i + 1)
    return chunks


def chunk_pages(pages: list, **kw) -> list:
    out = []
    for p in sorted(pages, key=lambda p: (p["gr_id"], p["page"])):
        out.extend(chunk_page(p, **kw))
    return out
