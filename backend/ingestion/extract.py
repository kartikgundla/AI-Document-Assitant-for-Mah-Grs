import csv
import json
import re
import sys
from pathlib import Path

import pymupdf

if __package__:
    from .header_parser import parse_gr_header, upsert_gr_register
    from ..config import DEPARTMENT
else:
    from header_parser import parse_gr_header, upsert_gr_register
    from config import DEPARTMENT

ROOT = Path(__file__).resolve().parents[2]
PDF_DIR = ROOT / "data" / "pdfs"
PAGES_DIR = ROOT / "data" / "pages"
REGISTER = ROOT / "data" / "gr_register.json"
REPORT = ROOT / "data" / "extraction_report.csv"
PAGES_DIR.mkdir(parents=True, exist_ok=True)

DEVA = re.compile(r"[\u0900-\u097F]")
LATIN = re.compile(r"[A-Za-z]")
ENGLISH = re.compile(r"\b(the|of|and|to|in|for|is|government|department)\b", re.I)
BAD_START = re.compile(r"^[\u0900-\u0903\u093A-\u094F]")
BAD_START_RATIO = 0.02


def analyse(text):
    """Return (language, reasons). Reasons non-empty means the page needs OCR."""
    t = text.strip()
    n = len(t)
    deva = len(DEVA.findall(t))
    latin = len(LATIN.findall(t))
    letters = deva + latin
    reasons = []

    if n < 80:
        reasons.append("empty_or_scanned")
    else:
        if t.count("\ufffd") / n > 0.02:
            reasons.append("replacement_chars")
        if letters and deva / letters < 0.20 and not ENGLISH.search(t):
            reasons.append("suspect_font")

        dev_words = [word for word in t.split() if DEVA.search(word)]
        bad_words = [word for word in dev_words if BAD_START.match(word)]
        if dev_words and len(bad_words) / len(dev_words) > BAD_START_RATIO:
            reasons.append("malformed_devanagari")

    language = "mr" if deva > latin else "en"
    return language, reasons


def text_quality(text):
    """Score extracted text so OCR can replace a misleading text layer."""
    value = text or ""
    deva = len(DEVA.findall(value))
    latin = len(LATIN.findall(value))
    replacement = value.count("\ufffd")
    malformed = sum(1 for word in value.split() if BAD_START.match(word))
    words = max(len(value.split()), 1)
    return (min(len(value), 4000) / 4000 + deva / max(deva + latin, 1)
            - 2 * replacement / max(len(value), 1)
            - malformed / words)


def extract_gr(pdf_path):
    gr_id = pdf_path.stem
    records = []
    header_texts = []
    with pymupdf.open(pdf_path) as doc:
        for number, page in enumerate(doc, start=1):   # pages start at 1
            embedded_text = page.get_text("text").strip()
            language, reasons = analyse(embedded_text)
            header_text = ""
            if number == 1:
                if __package__:
                    from .ocr import ocr_header_text
                else:
                    from ocr import ocr_header_text
                header_text = ocr_header_text(page)
            if reasons:
                if __package__:
                    from .ocr import ocr_page
                else:
                    from ocr import ocr_page
                ocr_record = ocr_page(page, gr_id, number)
                # OCR is preferred when it produces materially better text.
                if text_quality(ocr_record["text"]) > text_quality(embedded_text) + 0.10:
                    record = {
                        "gr_id": gr_id,
                        "page": number,
                        "text": ocr_record["text"],
                        "source": "ocr",
                        "language": ocr_record["language"],
                        "ocr_confidence": ocr_record["ocr_confidence"],
                    }
                else:
                    record = {
                        "gr_id": gr_id, "page": number, "text": embedded_text,
                        "source": "text", "language": language,
                        "ocr_confidence": None,
                    }
            else:
                record = {
                    "gr_id": gr_id,
                    "page": number,
                    "text": embedded_text,
                    "source": "text",
                    "language": language,
                    "ocr_confidence": None,
                }
            records.append(record)
            if number == 1:
                header_texts = [header_text, embedded_text, record["text"]]
    return records, parse_gr_header(gr_id, header_texts)


def main(force=False):
    PAGES_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    register_records = []
    for pdf_path in sorted(PDF_DIR.glob("*.pdf")):
        out = PAGES_DIR / f"{pdf_path.stem}.json"
        records = None
        if out.exists() and not force:
            cached_records = json.loads(out.read_text(encoding="utf-8"))
            stale = any(
                record.get("source") == "text"
                and bool(analyse(record.get("text", ""))[1])
                for record in cached_records
            )
            if not stale:
                records = cached_records

        if records is not None:
            with pymupdf.open(pdf_path) as doc:
                if len(doc):
                    page = doc[0]
                    if __package__:
                        from .ocr import ocr_header_text
                    else:
                        from ocr import ocr_header_text
                    header_text = ocr_header_text(page)
                    embedded_text = page.get_text("text")
                else:
                    header_text = ""
                    embedded_text = ""
            header = parse_gr_header(
                pdf_path.stem,
                [header_text, embedded_text,
                 records[0]["text"] if records else ""],
            )
        else:
            try:
                if out.exists() and not force:
                    print(f"{pdf_path.stem}: re-extracting low-quality cached text")
                records, header = extract_gr(pdf_path)
                out.write_text(json.dumps(records, ensure_ascii=False, indent=2),
                               encoding="utf-8")
            except Exception as e:
                rows.append([pdf_path.stem, 0, 0, "", f"failed: {e}"])
                print(f"{pdf_path.stem}: FAILED {e}")
                continue

        header["num_pages"] = len(records)
        header["department"] = DEPARTMENT
        header["pdf_path"] = str(pdf_path.relative_to(ROOT)).replace("\\", "/")
        register_records.append(header)
        missing = [field for field in ("gr_number", "gr_date", "subject")
                   if not header[field]]
        if missing:
            print(f"{pdf_path.stem}: header fields need review: {', '.join(missing)}")
        ocr_pages = sum(record["source"] == "ocr" for record in records)
        rows.append([pdf_path.stem, len(records), ocr_pages,
                     "ok", ", ".join(missing)])

    upsert_gr_register(REGISTER, register_records)

    with open(REPORT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["gr_id", "pages", "ocr_pages", "status", "header_missing"])
        w.writerows(rows)

    total = sum(r[1] for r in rows)
    ocr = sum(r[2] for r in rows)
    print(f"\nPages: {total}, OCR used: {ocr} ({100 * ocr / max(total, 1):.1f}%)")
    print("GR register:", REGISTER)


if __name__ == "__main__":
    main(force="--force" in sys.argv)
