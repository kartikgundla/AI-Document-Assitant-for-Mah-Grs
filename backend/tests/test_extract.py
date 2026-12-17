"""Tests for ingestion.extract.  Run from backend/:  python -m pytest tests/test_extract.py -v

Tests that need the golden PDFs are skipped on a machine that doesn't have data/pdfs_golden.
"""
from pathlib import Path

import pymupdf
import pytest

from ingestion.clean import clean_pages
from ingestion.extract import (
    ExtractionError, choose_route, extract_pdf, text_layer_ok, text_layer_page,
)
from ingestion.load_pages import merge_raw_pages
from ingestion.ocr import detect_language, ocr_page

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = ROOT / "data" / "pdfs_golden"

needs_golden = pytest.mark.skipif(not GOLDEN.exists(), reason="data/pdfs_golden not on this machine")

CLEAN_WORDS = ["महाराष्ट्र", "शासन", "निर्णय"] * 15      # 45 words, none starting with a vowel sign


# --- the doorman, no PDFs needed -------------------------------------------------

def test_scan_has_too_few_words():
    ok, reason = text_layer_ok(["शासन"] * 5)
    assert not ok and "too few" in reason


def test_clean_text_layer_is_kept():
    ok, _ = text_layer_ok(CLEAN_WORDS)
    assert ok


def test_broken_text_layer_is_rejected():
    broken = CLEAN_WORDS + ["ुंबई", "िोरण,", "ि"]          # 3 of 48 start with a vowel sign
    ok, reason = text_layer_ok(broken)
    assert not ok and "broken" in reason


# --- failure handling ------------------------------------------------------------

def test_bad_pdf_raises_and_leaves_nothing(tmp_path):
    bad = tmp_path / "bad.pdf"
    bad.write_text("this is not a pdf")
    out_dir = tmp_path / "out"
    with pytest.raises(ExtractionError):
        extract_pdf(bad, out_dir=out_dir)
    leftovers = list(out_dir.glob("*")) if out_dir.exists() else []
    assert leftovers == []


# --- real PDFs -------------------------------------------------------------------

EXPECTED_ROUTE = {
    "20070426142647001": "ocr",
    "20070504131955001": "ocr",
    "20101222172932001": "ocr",
    "201407101629520208": "ocr",
    "202109031255554008": "ocr",     # broken text layer, 3.2%
    "202612161524290308": "ocr",     # broken text layer, 8.7%
    "clean_test": "text",
}


@needs_golden
@pytest.mark.parametrize("stem, route", EXPECTED_ROUTE.items())
def test_router_on_golden_pdfs(stem, route):
    pdf = GOLDEN / f"{stem}.pdf"
    if not pdf.exists():
        pytest.skip(f"{pdf.name} not on this machine")
    with pymupdf.open(pdf) as doc:
        assert choose_route(doc, stem)[0] == route


@needs_golden
def test_text_and_ocr_records_have_same_keys():
    pdf = GOLDEN / "clean_test.pdf"
    with pymupdf.open(pdf) as doc:
        a = text_layer_page(doc[0], pdf.stem, 1)
        b = ocr_page(doc[0], pdf.stem, 1)
    assert set(a) == set(b)


@needs_golden
def test_extract_skips_finished_and_mahi_accepts_output(tmp_path):
    pdf = GOLDEN / "clean_test.pdf"
    _, what = extract_pdf(pdf, out_dir=tmp_path)
    assert what.startswith("text")
    _, again = extract_pdf(pdf, out_dir=tmp_path)
    assert again.startswith("skipped")

    pages, words = merge_raw_pages(tmp_path)
    cleaned = clean_pages(pages, words)
    assert len(cleaned) == len(pages) > 0

@needs_golden
@pytest.mark.parametrize("stem, lang", [
    ("20070426142647001", "eng"),    # 1989 English notification
    ("20101222172932001", "mar"),
    ("clean_test", "mar"),
])
def test_language_detection(stem, lang):
    with pymupdf.open(GOLDEN / f"{stem}.pdf") as doc:
        assert detect_language(doc[0])[0] == lang