import re
import sys
from pathlib import Path

import pymupdf

from ingestion.extract import text_layer_page
from ingestion.ocr import ocr_page

ROOT = Path(__file__).resolve().parents[3]
PDF_DIR = ROOT / "data" / "pdfs_golden"
TRUTH_DIR = ROOT / "data" / "ground_truth"      # files named <pdf_name>__p<page>.txt

DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


ZERO_WIDTH = dict.fromkeys([0x200B, 0x200C, 0x200D, 0xFEFF])


def norm(text):
    """Make two texts comparable: same digits, no invisible characters,
    one kind of dash, and no whitespace."""
    text = text.translate(DIGITS).translate(ZERO_WIDTH)
    text = re.sub(r"[–—‐‑]", "-", text)
    return re.sub(r"\s+", "", text)


def edit_distance(a, b):
    """Number of inserts, deletes and replacements to turn a into b."""
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        cur = [i]
        for j, cb in enumerate(b, start=1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def cer(reference, extracted):
    ref, ext = norm(reference), norm(extracted)
    return edit_distance(ref, ext) / len(ref)


def seed(stem, page_no):
    """Write the OCR text into a ground-truth file, so you only have to correct it."""
    TRUTH_DIR.mkdir(parents=True, exist_ok=True)
    out = TRUTH_DIR / f"{stem}__p{page_no}.txt"
    if out.exists():
        print("already exists, not overwriting:", out)
        return
    with pymupdf.open(PDF_DIR / f"{stem}.pdf") as doc:
        out.write_text(ocr_page(doc[page_no - 1], stem, page_no)["text"], encoding="utf-8")
    print("wrote", out, "- now correct it against the real page")


def measure():
    files = sorted(TRUTH_DIR.glob("*__p*.txt"))
    if not files:
        print("No ground-truth files found in", TRUTH_DIR)
        return
    for truth_file in files:
        stem, page_part = truth_file.stem.split("__p")
        page_no = int(page_part)
        reference = truth_file.read_text(encoding="utf-8")
        print(f"\n{stem} page {page_no}  ({len(norm(reference))} reference characters)")
        with pymupdf.open(PDF_DIR / f"{stem}.pdf") as doc:
            page = doc[page_no - 1]
            print(f"  OCR         CER = {cer(reference, ocr_page(page, stem, page_no)['text']):.1%}")
            layer = text_layer_page(page, stem, page_no)["text"]
            if layer.strip():
                print(f"  text layer  CER = {cer(reference, layer):.1%}")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--seed":
        seed(sys.argv[2], int(sys.argv[3]))
    else:
        measure()