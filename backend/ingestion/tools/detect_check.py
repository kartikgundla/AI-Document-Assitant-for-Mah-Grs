import time

import pymupdf

from ingestion.ocr import detect_language
from ingestion.tools.measure_cer import PDF_DIR

start, pages = time.time(), 0
for pdf in sorted(PDF_DIR.glob("*.pdf")):
    with pymupdf.open(pdf) as doc:
        for i, page in enumerate(doc, start=1):
            if i > 3:
                break
            lang, share = detect_language(page)
            pages += 1
            print(f"{pdf.name:24} p{i}  devanagari share = {share:4.0%}  -> {lang}")
print(f"{(time.time() - start) / pages:.1f} s per page for detection")