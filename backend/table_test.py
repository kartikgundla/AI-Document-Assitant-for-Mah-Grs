import os
import sys
from pathlib import Path

import pymupdf
import pytesseract
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
PDFS = ROOT / "data" / "pdfs"
OUT = ROOT / "data" / "check"
OUT.mkdir(parents=True, exist_ok=True)
DPI = 300

DEFAULT = Path("C:/Program Files/Tesseract-OCR/tesseract.exe")
if os.getenv("TESSERACT_CMD"):
    pytesseract.pytesseract.tesseract_cmd = os.getenv("TESSERACT_CMD")
elif DEFAULT.exists():
    pytesseract.pytesseract.tesseract_cmd = str(DEFAULT)


def ocr_clip(page, bbox):
    pix = page.get_pixmap(dpi=DPI, clip=pymupdf.Rect(bbox))
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    text = pytesseract.image_to_string(img, lang="mar+eng", config="--psm 6")
    return " ".join(text.split())


gr_id = sys.argv[1]
pages = [int(p) for p in sys.argv[2:]]

with pymupdf.open(PDFS / f"{gr_id}.pdf") as doc:
    for n in pages:
        page = doc[n - 1]
        tabs = page.find_tables()
        strategy = "lines"
        if not tabs.tables:
            tabs = page.find_tables(strategy="text")
            strategy = "text"

        lines = [f"GR {gr_id} page {n}: {len(tabs.tables)} table(s), strategy={strategy}"]
        for ti, t in enumerate(tabs.tables, 1):
            lines.append(f"--- table {ti}: {t.row_count} rows x {t.col_count} cols ---")
            for ri, row in enumerate(t.rows):
                cells = [ocr_clip(page, c) if c else "" for c in row.cells]
                lines.append(f"{ri}: " + " | ".join(cells))
        lines.append("")

        path = OUT / f"tables_{gr_id}_p{n}.txt"
        path.write_text("\n".join(lines), encoding="utf-8")
        print(lines[0])
        print("  saved:", path)