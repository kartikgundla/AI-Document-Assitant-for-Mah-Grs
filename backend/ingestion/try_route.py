from pathlib import Path

import pymupdf

from ingestion.extract import choose_route

ROOT = Path(__file__).resolve().parents[2]

for pdf in sorted((ROOT / "data" / "pdfs_golden").glob("*.pdf")):
    route, reason = choose_route(pymupdf.open(pdf), pdf.stem)
    print(pdf.name, "->", route.upper(), "|", reason)