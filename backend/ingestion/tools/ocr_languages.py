import re

import pymupdf
import pytesseract
from PIL import Image, ImageFilter
from pytesseract import Output

from ingestion import ocr  # importing this sets the Tesseract path for us
from ingestion.tools.measure_cer import PDF_DIR, TRUTH_DIR

STEM = "20070426142647001"
OUT = TRUTH_DIR.parent / "ocr_experiments"
OUT.mkdir(exist_ok=True)

with pymupdf.open(PDF_DIR / f"{STEM}.pdf") as doc:
    pix = doc[0].get_pixmap(dpi=500)
gray = Image.frombytes("RGB", (pix.width, pix.height), pix.samples).convert("L")
filtered = gray.filter(ImageFilter.MedianFilter(5))

# (name, language, which image)
RUNS = [
    ("mar (current ocr.py)", "mar",     filtered),
    ("eng",                  "eng",     filtered),
    ("eng+mar",              "eng+mar", filtered),
    ("mar+eng (old)",        "mar+eng", filtered),
    ("eng, no filter",       "eng",     gray),
]

for name, lang, img in RUNS:
    d = pytesseract.image_to_data(img, lang=lang, config="--psm 6", output_type=Output.DICT)
    words = [(w.strip(), float(c)) for w, c in zip(d["text"], d["conf"]) if w.strip() and float(c) >= 0]
    text = " ".join(w for w, _ in words)
    conf = sum(c for _, c in words) / len(words) if words else 0
    latin = len(re.findall(r"[A-Za-z]", text))
    deva = len(re.findall(r"[\u0900-\u097F]", text))
    slug = re.sub(r"[^a-z0-9]+", "_", name.lower())
    (OUT / f"{STEM}_{slug}.txt").write_text(text, encoding="utf-8")
    print(f"{name:22} words={len(words):4}  mean_conf={conf:3.0f}  latin={latin:5}  devanagari={deva:4}")