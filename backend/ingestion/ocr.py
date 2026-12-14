import json
import os
import re
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import pymupdf
import pytesseract
from PIL import Image
from pytesseract import Output

if __package__ in {"backend.ingestion", "AI-Powered-Document-Assitant.backend.ingestion"}:
    from .header_parser import parse_gr_header, upsert_gr_register
    from ..config import (DEPARTMENT, OCR_DPI, OCR_LANG, OCR_MIN_CONFIDENCE,
                          OCR_PSM_MODES, TESSERACT_CMD)
    from .normalise import clean_text
elif __package__ == "ingestion":
    # Supports: python -m ingestion.ocr from the backend directory.
    from .header_parser import parse_gr_header, upsert_gr_register
    from config import (DEPARTMENT, OCR_DPI, OCR_LANG, OCR_MIN_CONFIDENCE,
                        OCR_PSM_MODES, TESSERACT_CMD)
    from .normalise import clean_text
else:
    from header_parser import parse_gr_header, upsert_gr_register
    from config import (DEPARTMENT, OCR_DPI, OCR_LANG, OCR_MIN_CONFIDENCE,
                        OCR_PSM_MODES, TESSERACT_CMD)
    from normalise import clean_text

ROOT = Path(__file__).resolve().parents[2]
PDF_DIR = ROOT / "data" / "pdfs"
OUT_DIR = ROOT / "data" / "pages_ocr"
REGISTER = ROOT / "data" / "gr_register.json"
OUT_DIR.mkdir(parents=True, exist_ok=True)

SCALE = 72 / OCR_DPI        # image pixels -> PDF points

if Path(TESSERACT_CMD).exists():
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD

DEVA = re.compile(r"[\u0900-\u097F]")
LATIN = re.compile(r"[A-Za-z]")


def detect_language(text, confidence, low_confidence_words, total_words):
    """Classify useful OCR evidence without mistaking OCR noise for Marathi."""
    deva = len(DEVA.findall(text))
    latin = len(LATIN.findall(text))
    meaningful = deva + latin
    if not meaningful:
        return "unknown"

    # A badly recognized page can contain many accidental Devanagari glyphs.
    # Do not turn that noise into a confident Marathi classification.
    low_ratio = low_confidence_words / max(total_words, 1)
    if confidence is None or confidence < OCR_MIN_CONFIDENCE or low_ratio >= 0.45:
        return "unknown"

    deva_share = deva / meaningful
    latin_share = latin / meaningful
    if deva_share >= 0.20 and latin_share >= 0.20:
        return "mr+en"
    if deva_share >= 0.60:
        return "mr"
    if latin_share >= 0.60:
        return "en"
    return "mr+en"


def _preprocess(img):
    """Create a clean, high-contrast image while preserving Devanagari marks."""
    gray = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2GRAY)
    gray = cv2.fastNlMeansDenoising(gray, None, 7, 7, 21)
    background = cv2.GaussianBlur(gray, (0, 0), 21)
    normalized = cv2.divide(gray, background, scale=255)
    return Image.fromarray(cv2.threshold(normalized, 0, 255,
                                         cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1])


def _run_ocr(img, psm):
    return pytesseract.image_to_data(
        img, lang=OCR_LANG,
        config=f"--oem 1 --psm {psm}", output_type=Output.DICT,
    )


def _score(data):
    confs = [float(c) for c, text in zip(data["conf"], data["text"])
             if text.strip() and float(c) >= 0]
    if not confs:
        return (-1, 0, 0)
    mean = sum(confs) / len(confs)
    usable = sum(c >= OCR_MIN_CONFIDENCE for c in confs) / len(confs)
    return (mean * 0.7 + usable * 30, mean, len(confs))


def _extract_tables(img):
    """OCR grid-like tables cell-by-cell while keeping page OCR intact."""
    gray = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2GRAY)
    binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    horizontal = cv2.morphologyEx(
        binary, cv2.MORPH_OPEN,
        cv2.getStructuringElement(cv2.MORPH_RECT, (max(20, img.width // 30), 1)),
    )
    vertical = cv2.morphologyEx(
        binary, cv2.MORPH_OPEN,
        cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(20, img.height // 30))),
    )
    grid = cv2.bitwise_or(horizontal, vertical)
    contours, _ = cv2.findContours(grid, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    regions = []
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        if w > img.width * 0.15 and h > img.height * 0.03:
            regions.append((x, y, w, h))
    def groups(values):
        positions = [i for i, value in enumerate(values) if value]
        result = []
        for position in positions:
            if not result or position > result[-1][-1] + 1:
                result.append([position])
            else:
                result[-1].append(position)
        return [round(sum(group) / len(group)) for group in result]

    tables = []
    for x, y, w, h in sorted(regions, key=lambda r: (r[1], r[0])):
        crop = img.crop((x, y, x + w, y + h))
        local = np.asarray(crop)
        local_gray = cv2.cvtColor(local, cv2.COLOR_RGB2GRAY)
        local_binary = cv2.threshold(
            local_gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU
        )[1]
        vmask = cv2.morphologyEx(
            local_binary, cv2.MORPH_OPEN,
            cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(10, h // 30))),
        )
        hmask = cv2.morphologyEx(
            local_binary, cv2.MORPH_OPEN,
            cv2.getStructuringElement(cv2.MORPH_RECT, (max(10, w // 30), 1)),
        )
        verticals = groups((vmask > 0).sum(axis=0) > h * 0.20)
        horizontals = groups((hmask > 0).sum(axis=1) > w * 0.20)
        if len(verticals) < 2 or len(horizontals) < 2:
            continue
        rows = []
        for row_index, (top, bottom) in enumerate(zip(horizontals, horizontals[1:])):
            cells = []
            for column_index, (left, right) in enumerate(zip(verticals, verticals[1:])):
                # Ignore spurious/overlapping line detections.
                if right - left <= 10 or bottom - top <= 10:
                    continue
                cell_box = (left + 2, top + 2, right - 2, bottom - 2)
                if cell_box[2] <= cell_box[0] or cell_box[3] <= cell_box[1]:
                    continue
                cell = crop.crop(cell_box)
                data = pytesseract.image_to_data(
                    cell, lang=OCR_LANG, config="--oem 1 --psm 6",
                    output_type=Output.DICT,
                )
                words = [word.strip() for word in data["text"] if word.strip()]
                values = [float(value) for value, word in zip(data["conf"], data["text"])
                          if word.strip() and float(value) >= 0]
                cells.append({
                    "row": row_index,
                    "column": column_index,
                    "text": clean_text(" ".join(words)),
                    "confidence": round(sum(values) / len(values), 1) if values else None,
                })
            if any(cell["text"] for cell in cells):
                rows.append(cells)
        if rows:
            text = clean_text("\n".join(" | ".join(cell["text"] for cell in row) for row in rows))
            nonempty = [cell for row in rows for cell in row if cell["text"]]
            confident = [cell for cell in nonempty if (cell["confidence"] or 0) >= 60]
            # Keep a real ruled table, but explicitly mark weak cell OCR for review.
            if len(nonempty) >= 4 and len(text) >= 20:
                tables.append({
                    "bbox": [round(x * SCALE, 1), round(y * SCALE, 1),
                             round((x + w) * SCALE, 1), round((y + h) * SCALE, 1)],
                    "rows": rows,
                    "text": text,
                    "cell_confidence": round(
                        sum(cell["confidence"] or 0 for cell in nonempty) / len(nonempty), 1
                    ),
                    "needs_review": len(confident) / len(nonempty) < 0.55,
                })
    return tables


def _structure_tables(img, words):
    """Build table rows from page OCR boxes; do not re-OCR individual cells."""
    gray = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2GRAY)
    binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    horizontal = cv2.morphologyEx(
        binary, cv2.MORPH_OPEN,
        cv2.getStructuringElement(cv2.MORPH_RECT, (max(20, img.width // 30), 1)),
    )
    vertical = cv2.morphologyEx(
        binary, cv2.MORPH_OPEN,
        cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(20, img.height // 30))),
    )
    mask = cv2.bitwise_or(horizontal, vertical)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    result = []
    for contour in contours:
        x, y, width, height = cv2.boundingRect(contour)
        if width < img.width * 0.15 or height < img.height * 0.03:
            continue
        inside = []
        for word in words:
            cx = ((word["x0"] + word["x1"]) / 2) / SCALE
            cy = ((word["y0"] + word["y1"]) / 2) / SCALE
            if x <= cx <= x + width and y <= cy <= y + height:
                inside.append((cx, cy, word))
        if len(inside) < 4:
            continue
        inside.sort(key=lambda item: item[1])
        median_height = max(8, sorted(word["y1"] - word["y0"] for _, _, word in inside)[len(inside) // 2] / SCALE)
        rows = []
        for item in inside:
            if not rows or item[1] - rows[-1]["y"] > median_height * 0.65:
                rows.append({"y": item[1], "words": []})
            rows[-1]["words"].append(item)
            rows[-1]["y"] = sum(value[1] for value in rows[-1]["words"]) / len(rows[-1]["words"])
        structured = []
        for row_index, row in enumerate(rows):
            row_words = sorted(row["words"], key=lambda item: item[0])
            cells = []
            for column_index, (_, _, word) in enumerate(row_words):
                cells.append({
                    "row": row_index,
                    "column": column_index,
                    "text": word["text"],
                    "confidence": word["conf"],
                })
            if cells:
                structured.append(cells)
        if structured:
            confidences = [cell["confidence"] for row in structured for cell in row]
            result.append({
                "bbox": [round(x * SCALE, 1), round(y * SCALE, 1),
                         round((x + width) * SCALE, 1), round((y + height) * SCALE, 1)],
                "rows": structured,
                "text": clean_text("\n".join(" | ".join(cell["text"] for cell in row)
                                             for row in structured)),
                "cell_confidence": round(sum(confidences) / len(confidences), 1),
                "needs_review": sum(confidence < 60 for confidence in confidences) / len(confidences) >= 0.45,
            })
    return result


def ocr_page(page, gr_id, number):
    pix = page.get_pixmap(dpi=OCR_DPI, alpha=False)
    original = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    candidates = [(original, psm) for psm in OCR_PSM_MODES]
    candidates += [(_preprocess(original), psm) for psm in OCR_PSM_MODES]
    best_img, best_psm = max(
        candidates, key=lambda candidate: _score(_run_ocr(*candidate))
    )
    d = _run_ocr(best_img, best_psm)

    lines, words, confs = {}, [], []
    for i, raw in enumerate(d["text"]):
        word = raw.strip()
        conf = float(d["conf"][i])
        if not word or conf < 0:
            continue
        key = (d["block_num"][i], d["par_num"][i], d["line_num"][i])
        lines.setdefault(key, []).append((d["left"][i], word))
        confs.append(conf)
        x, y, w, h = (d["left"][i], d["top"][i], d["width"][i], d["height"][i])
        words.append({
            "text": word,
            "x0": round(x * SCALE, 1), "y0": round(y * SCALE, 1),
            "x1": round((x + w) * SCALE, 1), "y1": round((y + h) * SCALE, 1),
            "conf": round(conf, 1),
        })

    text = clean_text("\n".join(
        " ".join(word for _, word in sorted(ws))
        for _, ws in sorted(lines.items())
    ))
    confidence = round(sum(confs) / len(confs), 1) if confs else None
    low_confidence_words = sum(c < OCR_MIN_CONFIDENCE for c in confs)
    needs_review = (
        confidence is None
        or confidence < OCR_MIN_CONFIDENCE
        or low_confidence_words / max(len(confs), 1) >= 0.45
    )
    return {
        "gr_id": gr_id,
        "page": number,                       # pages start at 1
        # Do not let unusable OCR enter retrieval/indexing. Keep it separately
        # so the page can still be diagnosed or manually reviewed.
        "text": "" if needs_review else text,
        "raw_ocr_text": text if needs_review else None,
        "source": "ocr",
        "language": detect_language(
            text, confidence, low_confidence_words, len(confs)
        ),
        "ocr_confidence": confidence,
        "low_confidence_words": low_confidence_words,
        "needs_review": needs_review,
        "ocr_status": "review" if needs_review else "accepted",
        "tables": _structure_tables(original, words),
        "page_width": round(page.rect.width, 1),
        "page_height": round(page.rect.height, 1),
        "words": words,
    }


def ocr_header_text(page):
    pix = page.get_pixmap(dpi=400)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    crop_height = round(img.height * 0.42)
    header = img.crop((0, 0, img.width, crop_height))
    return pytesseract.image_to_string(
        header, lang=OCR_LANG, config="--oem 1 --psm 11"
    )


def main():
    force = "--force" in sys.argv
    limit = None
    batch = None
    batch_size = 5
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
    if "--batch" in sys.argv:
        batch = int(sys.argv[sys.argv.index("--batch") + 1])
        if batch < 1:
            raise SystemExit("--batch must be 1 or greater")
    if "--batch-size" in sys.argv:
        batch_size = int(sys.argv[sys.argv.index("--batch-size") + 1])
        if batch_size < 1:
            raise SystemExit("--batch-size must be 1 or greater")

    pdfs = sorted(PDF_DIR.glob("*.pdf"))
    if "--pdf" in sys.argv:
        requested = Path(sys.argv[sys.argv.index("--pdf") + 1])
        pdfs = [PDF_DIR / requested.name]
        if not pdfs[0].exists():
            raise SystemExit(f"PDF not found: {pdfs[0]}")
    if batch is not None:
        start = (batch - 1) * batch_size
        pdfs = pdfs[start:start + batch_size]
        if not pdfs:
            raise SystemExit(f"Batch {batch} is empty (only {start} PDFs skipped)")
    elif limit:
        pdfs = pdfs[:limit]

    total_pages, start = 0, time.time()
    register_records = []
    try:
        for n, pdf in enumerate(pdfs, start=1):
            out = OUT_DIR / f"{pdf.stem}.json"
            if out.exists() and not force:
                records = json.loads(out.read_text(encoding="utf-8"))
                with pymupdf.open(pdf) as doc:
                    embedded_text = doc[0].get_text("text") if len(doc) else ""
                    header_text = ocr_header_text(doc[0]) if len(doc) else ""
                header = parse_gr_header(
                    pdf.stem,
                    [header_text, embedded_text, records[0]["text"] if records else ""],
                )
                header["num_pages"] = len(records)
                header["department"] = DEPARTMENT
                header["pdf_path"] = str(pdf.relative_to(ROOT)).replace("\\", "/")
                register_records.append(header)
                continue
            records = []
            try:
                with pymupdf.open(pdf) as doc:
                    for i, page in enumerate(doc, start=1):
                        t0 = time.time()
                        rec = ocr_page(page, pdf.stem, i)
                        records.append(rec)
                        print(f"[{n}/{len(pdfs)}] {pdf.stem} p{i} "
                              f"conf={rec['ocr_confidence']} ({time.time() - t0:.1f}s)",
                              flush=True)
                    embedded_text = doc[0].get_text("text") if len(doc) else ""
                    header_text = ocr_header_text(doc[0]) if len(doc) else ""
                out.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
                header = parse_gr_header(
                    pdf.stem,
                    [header_text, embedded_text, records[0]["text"] if records else ""],
                )
                header["num_pages"] = len(records)
                header["department"] = DEPARTMENT
                header["pdf_path"] = str(pdf.relative_to(ROOT)).replace("\\", "/")
                register_records.append(header)
                missing = [field for field in ("gr_number", "gr_date", "subject")
                           if not header[field]]
                if missing:
                    print(f"{pdf.stem}: header fields need review: "
                          f"{', '.join(missing)}", flush=True)
                total_pages += len(records)
            except Exception as e:
                print(f"{pdf.stem}: FAILED {e}", flush=True)
    except KeyboardInterrupt:
        print("\nOCR interrupted. The current PDF was not written until all its pages finished.", flush=True)
        if not register_records:
            return

    upsert_gr_register(REGISTER, register_records)
    mins = (time.time() - start) / 60
    print(f"\nOCR done: {total_pages} pages in {mins:.1f} min -> {OUT_DIR}")
    print("GR register:", REGISTER)


if __name__ == "__main__":
    main()
