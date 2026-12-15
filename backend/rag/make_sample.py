# Makes one sample GR (PDF + page records with word boxes) so you can test without OCR.
# Run from the repo root:  python make_sample.py
import json
from pathlib import Path
import pymupdf

GR_ID = "202401011234567890"
PAGES = [
    "Government Resolution No. 101 dated 01 January 2024. Department of Higher and Technical Education. "
    "Subject: Approval of the new Law College for the academic year 2024-25.",
    "The Government approves the Yashwant Law College, Pune for the three year LL.B. course. "
    "The approval is valid for the academic year 2024-25 and is on a permanent non-grant basis.",
]
root = Path(".")
(root / "data/pdfs").mkdir(parents=True, exist_ok=True)
(root / "data/pages/raw").mkdir(parents=True, exist_ok=True)

doc = pymupdf.open()
records = []
for n, text in enumerate(PAGES, start=1):
    page = doc.new_page(width=595, height=842)
    y = 80
    words, line = [], []
    for w in text.split():
        line.append(w)
        if len(" ".join(line)) > 60:
            page.insert_text((72, y), " ".join(line[:-1]), fontsize=12)
            line, y = [w], y + 20
    page.insert_text((72, y), " ".join(line), fontsize=12)
    for x0, y0, x1, y1, word, *_ in page.get_text("words"):
        words.append({"text": word, "x0": round(x0, 1), "y0": round(y0, 1),
                      "x1": round(x1, 1), "y1": round(y1, 1), "conf": 99.0})
    records.append({"gr_id": GR_ID, "page": n, "text": " ".join(w["text"] for w in words),
                    "source": "text", "language": "en", "ocr_confidence": None,
                    "page_width": 595, "page_height": 842, "words": words})
doc.save(root / f"data/pdfs/{GR_ID}.pdf")
(root / f"data/pages/raw/{GR_ID}.json").write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
print("sample GR created:", GR_ID)