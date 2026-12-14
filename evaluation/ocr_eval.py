"""Compare OCR pages with a trusted reference page store."""
import argparse
import json
import re
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def normalise(value):
    return re.sub(r"\s+", "", value or "").casefold()


def load_pages(directory):
    result = {}
    for path in Path(directory).glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = [data]
        for page in data:
            result[(str(page["gr_id"]), int(page["page"]))] = page.get("text", "")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference", default=str(ROOT / "data" / "pages"))
    parser.add_argument("--ocr", default=str(ROOT / "data" / "pages_ocr"))
    parser.add_argument("--min-agreement", type=float, default=0.85)
    args = parser.parse_args()
    reference, ocr = load_pages(args.reference), load_pages(args.ocr)
    if not reference:
        raise SystemExit("No reference pages found; provide --reference with trusted text.")
    scores, missing = [], []
    for key, expected in reference.items():
        actual = ocr.get(key)
        if actual is None:
            missing.append(key)
        else:
            scores.append((key, SequenceMatcher(None, normalise(expected), normalise(actual)).ratio()))
    average = sum(score for _, score in scores) / max(len(scores), 1)
    flagged = [(key, score) for key, score in scores if score < args.min_agreement]
    print(f"Reference pages: {len(reference)}\nOCR pages: {len(ocr)}\nCompared: {len(scores)}")
    print(f"Missing OCR pages: {len(missing)}\nAverage agreement: {average:.3f}")
    print(f"Flagged (<{args.min_agreement:.2f}): {len(flagged)}")
    for (gr_id, page), score in sorted(flagged, key=lambda item: item[1])[:20]:
        print(f"{gr_id} p{page}: {score:.3f}")
    return 1 if missing or flagged else 0


if __name__ == "__main__":
    raise SystemExit(main())
