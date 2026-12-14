"""Configuration for the document ingestion pipeline."""

import os
from pathlib import Path


TESSERACT_CMD = os.getenv("TESSERACT_CMD", "C:/Program Files/Tesseract-OCR/tesseract.exe")
OCR_DPI = int(os.getenv("OCR_DPI", "350"))
OCR_LANG = os.getenv("OCR_LANG", "mar+eng")
OCR_MIN_CONFIDENCE = float(os.getenv("OCR_MIN_CONFIDENCE", "62"))
OCR_PSM_MODES = (3, 6, 11)
DEPARTMENT = os.getenv("GR_DEPARTMENT", "Higher and Technical Education Department")
