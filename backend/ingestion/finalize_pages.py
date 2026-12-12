import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OCR_DIR = ROOT / "data" / "pages_ocr"
FINAL_DIR = ROOT / "data" / "pages_final"
WORDS_DIR = ROOT / "data" / "words"
REPORT = ROOT / "data" / "ocr_report.csv"
FINAL_DIR.mkdir(parents=True, exist_ok=True)
WORDS_DIR.mkdir(parents=True, exist_ok=True)

LOW_CONF = 60       # below this, a person should look at the page
MIN_CHARS = 30      # almost empty page


def main():
    rows, total, review, confs = [], 0, 0, []
    for f in sorted(OCR_DIR.glob("*.json")):
        pages = json.loads(f.read_text(encoding="utf-8"))
        final, words = [], {}
        for p in pages:
            conf = p["ocr_confidence"]
            needs_review = (conf is None or conf < LOW_CONF
                            or len(p["text"].strip()) < MIN_CHARS)
            final.append({
                "gr_id": p["gr_id"],
                "page": p["page"],
                "text": p["text"],
                "source": "ocr",
                "language": p["language"],
                "ocr_confidence": conf,
                "needs_review": needs_review,
            })
            words[str(p["page"])] = {
                "width": p["page_width"],
                "height": p["page_height"],
                "words": p["words"],
            }
            rows.append([p["gr_id"], p["page"], conf, len(p["text"]), needs_review])
            total += 1
            review += needs_review
            if conf is not None:
                confs.append(conf)

        (FINAL_DIR / f.name).write_text(
            json.dumps(final, ensure_ascii=False, indent=2), encoding="utf-8")
        (WORDS_DIR / f.name).write_text(
            json.dumps({"gr_id": f.stem, "pages": words}, ensure_ascii=False),
            encoding="utf-8")

    with open(REPORT, "w", newline="", encoding="utf-8") as out:
        w = csv.writer(out)
        w.writerow(["gr_id", "page", "ocr_confidence", "chars", "needs_review"])
        w.writerows(rows)

    avg = sum(confs) / len(confs) if confs else 0
    print(f"GRs: {len(list(OCR_DIR.glob('*.json')))}")
    print(f"Pages: {total}")
    print(f"Average OCR confidence: {avg:.1f}")
    print(f"Pages needing review (conf < {LOW_CONF} or almost empty): {review}")
    print(f"Written: {FINAL_DIR}, {WORDS_DIR}, {REPORT}")


if __name__ == "__main__":
    main()