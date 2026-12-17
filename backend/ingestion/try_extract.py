from pathlib import Path

from ingestion.extract import extract_pdf

ROOT = Path(__file__).resolve().parents[2]
SKIP = {"20070426142647001.pdf", "20070504131955001.pdf"}   # 34 and 17 pages, too slow for now
TEST_OUT = ROOT / "data" / "pages_golden_raw"

for pdf in sorted((ROOT / "data" / "pdfs_golden").glob("*.pdf")):
    if pdf.name in SKIP:
        continue
    out, what = extract_pdf(pdf, out_dir=TEST_OUT)
    print(pdf.name, "->", what)