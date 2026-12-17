import difflib
import sys

import pymupdf

from ingestion.extract import text_layer_page
from ingestion.measure_cer import PDF_DIR, TRUTH_DIR, norm
from ingestion.ocr import ocr_page

stem, page_no, route = sys.argv[1], int(sys.argv[2]), sys.argv[3]   # route: ocr or text
reference = norm((TRUTH_DIR / f"{stem}__p{page_no}.txt").read_text(encoding="utf-8"))

with pymupdf.open(PDF_DIR / f"{stem}.pdf") as doc:
    page = doc[page_no - 1]
    read = ocr_page if route == "ocr" else text_layer_page
    got = norm(read(page, stem, page_no)["text"])

matcher = difflib.SequenceMatcher(None, reference, got, autojunk=False)
lines = []
for tag, i1, i2, j1, j2 in matcher.get_opcodes():
    if tag != "equal":
        lines.append(f"{tag:8} expected [{reference[i1:i2]}]  got [{got[j1:j2]}]   after: {reference[max(0, i1 - 12):i1]}")

out = TRUTH_DIR.parent / f"diff_{stem}_p{page_no}_{route}.txt"
out.write_text("\n".join(lines), encoding="utf-8")
print(len(lines), "differences written to", out)

import re

ops = matcher.get_opcodes()
skipped = sum(i2 - i1 for tag, i1, i2, j1, j2 in ops if tag == "delete")
invented = sum(j2 - j1 for tag, i1, i2, j1, j2 in ops if tag == "insert")
swapped = sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in ops if tag == "replace")
biggest = sorted((i2 - i1 for tag, i1, i2, j1, j2 in ops if tag == "delete"), reverse=True)[:5]
total = len(reference)

print()
print(f"reference characters : {total}")
print(f"skipped (delete)     : {skipped}  ({skipped / total:.0%})")
print(f"wrong letters        : {swapped}  ({swapped / total:.0%})")
print(f"invented (insert)    : {invented}  ({invented / total:.0%})")
print(f"5 biggest skips      : {biggest}")
print(f"latin letters in OCR : {len(re.findall(r'[A-Za-z]', got))}  (in reference: {len(re.findall(r'[A-Za-z]', reference))})")