from pathlib import Path

from ingestion.clean import clean_pages
from ingestion.load_pages import merge_raw_pages

ROOT = Path(__file__).resolve().parents[2]
raw_dir = ROOT / "data" / "pages_golden_raw"

pages, words = merge_raw_pages(raw_dir)
print("pages merged:", len(pages))
print("PDFs with word boxes:", len(words))

cleaned = clean_pages(pages, words)
print("pages after clean:", len(cleaned))

for p in cleaned:
    print(p["gr_id"], "p", p["page"], "|", p["source"], "|", len(p["text"]), "chars")