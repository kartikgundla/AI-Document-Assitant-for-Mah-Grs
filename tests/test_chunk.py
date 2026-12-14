"""Tests for backend/ingestion/chunk.py using synthetic page records."""
import json
from pathlib import Path

import pytest

from ingestion.chunk import ChunkConfig, PageRecordError, _build_units, chunk_page, chunk_pages, make_chunk_id
from ingestion.normalise import prepare_text

SAMPLES = Path(__file__).resolve().parents[1] / "data" / "samples" / "synthetic_pages.json"
SMALL = ChunkConfig(min_tokens=8, target_tokens=12, max_tokens=18, overlap_tokens=4)
SCHEMA = {"chunk_id", "gr_id", "page", "text", "char_start", "char_end", "bbox", "bbox_xywh", "source_pdf"}


def sentences(n, words=5, prefix="Sentence"):
    return " ".join(f"{prefix} {i} " + " ".join(f"w{j}" for j in range(words - 2)) + "." for i in range(n))


def page(text, gr="G1", n=1, **extra):
    return {"gr_id": gr, "page": n, "text": text, **extra}


def load_samples():
    return json.loads(SAMPLES.read_text(encoding="utf-8"))


# ------------------------------------------------------------------ config
@pytest.mark.parametrize("kw", [dict(min_tokens=0), dict(min_tokens=500), dict(max_tokens=100), dict(overlap_tokens=-1), dict(overlap_tokens=350)])
def test_invalid_config_rejected(kw):
    with pytest.raises(ValueError):
        ChunkConfig(**kw)


def test_default_config_matches_documented_ranges():
    c = ChunkConfig()
    assert 250 <= c.target_tokens <= 450 and c.max_tokens == 450 and 40 <= c.overlap_tokens <= 60


# ------------------------------------------------------------------ empty / short / invalid
@pytest.mark.parametrize("text", [None, "", "   ", "\n\n \n", "\u200b"])
def test_empty_pages_give_no_chunks(text):
    assert chunk_page(page(text), SMALL) == []


def test_short_page_is_one_chunk_with_full_schema():
    (c,) = chunk_page(page("हा एक छोटा मजकूर आहे।", source_pdf="synthetic/G1.pdf"), SMALL)
    assert set(c) == SCHEMA
    assert c["text"] == "हा एक छोटा मजकूर आहे।"
    assert (c["char_start"], c["char_end"]) == (0, len(c["text"]))


@pytest.mark.parametrize(
    "rec",
    [None, "x", {"page": 1, "text": "a"}, {"gr_id": "", "page": 1}, {"gr_id": "G", "page": 0}, {"gr_id": "G", "page": -2}, {"gr_id": "G", "page": "1"}, {"gr_id": "G", "page": True}, {"gr_id": "G", "page": 1.0}, {"gr_id": "G", "page": 1, "text": 5}],
)
def test_invalid_page_records_raise(rec):
    with pytest.raises(PageRecordError):
        chunk_page(rec, SMALL)


# ------------------------------------------------------------------ ids / metadata
def test_chunk_id_format_and_stability():
    assert make_chunk_id("202401011234567890", 3, 1) == "202401011234567890_p3_c1"
    rec = page(sentences(30), gr="GR9", n=3)
    a, b = chunk_page(rec, SMALL), chunk_page(rec, SMALL)
    assert [c["chunk_id"] for c in a] == [c["chunk_id"] for c in b]
    assert [c["chunk_id"] for c in a] == [f"GR9_p3_c{i}" for i in range(1, len(a) + 1)]
    assert len(a) > 2


def test_chunk_ids_unique_across_pages_and_grs():
    pages = [page(sentences(30), gr=g, n=n) for g in ("A", "B") for n in (1, 2)]
    ids = [c["chunk_id"] for c in chunk_pages(pages, SMALL)]
    assert len(ids) == len(set(ids))


def test_metadata_is_preserved():
    c = chunk_page(page("Some text here.", gr=202401, n=4, source_pdf="data/pdfs/x.pdf"), SMALL)[0]
    assert (c["gr_id"], c["page"], c["source_pdf"]) == ("202401", 4, "data/pdfs/x.pdf")
    assert chunk_page(page("t", pdf_path="p.pdf"), SMALL)[0]["source_pdf"] == "p.pdf"
    assert chunk_page(page("t"), SMALL)[0]["source_pdf"] is None
    assert chunk_page(page("t", source_pdf=5), SMALL)[0]["source_pdf"] is None


# ------------------------------------------------------------------ page boundaries / offsets
def test_chunks_never_cross_pages():
    pages = [page(sentences(12, prefix="Alpha"), n=1), page(sentences(12, prefix="Beta"), n=2), page(sentences(12, prefix="Gamma"), gr="G2", n=1)]
    chunks = chunk_pages(pages, SMALL)
    marks = {("G1", 1): "Alpha", ("G1", 2): "Beta", ("G2", 1): "Gamma"}
    assert {(c["gr_id"], c["page"]) for c in chunks} == set(marks)
    for c in chunks:
        other = [m for k, m in marks.items() if k != (c["gr_id"], c["page"])]
        assert marks[(c["gr_id"], c["page"])] in c["text"]
        assert not any(m in c["text"] for m in other)


def test_text_equals_prepared_page_slice_for_every_chunk_in_dataset():
    for rec in load_samples():
        prepared = prepare_text(rec["text"])
        for c in chunk_page(rec):
            assert c["text"] == prepared[c["char_start"] : c["char_end"]]
            assert c["text"] == c["text"].strip() and c["text"]


def test_chunks_cover_the_page_text_in_order():
    rec = page(sentences(40), n=2)
    prepared = prepare_text(rec["text"])
    chunks = chunk_page(rec, SMALL)
    assert chunks[0]["char_start"] == 0 and chunks[-1]["char_end"] == len(prepared)
    for a, b in zip(chunks, chunks[1:]):
        assert b["char_start"] > a["char_start"] and b["char_end"] > a["char_end"]
        assert b["char_start"] <= a["char_end"]  # no gap


def test_chunk_text_is_cleaned_and_nfc_normalised():
    (c,) = chunk_page(page("a\u00a0\u00a0b\r\n\u095c"), SMALL)
    assert c["text"] == "a b\n\u0921\u093c"


# ------------------------------------------------------------------ size / overlap / boundaries
def test_no_chunk_exceeds_max_tokens_and_cuts_are_on_word_boundaries():
    rec = page(sentences(60, words=7))
    prepared = prepare_text(rec["text"])
    for c in chunk_page(rec, SMALL):
        assert len(c["text"].split()) <= SMALL.max_tokens
        assert c["char_start"] == 0 or prepared[c["char_start"] - 1].isspace()
        assert c["char_end"] == len(prepared) or prepared[c["char_end"]].isspace()


def test_overlap_is_applied_and_bounded():
    chunks = chunk_page(page(sentences(60, words=7)), ChunkConfig(min_tokens=8, target_tokens=20, max_tokens=30, overlap_tokens=10))
    assert len(chunks) > 3
    for a, b in zip(chunks, chunks[1:]):
        overlap = a["char_end"] - b["char_start"]
        assert overlap > 0
        assert 0 < len(a["text"][-overlap:].split()) <= 10
        assert b["text"].startswith(a["text"][-overlap:])


def test_zero_overlap_gives_disjoint_chunks():
    chunks = chunk_page(page(sentences(40)), ChunkConfig(min_tokens=8, target_tokens=12, max_tokens=18, overlap_tokens=0))
    for a, b in zip(chunks, chunks[1:]):
        assert b["char_start"] >= a["char_end"]


def test_prefers_sentence_boundaries():
    chunks = chunk_page(page(sentences(50, words=5)), SMALL)
    for c in chunks[:-1]:
        assert c["text"].endswith(".")


def test_prefers_paragraph_boundaries_once_min_size_reached():
    para = sentences(3, words=5)  # 15 tokens
    chunks = chunk_page(page(f"{para}\n\n{para}\n\n{para}"), ChunkConfig(min_tokens=10, target_tokens=40, max_tokens=60, overlap_tokens=0))
    assert len(chunks) == 3 and all("\n\n" not in c["text"] for c in chunks)


def test_single_overlong_sentence_is_split_on_word_boundaries():
    long_sentence = " ".join(f"w{i}" for i in range(100)) + "."
    chunks = chunk_page(page(long_sentence), SMALL)
    assert len(chunks) > 3
    assert all(len(c["text"].split()) <= SMALL.max_tokens for c in chunks)
    assert chunks[0]["text"].startswith("w0 ") and chunks[-1]["text"].endswith("w99.")


@pytest.mark.parametrize(
    "text,expected",
    [
        ("एक वाक्य। दुसरे वाक्य॥ तिसरे?", 3),
        ("It ended. Another one! Third?", 3),
        ("Rs. 500 paid under No. 5 of 2024. Next sentence.", 2),
        ("क्र. १२३ नुसार निधी. पुढील वाक्य.", 2),
        ("Dated 12.03.2024 only", 1),
        ("हा निर्णय लागू आहे. पुढील वाक्य आहे.", 2),
        ("It is so. Next one is fine.", 2),
        ("1. First item 2. Second item", 1),
        ("(१) पहिले\n(२) दुसरे\n(३) तिसरे", 3),
    ],
)
def test_sentence_splitting(text, expected):
    assert len(_build_units(text, SMALL)) == expected


def test_default_config_on_long_synthetic_page_respects_documented_limits():
    rec = next(r for r in load_samples() if r["gr_id"] == "SYNTH0002" and r["page"] == 2)
    chunks = chunk_page(rec)
    assert len(chunks) >= 2
    for c in chunks:
        assert len(c["text"].split()) <= 450
    for a, b in zip(chunks, chunks[1:]):
        assert 0 < len(b["text"][: a["char_end"] - b["char_start"]].split()) <= 50


# ------------------------------------------------------------------ bounding boxes
def test_bbox_is_null_when_no_coordinates_supplied():
    assert all(c["bbox"] is None for c in chunk_page(page(sentences(30)), SMALL))


def test_bbox_is_union_of_the_chunks_word_boxes():
    text = "aa bb\ncc dd"
    words = [{"text": t, "x0": x, "y0": y, "x1": x + 10, "y1": y + 10} for t, x, y in [("aa", 0, 0), ("bb", 12, 0), ("cc", 0, 20), ("dd", 12, 20)]]
    (c,) = chunk_page(page(text, words=words), SMALL)
    assert c["bbox"] == {"x0": 0.0, "y0": 0.0, "x1": 22.0, "y1": 30.0}


def test_each_chunk_gets_only_its_own_words_box():
    lines = [f"l{i}a l{i}b l{i}c l{i}d." for i in range(10)]
    text = "\n".join(lines)
    words = [{"text": w, "x0": 10 + 20 * k, "y0": 100 * i, "x1": 25 + 20 * k, "y1": 100 * i + 10} for i, line in enumerate(lines) for k, w in enumerate(line.split())]
    chunks = chunk_page(page(text, words=words), ChunkConfig(min_tokens=4, target_tokens=8, max_tokens=12, overlap_tokens=0))
    assert len(chunks) >= 3
    assert chunks[0]["bbox"]["y0"] == 0.0 and chunks[-1]["bbox"]["y1"] == 910.0
    assert chunks[0]["bbox"]["y1"] < chunks[-1]["bbox"]["y0"]


def test_invalid_or_unmatched_word_boxes_never_create_a_box():
    words = [{"text": "aa", "x0": 5, "y0": 0, "x1": 1, "y1": 3}, {"text": "zzz", "x0": 0, "y0": 0, "x1": 1, "y1": 1}]
    stats = {}
    (c,) = chunk_page(page("aa bb", words=words), SMALL, stats=stats)
    assert c["bbox"] is None
    assert stats == {"words": 2, "words_invalid_box": 1, "words_unmatched": 1}


def test_synthetic_dataset_chunk_boxes_stay_on_their_page_text():
    rec = next(r for r in load_samples() if r["gr_id"] == "SYNTH0001" and r["page"] == 1)
    chunks = chunk_page(rec)
    assert all(c["bbox"] is not None for c in chunks)
    ys = [w["y0"] for w in rec["words"]]
    assert chunks[0]["bbox"]["y0"] == min(ys)


# ------------------------------------------------------------------ frontend box (bbox_xywh)
def test_bbox_xywh_is_null_when_no_coordinates_supplied():
    assert all(c["bbox_xywh"] is None for c in chunk_page(page(sentences(30)), SMALL))


def test_bbox_xywh_matches_canonical_bbox_and_keeps_one_based_page():
    text = "aa bb\ncc dd"
    words = [{"text": t, "x0": x, "y0": y, "x1": x + 10, "y1": y + 10} for t, x, y in [("aa", 0, 0), ("bb", 12, 0), ("cc", 0, 20), ("dd", 12, 20)]]
    (c,) = chunk_page(page(text, n=7, words=words), SMALL)
    assert c["bbox"] == {"x0": 0.0, "y0": 0.0, "x1": 22.0, "y1": 30.0}  # canonical format unchanged
    assert c["bbox_xywh"] == {"page": 7, "x": 0.0, "y": 0.0, "width": 22.0, "height": 30.0}
    assert c["page"] == 7 and c["bbox_xywh"]["page"] == c["page"]


def test_bbox_xywh_is_not_shifted_by_origin_and_uses_supplied_numbers_only():
    words = [{"text": "aa", "x0": 72.5, "y0": 310.25, "x1": 110.5, "y1": 328.0}]
    (c,) = chunk_page(page("aa", words=words), SMALL)
    b = c["bbox_xywh"]
    assert (b["x"], b["y"]) == (72.5, 310.25)  # top-left origin: x/y are the top-left corner
    assert b["width"] == pytest.approx(38.0) and b["height"] == pytest.approx(17.75)
    assert b["x"] + b["width"] == pytest.approx(c["bbox"]["x1"]) and b["y"] + b["height"] == pytest.approx(c["bbox"]["y1"])


def test_bbox_xywh_is_null_exactly_when_bbox_is_null_for_bad_words():
    words = [{"text": "aa", "x0": 5, "y0": 0, "x1": 1, "y1": 3}, {"text": "zzz", "x0": 0, "y0": 0, "x1": 1, "y1": 1}]
    (c,) = chunk_page(page("aa bb", words=words), SMALL)
    assert c["bbox"] is None and c["bbox_xywh"] is None


def test_bbox_xywh_agrees_with_bbox_for_every_chunk_in_dataset():
    from ingestion.bbox import from_xywh

    seen = 0
    for rec in load_samples():
        for c in chunk_page(rec):
            assert (c["bbox"] is None) == (c["bbox_xywh"] is None)
            if c["bbox"] is None:
                continue
            seen += 1
            xywh = dict(c["bbox_xywh"])
            assert xywh.pop("page") == c["page"] >= 1
            back = from_xywh(xywh)
            assert all(back[k] == pytest.approx(c["bbox"][k]) for k in back)
    assert seen > 0
