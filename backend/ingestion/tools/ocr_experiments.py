import re
import time

import pymupdf
import pytesseract
from PIL import Image, ImageFilter, ImageOps

from ingestion import ocr  # importing this sets the Tesseract path for us
from ingestion.measure_cer import PDF_DIR, TRUTH_DIR, cer

import sys
STEM = sys.argv[1]
reference = (TRUTH_DIR / f"{STEM}__p1.txt").read_text(encoding="utf-8")

DPI, LANG, CONFIG = 500, "mar", "--psm 6"
OUT = TRUTH_DIR.parent / "ocr_experiments"
OUT.mkdir(exist_ok=True)


def gray(img):
    return img.convert("L")


def binarize(img, t):
    """Every pixel brighter than t becomes white, the rest black."""
    return gray(img).point(lambda p: 255 if p > t else 0)


def denoise(img, size):
    """Median filter: replaces each pixel by the middle value of its neighbours,
    which wipes out tiny specks but keeps larger strokes."""
    return gray(img).filter(ImageFilter.MedianFilter(size))


def crop_sides(img, frac=0.04):
    w, h = img.size
    return img.crop((int(w * frac), 0, int(w * (1 - frac)), h))


VARIANTS = [
    ("plain",                     lambda im: im),
    ("autocontrast",              lambda im: ImageOps.autocontrast(gray(im))),
    ("binarize 160",              lambda im: binarize(im, 160)),
    ("denoise3 + binarize 160",   lambda im: binarize(denoise(im, 3), 160)),
    ("denoise5 + binarize 160",   lambda im: binarize(denoise(im, 5), 160)),
    ("crop + denoise3 + bin 160", lambda im: binarize(denoise(crop_sides(im), 3), 160)),
    ("denoise5 only",            lambda im: denoise(im, 5)),
    ("denoise7 + binarize 160",  lambda im: binarize(denoise(im, 7), 160)),
]

with pymupdf.open(PDF_DIR / f"{STEM}.pdf") as doc:
    pix = doc[0].get_pixmap(dpi=DPI)
    original = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

for name, prepare in VARIANTS:
    start = time.time()
    img = prepare(original)
    text = pytesseract.image_to_string(img, lang=LANG, config=CONFIG)
    secs = time.time() - start
    slug = STEM + "_" + re.sub(r"[^a-z0-9]+", "_", name.lower())
    img.save(OUT / f"{slug}.png")
    (OUT / f"{slug}.txt").write_text(text, encoding="utf-8")
    print(f"{name:27} CER = {cer(reference, text):.1%}  {secs:3.0f}s")