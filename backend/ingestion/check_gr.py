import json
import sys
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[2]
FINAL = ROOT / "data" / "pages_final"
LAYER = ROOT / "data" / "pages"
PDFS = ROOT / "data" / "pdfs"
OUT = ROOT / "data" / "check"
OUT.mkdir(parents=True, exist_ok=True)


def load(folder, gr_id):
    f = folder / f"{gr_id}.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []


for gr_id in sys.argv[1:]:
    ocr, layer = load(FINAL, gr_id), load(LAYER, gr_id)
    pdf = PDFS / f"{gr_id}.pdf"
    pdf_pages = len(pymupdf.open(pdf)) if pdf.exists() else None

    lines = [f"GR {gr_id}: PDF pages {pdf_pages}, OCR pages {len(ocr)}, text-layer pages {len(layer)}", ""]
    for p in ocr:
        lay = next((x for x in layer if x["page"] == p["page"]), None)
        lines += [
            f"===== page {p['page']} | confidence {p['ocr_confidence']} | "
            f"review {p['needs_review']} | {len(p['text'])} chars =====",
            "--- OCR ---", p["text"][:1500],
            "--- TEXT LAYER ---", lay["text"][:1500] if lay else "(none)", "",
        ]
    path = OUT / f"{gr_id}.txt"
    path.write_text("\n".join(lines), encoding="utf-8")

    print(lines[0])
    print("  saved:", path)
    print("  pages flagged for review:", [p["page"] for p in ocr if p["needs_review"]] or "none")
    if pdf_pages is not None and pdf_pages != len(ocr):
        print("  WARNING: OCR page count differs from the PDF")