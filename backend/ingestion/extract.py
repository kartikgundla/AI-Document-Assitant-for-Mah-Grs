import json
import os
import re
from pathlib import Path

import pymupdf

from ingestion.ocr import DEVA, LATIN, OUT_DIR, detect_language, ocr_page

# A real Marathi word never STARTS with a vowel sign. A broken text layer often does.
MARK = re.compile(r"^[\u093a-\u094d\u0901-\u0903]")

MAX_BAD_SHARE = 0.01   # clean_test scored 0.0%, broken ones 3.2% and 8.7%
MIN_WORDS = 30         # fewer words than this = probably a scan
MIN_AGREEMENT = 0.70   # clean_test scored 93%, broken ones 45% and 47%


def text_layer_ok(words):
    """words: list of strings from the whole PDF. Returns (ok, reason)."""
    if len(words) < MIN_WORDS:
        return False, "too few words (scan?)"
    bad = sum(1 for w in words if MARK.match(w))
    share = bad / len(words)
    if share > MAX_BAD_SHARE:
        return False, f"broken text layer ({share:.1%} start with a vowel sign)"
    return True, f"clean ({share:.1%})"


def _tokens(text):
    """Split text into a SET of words (each word counted once)."""
    return set(re.findall(r"[\u0900-\u097F0-9A-Za-z]+", text))


def agreement_with_ocr(page, gr_id):
    """What share of the words OCR sees on this page also exist in the text layer?"""
    layer = _tokens(" ".join(w[4] for w in page.get_text("words", sort=True)))
    seen = _tokens(ocr_page(page, gr_id, 1)["text"])
    if not seen:
        return 0.0
    return len(layer & seen) / len(seen)


def choose_route(doc, gr_id):
    """Decide how to read this PDF. Returns ("text" or "ocr", a short reason)."""
    words = [w[4] for page in doc for w in page.get_text("words", sort=True)]
    ok, reason = text_layer_ok(words)
    if not ok:
        return "ocr", reason
    share = agreement_with_ocr(doc[0], gr_id)
    if share < MIN_AGREEMENT:
        return "ocr", f"text layer disagrees with OCR ({share:.0%})"
    return "text", f"clean, {share:.0%} agreement with OCR"


def text_layer_page(page, gr_id, number):
    """One PDF page -> a record in the same format as ocr_page, using the text layer."""
    lines, words = {}, []
    for x0, y0, x1, y1, word, block, line, _ in page.get_text("words", sort=True):
        word = word.strip()
        if not word:
            continue
        lines.setdefault((block, line), []).append(word)
        words.append({
            "text": word,
            "x0": round(x0, 1), "y0": round(y0, 1),
            "x1": round(x1, 1), "y1": round(y1, 1),
        })

    text = "\n".join(" ".join(ws) for ws in lines.values())
    deva, latin = len(DEVA.findall(text)), len(LATIN.findall(text))
    return {
        "gr_id": gr_id,
        "page": number,                      # pages start at 1
        "text": text,
        "source": "text",
        "language": "mr" if deva > latin else "en",
        "ocr_confidence": None,              # no OCR happened, so no confidence
        "page_width": round(page.rect.width, 1),
        "page_height": round(page.rect.height, 1),
        "words": words,
    }

class ExtractionError(Exception):
    """One PDF could not be extracted. The message says which one and why."""

def extract_pdf(pdf, out_dir=OUT_DIR, force=False):
    """Extract one PDF into <out_dir>/<name>.json. Returns (path, what happened).
    Raises ExtractionError (and leaves no output file) if the PDF cannot be read."""
    pdf = Path(pdf)
    out = Path(out_dir) / f"{pdf.stem}.json"
    if out.exists() and not force:
        return out, "skipped (already extracted)"

    tmp = out.with_suffix(".json.tmp")
    try:
        with pymupdf.open(pdf) as doc:
            if len(doc) == 0:
                raise ValueError("PDF has no pages")
            route, reason = choose_route(doc, pdf.stem)
            if route == "text":
                records = [text_layer_page(page, pdf.stem, i) for i, page in enumerate(doc, start=1)]
            else:
                lang, share = detect_language(doc[0])        # decided once per PDF, from page 1
                reason += f"; language {lang} ({share:.0%} Devanagari on page 1)"
                records = [ocr_page(page, pdf.stem, i, lang=lang) for i, page in enumerate(doc, start=1)]

        out.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, out)
    except Exception as e:
        tmp.unlink(missing_ok=True)          # remove any half-written leftover
        raise ExtractionError(f"{pdf.name}: {type(e).__name__}: {e}") from e
    return out, f"{route}: {reason}"