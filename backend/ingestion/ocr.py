import json
import os
import re
import sys
import time
from pathlib import Path

import pymupdf
import pytesseract
from PIL import Image, ImageFilter
from pytesseract import Output

ROOT = Path(__file__).resolve().parents[2]
PDF_DIR = ROOT / "data" / "pdfs"
OUT_DIR = ROOT / "data" / "pages" / "raw"
OUT_DIR.mkdir(parents=True, exist_ok=True)

DPI = 500
LANG = "mar"
TESS_CONFIG = "--psm 6"
MEDIAN_SIZE = 5             # wipes out scan specks; measured 36.0% -> 12.8%
# The language is chosen per page. A quick low-resolution pass with BOTH models
# counts the scripts, then the real pass uses only the matching model.
LANG_ENGLISH = "eng"
DETECT_DPI = 150
DETECT_LANG = "mar+eng"
MARATHI_SHARE = 0.5      # at least this share of Devanagari letters = a Marathi page
SCALE = 72 / DPI            # image pixels -> PDF points

DEFAULT_TESSERACT = Path("C:/Program Files/Tesseract-OCR/tesseract.exe")
if os.getenv("TESSERACT_CMD"):
    pytesseract.pytesseract.tesseract_cmd = os.getenv("TESSERACT_CMD")
elif DEFAULT_TESSERACT.exists():
    pytesseract.pytesseract.tesseract_cmd = str(DEFAULT_TESSERACT)

DEVA = re.compile(r"[\u0900-\u097F]")
LATIN = re.compile(r"[A-Za-z]")

def detect_language(page):
    """Quick pass with both models. Returns (language to use, Devanagari share)."""
    pix = page.get_pixmap(dpi=DETECT_DPI)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples).convert("L")
    text = pytesseract.image_to_string(img, lang=DETECT_LANG, config=TESS_CONFIG)
    deva, latin = len(DEVA.findall(text)), len(LATIN.findall(text))
    share = deva / (deva + latin) if deva + latin else 1.0
    return (LANG if share >= MARATHI_SHARE else LANG_ENGLISH), share

def ocr_page(page, gr_id, number, lang=None):
    if lang is None:
        lang, _ = detect_language(page)
    pix = page.get_pixmap(dpi=DPI)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    img = img.convert("L").filter(ImageFilter.MedianFilter(MEDIAN_SIZE))
    d = pytesseract.image_to_data(img, lang=lang, config=TESS_CONFIG, output_type=Output.DICT)

    lines, words, confs = {}, [], []
    for i, raw in enumerate(d["text"]):
        word = raw.strip()
        conf = float(d["conf"][i])
        if not word or conf < 0:
            continue
        key = (d["block_num"][i], d["par_num"][i], d["line_num"][i])
        lines.setdefault(key, []).append(word)
        confs.append(conf)
        x, y, w, h = (d["left"][i], d["top"][i], d["width"][i], d["height"][i])
        words.append({
            "text": word,
            "x0": round(x * SCALE, 1), "y0": round(y * SCALE, 1),
            "x1": round((x + w) * SCALE, 1), "y1": round((y + h) * SCALE, 1),
            "conf": round(conf, 1),
        })

    text = "\n".join(" ".join(ws) for ws in lines.values())
    deva, latin = len(DEVA.findall(text)), len(LATIN.findall(text))
    return {
        "gr_id": gr_id,
        "page": number,                       # pages start at 1
        "text": text,
        "source": "ocr",
        "language": "mr" if deva > latin else "en",
        "ocr_confidence": round(sum(confs) / len(confs), 1) if confs else None,
        "page_width": round(page.rect.width, 1),
        "page_height": round(page.rect.height, 1),
        "words": words,
    }


def main():
    force = "--force" in sys.argv
    limit = None
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])

    pdfs = sorted(PDF_DIR.glob("*.pdf"))
    if limit:
        pdfs = pdfs[:limit]

    total_pages, start = 0, time.time()
    for n, pdf in enumerate(pdfs, start=1):
        out = OUT_DIR / f"{pdf.stem}.json"
        if out.exists() and not force:
            continue
        try:
            records = []
            with pymupdf.open(pdf) as doc:
                for i, page in enumerate(doc, start=1):
                    t0 = time.time()
                    rec = ocr_page(page, pdf.stem, i)
                    records.append(rec)
                    print(f"[{n}/{len(pdfs)}] {pdf.stem} p{i} "
                          f"conf={rec['ocr_confidence']} ({time.time() - t0:.1f}s)",
                          flush=True)
            out.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
            total_pages += len(records)
        except Exception as e:
            print(f"{pdf.stem}: FAILED {e}", flush=True)

    mins = (time.time() - start) / 60
    print(f"\nOCR done: {total_pages} pages in {mins:.1f} min -> {OUT_DIR}")


if __name__ == "__main__":
    main()