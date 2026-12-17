"""Split cleaned pages into chunks. A chunk never crosses a page, and carries its
bounding box (PDF points, origin top-left) so the frontend can jump straight to it.

Where a chunk ends, best choice first: paragraph or heading, sentence end, any word.
The size limits are hard: no chunk is longer than max_chars (or max_tokens, when a
token counter is given). The only exception is a single word longer than the limit.
"""
import re
from collections import Counter, defaultdict
from statistics import median

from config import CHUNK_MAX_CHARS, CHUNK_MAX_TOKENS, CHUNK_OVERLAP_WORDS, CHUNK_TARGET_CHARS
from ingestion.normalise import fold_for_match, normalise_text

SENTENCE_END = (".", "\u0964", "\u0965", "?", "!", ":", ";")     # \u0964 \u0965 = danda, double danda
# a dot after these does not end a sentence
ABBREVIATIONS = {"क्र.", "दि.", "डॉ.", "श्री.", "श्रीमती.", "प्रा.", "रु.", "No.", "Dr.", "Shri.", "Smt.", "Rs."}
_LIST_MARKER = re.compile(r"^(\(?[\d०-९]{1,3}[.)]|\([a-zA-Zअ-ह]\))$")   # "१." "2)" "(अ)"
# section headings used in Government Resolutions
HEADINGS = tuple(fold_for_match(h) for h in (
    "प्रस्तावना", "शासन निर्णय", "शासन आदेश", "शासन परिपत्रक", "शासन शुद्धीपत्रक",
    "शासन पूरकपत्र", "वाचा", "संदर्भ", "प्रत", "प्रति",
    "Preamble", "Introduction", "Government Resolution", "Reference", "Read"))

def _is_sentence_end(token: str) -> bool:
    return (token.endswith(SENTENCE_END) and token not in ABBREVIATIONS
            and not _LIST_MARKER.match(token))


def _heading_of(line_words: list):
    """The heading text if this line is a section heading, else None."""
    text = " ".join(w["text"] for w in line_words)
    folded = fold_for_match(text)
    for h in HEADINGS:
        # the whole line, give or take a number in front of it
        if re.fullmatch(rf"(\d+ )?{re.escape(h)}", folded):
            return normalise_text(text).strip(" :-–—.,")
    return None


def analyse_structure(words: list, section=None):
    """Return (breaks, sections): indexes where a paragraph or heading starts, and the
    section name of every word. Needs word boxes; without them there are no lines."""
    lines = []
    for idx, w in enumerate(words):
        if not lines or w.get("line", 0) != words[idx - 1].get("line", 0):
            lines.append([])
        lines[-1].append(w)
    breaks, sections = set(), []
    if not lines:
        return breaks, sections

    boxed = "y0" in words[0]
    gaps, height = [], 0.0
    if boxed:
        tops = [min(w["y0"] for w in ln) for ln in lines]
        bottoms = [max(w["y1"] for w in ln) for ln in lines]
        height = median(b - t for t, b in zip(tops, bottoms))
        gaps = [tops[k] - bottoms[k - 1] for k in range(1, len(lines))]
    normal_gap = max(median(gaps), 0.0) if gaps else 0.0

    pos, after_heading = 0, False
    for k, ln in enumerate(lines):
        heading = _heading_of(ln)
        if heading:
            section = heading
        new_para = k > 0 and boxed and (gaps[k - 1] > normal_gap + 0.6 * height
                                        or bool(_LIST_MARKER.match(ln[0]["text"])))
        if pos and (heading or new_para) and not after_heading:     # keep a heading with its text
            breaks.add(pos)
        after_heading = bool(heading)
        sections.extend([section] * len(ln))
        pos += len(ln)
    return breaks, sections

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
               overlap_words=CHUNK_OVERLAP_WORDS, max_tokens=CHUNK_MAX_TOKENS,
               count_tokens=None, section=None) -> list:
    """Chunk one page. `section` is the heading still open from the previous page."""
    words = page.get("words") or []
    has_boxes = bool(words)
    if not has_boxes:                                # text-only page: no coordinates
        words = [{"text": t} for t in (page.get("text") or "").split()]
    n = len(words)
    if n == 0:
        return []
    breaks, sections = analyse_structure(words, section)

    starts, pos = [], 0
    for w in words:
        starts.append(pos)
        pos += len(w["text"]) + 1

    def span(a, b):                                  # characters in words[a:b]
        return starts[b - 1] + len(words[b - 1]["text"]) - starts[a]

    def fits(a, b):
        if span(a, b) > max_chars:
            return False
        return count_tokens is None or count_tokens(" ".join(w["text"] for w in words[a:b])) <= max_tokens

    chunks, i, done = [], 0, 0                       # done = words already covered
    while i < n:
        while i < done and not fits(i, done + 1):    # shorten overlap so a new word fits
            i += 1
        end = max(i, done) + 1
        while end < n and fits(i, end + 1):
            end += 1                                 # furthest allowed end

        if end == n and span(i, n) <= target + 0.3 * target:
            j = n                                    # the rest fits: don't leave a tiny tail
        else:
            usable = [k for k in range(max(i, done) + 1, end + 1) if span(i, k) >= 0.6 * target]
            paragraph = [k for k in usable if k in breaks]
            sentence = [k for k in usable if _is_sentence_end(words[k - 1]["text"])]
            best = paragraph or sentence or usable
            j = min(best, key=lambda k: abs(span(i, k) - target)) if best else end

        if j == n:                                   # short last chunk: take more context
            while i > 0 and span(i, n) < 0.3 * target and fits(i - 1, n):
                i -= 1

        part = words[i:j]
        names = Counter(sections[max(i, done):j])
        chunks.append({
            "chunk_id": f"{page['gr_id']}_p{page['page']}_c{len(chunks) + 1}",
            "gr_id": page["gr_id"],
            "page": page["page"],
            "text": " ".join(w["text"] for w in part),
            "section": names.most_common(1)[0][0],
            "char_start": starts[i],
            "char_end": starts[j - 1] + len(words[j - 1]["text"]),
            "bbox": box_from_words(part, page["page"]) if has_boxes else None,
            "line_boxes": line_boxes_from_words(part) if has_boxes else [],
            "source": page.get("source"),
            "ocr_confidence": page.get("ocr_confidence"),
            "low_confidence": bool(page.get("low_confidence")),
        })
        if j >= n:
            break
        done = j
        
        if j - overlap_words > i:
            back = j - overlap_words
            # start the overlap at a sentence, if one begins inside it
            i = next((k for k in range(back, j) if _is_sentence_end(words[k - 1]["text"])), back)
        else:
            i = j
    return chunks


def chunk_pages(pages: list, **kw) -> list:
    """Chunk all pages. The open section heading carries over to the next page of a GR."""
    out, section, gr_id = [], None, None
    for p in sorted(pages, key=lambda p: (p["gr_id"], p["page"])):
        if p["gr_id"] != gr_id:
            gr_id, section = p["gr_id"], None
        out.extend(chunk_page(p, section=section, **kw))
        _, names = analyse_structure(p.get("words") or [], section)
        if names:
            section = names[-1]
    return out
