"""Merge Onkar's per-GR page files into the shared page store.

Input : data/pages/raw/<gr_id>.json   (list of page records, with word boxes)
Output: data/pages/pages.json         (page records in the agreed format)
        data/pages/words.json         ({gr_id: {page: [word boxes]}} - for highlighting)

Run from backend/:  python -m ingestion.load_pages [raw_dir]
"""
import json
import sys
from pathlib import Path

from config import PAGES_FILE, RAW_PAGES_DIR, WORDS_FILE

PAGE_KEYS = ("gr_id", "page", "text", "source", "language", "ocr_confidence",
             "page_width", "page_height")


def merge_raw_pages(raw_dir=RAW_PAGES_DIR):
    pages, words = [], {}
    for path in sorted(Path(raw_dir).glob("*.json")):
        for rec in json.loads(path.read_text(encoding="utf-8")):
            gr_id = str(rec["gr_id"])
            pages.append({k: rec.get(k) for k in PAGE_KEYS} | {"gr_id": gr_id})
            if rec.get("words"):
                words.setdefault(gr_id, {})[str(rec["page"])] = rec["words"]
    pages.sort(key=lambda p: (p["gr_id"], p["page"]))
    return pages, words


def write_page_store(pages, words, pages_file=PAGES_FILE, words_file=WORDS_FILE):
    pages_file, words_file = Path(pages_file), Path(words_file)
    pages_file.parent.mkdir(parents=True, exist_ok=True)
    pages_file.write_text(json.dumps(pages, ensure_ascii=False, indent=1), encoding="utf-8")
    words_file.write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")


def load_page_store(pages_file=PAGES_FILE, words_file=WORDS_FILE):
    pages = json.loads(Path(pages_file).read_text(encoding="utf-8"))
    wf = Path(words_file)
    words = json.loads(wf.read_text(encoding="utf-8")) if wf.exists() else {}
    return pages, words


if __name__ == "__main__":
    raw = sys.argv[1] if len(sys.argv) > 1 else RAW_PAGES_DIR
    p, w = merge_raw_pages(raw)
    write_page_store(p, w)
    print(f"{len(p)} pages from {len({x['gr_id'] for x in p})} GRs -> {PAGES_FILE}")
