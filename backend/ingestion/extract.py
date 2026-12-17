"""PDF -> page records with word boxes. Uses the text layer, or Tesseract (LSTM) OCR for scans."""
import os

import fitz  # PyMuPDF

OCR_DPI = 300


def _ocr_words(page):
    import pytesseract
    from PIL import Image
    pix = page.get_pixmap(dpi=OCR_DPI)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    d = pytesseract.image_to_data(img, lang="mar+eng", output_type=pytesseract.Output.DICT)
    s = 72 / OCR_DPI                                  # pixels -> PDF points
    return [{"text": t, "conf": float(d["conf"][i]),
             "x0": d["left"][i] * s, "y0": d["top"][i] * s,
             "x1": (d["left"][i] + d["width"][i]) * s,
             "y1": (d["top"][i] + d["height"][i]) * s}
            for i, t in enumerate(d["text"]) if t.strip()]


def extract_pdf(path, gr_id):
    force = os.getenv("GR_FORCE_OCR") == "1"          # to OCR English pages too
    records = []
    with fitz.open(path) as doc:
        for n, page in enumerate(doc, 1):
            words = [{"text": w[4], "x0": w[0], "y0": w[1], "x1": w[2], "y1": w[3]}
                     for w in page.get_text("words")]
            text = " ".join(w["text"] for w in words)
            source, conf = "text", None
            # Marathi text layers in GR PDFs are often corrupted yet look valid, so OCR them
            marathi = any("\u0900" <= c <= "\u097f" for c in text)
            if force or marathi or len(text) < 50 or "\ufffd" in text:
                words, source = _ocr_words(page), "ocr"
                text = " ".join(w["text"] for w in words)
                good = [w["conf"] for w in words if w["conf"] >= 0]
                conf = round(sum(good) / len(good), 1) if good else 0.0
            deva = sum("\u0900" <= c <= "\u097f" for c in text)
            records.append({"gr_id": gr_id, "page": n, "text": text, "words": words,
                            "source": source, "ocr_confidence": conf,
                            "language": "mr" if deva > 0.3 * len(text) else "en",
                            "page_width": page.rect.width, "page_height": page.rect.height})
    return records