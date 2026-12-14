"""Build the canonical page store consumed by the downstream pipeline."""
import json
from pathlib import Path

if __package__:
    from .normalise import clean_text
else:
    from normalise import clean_text

ROOT = Path(__file__).resolve().parents[2]
OCR_DIR = ROOT / "data" / "pages_ocr"
OUT = ROOT / "data" / "pages" / "pages.json"
QUALITY = ROOT / "data" / "pages" / "low_confidence_pages.json"
MIN_CONFIDENCE = 70.0


def build_pages():
    pages, low_confidence = [], []
    for source in sorted(OCR_DIR.glob("*.json")):
        for record in json.loads(source.read_text(encoding="utf-8")):
            item = {
                "gr_id": str(record["gr_id"]), "page": int(record["page"]),
                "text": clean_text(record.get("text", "")),
                "source": record.get("source", "ocr"),
                "language": record.get("language", "mr"),
                "ocr_confidence": record.get("ocr_confidence"),
            }
            for key in ("words", "tables", "page_width", "page_height"):
                if key in record:
                    item[key] = record[key]
            pages.append(item)
            confidence = item["ocr_confidence"]
            if confidence is not None and confidence < MIN_CONFIDENCE:
                low_confidence.append({"gr_id": item["gr_id"], "page": item["page"],
                                       "ocr_confidence": confidence})
    pages.sort(key=lambda item: (item["gr_id"], item["page"]))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    by_gr = {}
    for item in pages:
        by_gr.setdefault(item["gr_id"], []).append(item)
    for gr_id, records in by_gr.items():
        (OUT.parent / f"{gr_id}.json").write_text(
            json.dumps(records, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    OUT.write_text(json.dumps(pages, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    QUALITY.write_text(json.dumps(low_confidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Pages written: {len(pages)} -> {OUT}")
    print(f"Low-confidence pages: {len(low_confidence)} -> {QUALITY}")
    return pages


if __name__ == "__main__":
    build_pages()
