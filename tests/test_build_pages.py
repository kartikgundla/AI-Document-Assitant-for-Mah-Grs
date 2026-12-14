"""Tests for ingestion/build_pages.py and ingestion/header_parser.py (no PDFs, no network)."""
import json

from ingestion.build_pages import build_pages
from ingestion.header_parser import build_register, date_from_gr_id, parse_gr_number


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_build_pages_swaps_in_ocr_and_drops_helper_fields(tmp_path):
    text, ocr = tmp_path / "pages", tmp_path / "pages_ocr"
    _write(text / "G1.json", [
        {"gr_id": "G1", "page": 1, "text": "ok", "source": "text", "language": "mr", "ocr_confidence": None, "needs_ocr": False, "ocr_reason": ""},
        {"gr_id": "G1", "page": 2, "text": "", "source": "text", "language": "mr", "ocr_confidence": None, "needs_ocr": True, "ocr_reason": "empty_or_scanned"},
        {"gr_id": "G1", "page": 3, "text": "", "source": "text", "language": "mr", "ocr_confidence": None, "needs_ocr": True, "ocr_reason": "empty_or_scanned"},
    ])
    _write(ocr / "G1.json", [{"gr_id": "G1", "page": 2, "text": "scanned", "source": "ocr", "language": "mr", "ocr_confidence": 80.0, "words": []}])
    out = text / "pages.json"
    report = build_pages(text, ocr, tmp_path / "pdfs", out, with_words=False)
    pages = json.loads(out.read_text(encoding="utf-8"))
    assert [p["page"] for p in pages] == [1, 2, 3]
    assert pages[1]["source"] == "ocr" and pages[1]["text"] == "scanned"
    assert all("needs_ocr" not in p and "ocr_reason" not in p for p in pages)
    assert all(p["source_pdf"] == "data/pdfs/G1.pdf" for p in pages)
    assert report["ocr_pages_used"] == 1 and report["ocr_missing"] == ["G1 p3"]


def test_build_pages_does_not_read_its_own_output(tmp_path):
    text = tmp_path / "pages"
    _write(text / "G1.json", [{"gr_id": "G1", "page": 1, "text": "ok", "source": "text", "language": "en", "ocr_confidence": None}])
    out = text / "pages.json"
    build_pages(text, tmp_path / "o", tmp_path / "p", out, with_words=False)
    again = build_pages(text, tmp_path / "o", tmp_path / "p", out, with_words=False)
    assert again["grs"] == 1 and again["pages"] == 1


def test_date_from_gr_id():
    assert date_from_gr_id("201801011619226708") == "2018-01-01"
    assert date_from_gr_id("20181301161922") is None
    assert date_from_gr_id("abc") is None


def test_parse_gr_number_handles_garbled_heading_and_ignores_references():
    heading = "महाराष्ट्र शासन\nशासि आदेश क्रमांक : बदली-4318/प्र.क्र. 88/18/तांवश-7\nवाचा : 1) शासन निर्णय क्र. ABC-1"
    assert parse_gr_number(heading) == "बदली-4318/प्र.क्र. 88/18/तांवश-7"
    assert parse_gr_number("शासन निर्णय क्र. टीईएम-2018/प्र.क्र. 210/तांणश-4") == "टीईएम-2018/प्र.क्र. 210/तांणश-4"
    assert parse_gr_number("संदर्भ :- 1) शासन निर्णय क्र. X-1") is None
    assert parse_gr_number("Government Resolution No. 123/2024") == "123/2024"


def test_build_register_uses_manifest_and_leaves_unknowns_null():
    pages = [{"gr_id": "202401011234567890", "page": 1, "text": "nothing useful here", "language": "en"},
             {"gr_id": "202401011234567890", "page": 2, "text": "x", "language": "en"}]
    reg = build_register(pages, {"202401011234567890": {"department": "Higher_and_Technical_Education_Department"}})
    r = reg[0]
    assert r["gr_date"] == "2024-01-01" and r["num_pages"] == 2
    assert r["department"] == "Higher and Technical Education Department"
    assert r["gr_number"] is None and r["subject"] is None and r["source_url"] is None


def test_build_pages_prefers_good_ocr_over_garbled_text_layer(tmp_path):
    text, ocr = tmp_path / "pages", tmp_path / "pages_ocr"
    base = {"gr_id": "G2", "source": "text", "language": "mr", "ocr_confidence": None, "needs_ocr": False, "ocr_reason": ""}
    _write(text / "G2.json", [{**base, "page": 1, "text": "शासि"}, {**base, "page": 2, "text": "शासि"}])
    _write(ocr / "G2.json", [
        {"gr_id": "G2", "page": 1, "text": "शासन", "source": "ocr", "language": "mr", "ocr_confidence": 90.0, "words": []},
        {"gr_id": "G2", "page": 2, "text": "noisy", "source": "ocr", "language": "mr", "ocr_confidence": 40.0, "words": []},
    ])
    out = text / "pages.json"
    build_pages(text, ocr, tmp_path / "pdfs", out, with_words=False)
    pages = json.loads(out.read_text(encoding="utf-8"))
    assert pages[0]["text"] == "शासन" and pages[0]["source"] == "ocr"        # good OCR wins
    assert pages[1]["text"] == "शासि" and pages[1]["source"] == "text"       # low-confidence OCR does not
    build_pages(text, ocr, tmp_path / "pdfs", out, with_words=False, prefer_ocr=False)
    assert json.loads(out.read_text(encoding="utf-8"))[0]["source"] == "text"  # old behaviour