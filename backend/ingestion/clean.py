"""Clean OCR output: drop junk words, remove repeated headers/footers, rebuild page text.

Works on WORD BOXES when we have them, so every kept word still has its coordinates
(this is what makes chunk bounding boxes exact). Pages without boxes fall back to text only.
"""
import re
from collections import defaultdict

from config import LATIN_JUNK_CONF, LOW_PAGE_CONF, MIN_WORD_CONF
from ingestion.normalise import fold_for_match, normalise_text

JUNK_CHARS = dict.fromkeys(map(ord, "¢£¥€§©®™¿¡|~^_`´¨¦"))
_LATIN_ONLY = re.compile(r"^[A-Za-z]+$")
_PAGE_NO = re.compile(r"^[\d०-९]+\s*(/|-|पैकी|of)?\s*[\d०-९]*$")
MARGIN = 0.07          # top/bottom 7% of the page counts as header/footer zone


def clean_word(w: dict, language: str = "mr"):
    """Return a cleaned copy of one word box, or None if it should be dropped."""
    text = normalise_text(w.get("text", "")).translate(JUNK_CHARS).strip()
    if not text or not any(ch.isalnum() for ch in text):
        return None                                   # empty or symbols only
    conf = w.get("conf")
    if conf is not None:
        if conf < MIN_WORD_CONF:
            return None
        if language == "mr" and _LATIN_ONLY.match(text) and len(text) <= 5 and conf < LATIN_JUNK_CONF:
            return None                               # "UR", "SAAT" inside Marathi text
    return {**w, "text": text}


def assign_lines(words: list) -> None:
    """Add a 'line' number to each word (words must be in reading order)."""
    line, ref_y, n = 0, None, 0
    for w in words:
        h = max(w["y1"] - w["y0"], 1.0)
        if ref_y is None or abs(w["y0"] - ref_y) > 0.5 * h:
            line += 1
            ref_y, n = w["y0"], 0
        n += 1
        ref_y += (w["y0"] - ref_y) / n               # running mean of the line's y
        w["line"] = line


def _lines(words):
    out = defaultdict(list)
    for w in words:
        out[w["line"]].append(w)
    return list(out.values())


def _key(text: str) -> str:
    """Compare margin lines ignoring page numbers ('पृष्ठ 1' and 'पृष्ठ 2' are the same line)."""
    return re.sub(r"\d+", "#", fold_for_match(text))


def _margin_lines(page):
    """Yield (key, line_words) for lines that sit in the top/bottom margin."""
    h = page.get("page_height") or 792.0
    for ln in _lines(page["words"]):
        y0 = min(w["y0"] for w in ln)
        y1 = max(w["y1"] for w in ln)
        if y1 < h * MARGIN or y0 > h * (1 - MARGIN):
            text = " ".join(w["text"] for w in ln)
            yield text, ln


def clean_page(rec: dict, words: list = None) -> dict:
    """One raw page record (+ its word boxes) -> cleaned page."""
    lang = rec.get("language") or "mr"
    out = {k: rec.get(k) for k in ("gr_id", "page", "source", "language", "ocr_confidence",
                                   "page_width", "page_height")}
    out["gr_id"] = str(rec["gr_id"])
    cleaned = [c for c in (clean_word(w, lang) for w in (words or [])) if c]
    if cleaned:
        assign_lines(cleaned)
    out["words"] = cleaned
    out["text"] = " ".join(w["text"] for w in cleaned) if cleaned \
        else " ".join(normalise_text(rec.get("text", "")).split())
    return out


def remove_margin_noise(pages: list) -> None:
    """Drop page numbers and headers/footers repeated on 3+ pages of one GR (in place)."""
    by_gr = defaultdict(list)
    for p in pages:
        by_gr[p["gr_id"]].append(p)
    for gr_pages in by_gr.values():
        seen = defaultdict(set)                      # folded line -> pages it appears on
        for p in gr_pages:
            for text, _ in _margin_lines(p):
                seen[_key(text)].add(p["page"])
        for p in gr_pages:
            drop = set()
            for text, ln in _margin_lines(p):
                key = _key(text)
                if _PAGE_NO.match(text.strip()) or len(seen[key]) >= 3:
                    drop.update(id(w) for w in ln)
            if drop:
                p["words"] = [w for w in p["words"] if id(w) not in drop]
                p["text"] = " ".join(w["text"] for w in p["words"])


def clean_pages(pages: list, words_by_gr: dict = None) -> list:
    """All page records -> cleaned pages. words_by_gr is {gr_id: {page: [words]}}."""
    words_by_gr = words_by_gr or {}
    out = []
    for rec in pages:
        w = words_by_gr.get(str(rec["gr_id"]), {}).get(str(rec["page"]))
        out.append(clean_page(rec, w))
    remove_margin_noise(out)
    for p in out:
        conf = p.get("ocr_confidence")
        p["low_confidence"] = bool(conf is not None and conf < LOW_PAGE_CONF)
    return out
