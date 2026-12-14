"""Tests for backend/ingestion/bbox.py (synthetic coordinates only)."""
import json
import math
from pathlib import Path

import pytest

from ingestion.bbox import (
    BBoxError,
    align_words,
    bbox_for_span,
    from_xywh,
    to_xywh,
    try_bbox,
    union_bboxes,
    validate_bbox,
    words_from_pymupdf,
)
from ingestion.normalise import prepare_text

BOX = {"x0": 72.0, "y0": 310.5, "x1": 410.2, "y1": 328.0}


def test_valid_box_returns_clean_floats_and_ignores_extra_keys():
    out = validate_bbox({"x0": 1, "y0": 2, "x1": 3, "y1": 4, "text": "x"})
    assert out == {"x0": 1.0, "y0": 2.0, "x1": 3.0, "y1": 4.0}
    assert all(isinstance(v, float) for v in out.values())


def test_sequence_form_is_accepted():
    assert validate_bbox((1, 2, 3, 4)) == {"x0": 1.0, "y0": 2.0, "x1": 3.0, "y1": 4.0}


@pytest.mark.parametrize(
    "bad",
    [
        None,
        {},
        {"x0": 1, "y0": 2, "x1": 3},
        {"x0": "1", "y0": 2, "x1": 3, "y1": 4},
        {"x0": True, "y0": 2, "x1": 3, "y1": 4},
        {"x0": float("nan"), "y0": 2, "x1": 3, "y1": 4},
        {"x0": 1, "y0": 2, "x1": math.inf, "y1": 4},
        {"x0": 5, "y0": 2, "x1": 3, "y1": 4},  # reversed x
        {"x0": 1, "y0": 5, "x1": 3, "y1": 4},  # reversed y
        {"x0": 1, "y0": 2, "x1": 1, "y1": 4},  # zero width
        (1, 2, 3),
        "1,2,3,4",
    ],
)
def test_invalid_boxes_raise_and_try_bbox_returns_none(bad):
    with pytest.raises(BBoxError):
        validate_bbox(bad)
    assert try_bbox(bad) is None


def test_fix_order_swaps_reversed_corners():
    assert validate_bbox({"x0": 5, "y0": 9, "x1": 3, "y1": 4}, fix_order=True) == {"x0": 3.0, "y0": 4.0, "x1": 5.0, "y1": 9.0}
    with pytest.raises(BBoxError):  # still degenerate after fixing
        validate_bbox({"x0": 3, "y0": 4, "x1": 3, "y1": 9}, fix_order=True)


def test_xywh_conversion_and_roundtrip():
    assert to_xywh({"x0": 10, "y0": 20, "x1": 40, "y1": 50}) == {"x": 10.0, "y": 20.0, "width": 30.0, "height": 30.0}
    assert from_xywh({"x": 10, "y": 20, "width": 30, "height": 30}) == {"x0": 10.0, "y0": 20.0, "x1": 40.0, "y1": 50.0}
    back = from_xywh(to_xywh(BOX))
    assert all(back[k] == pytest.approx(BOX[k]) for k in BOX)


@pytest.mark.parametrize("bad", [None, {}, {"x": 1, "y": 1, "width": 0, "height": 5}, {"x": 1, "y": 1, "width": -3, "height": 5}, {"x": 1, "y": 1, "width": "a", "height": 5}])
def test_from_xywh_rejects_bad_input(bad):
    with pytest.raises(BBoxError):
        from_xywh(bad)


def test_union_of_several_boxes():
    boxes = [{"x0": 10, "y0": 20, "x1": 30, "y1": 40}, {"x0": 5, "y0": 25, "x1": 25, "y1": 60}, {"x0": 12, "y0": 18, "x1": 50, "y1": 30}]
    assert union_bboxes(boxes) == {"x0": 5.0, "y0": 18.0, "x1": 50.0, "y1": 60.0}


def test_union_single_box_is_a_copy():
    src = {"x0": 1, "y0": 2, "x1": 3, "y1": 4}
    out = union_bboxes([src])
    assert out == {"x0": 1.0, "y0": 2.0, "x1": 3.0, "y1": 4.0}
    out["x0"] = 99
    assert src["x0"] == 1


def test_union_skips_invalid_by_default_and_can_be_strict():
    good = {"x0": 1, "y0": 1, "x1": 2, "y1": 2}
    assert union_bboxes([None, {"x0": "a"}, good, {"x0": 9, "y0": 9, "x1": 1, "y1": 1}]) == good | {"x0": 1.0, "y0": 1.0, "x1": 2.0, "y1": 2.0}
    with pytest.raises(BBoxError):
        union_bboxes([good, None], skip_invalid=False)


@pytest.mark.parametrize("boxes", [[], [None], [{"x0": 1}], iter(())])
def test_union_without_valid_boxes_is_none(boxes):
    assert union_bboxes(boxes) is None


def test_words_from_pymupdf_tuples():
    raw = [(1.0, 2.0, 30.0, 14.0, "शासन", 0, 0, 0), (40, 2, 90, 14, "Test", 0, 0, 1), (1, 2), None]
    assert words_from_pymupdf(raw) == [
        {"text": "शासन", "x0": 1.0, "y0": 2.0, "x1": 30.0, "y1": 14.0},
        {"text": "Test", "x0": 40, "y0": 2, "x1": 90, "y1": 14},
    ]
    assert words_from_pymupdf(None) == []


def _w(text, x0, y0, x1, y1):
    return {"text": text, "x0": x0, "y0": y0, "x1": x1, "y1": y1}


def test_align_words_locates_spans_in_reading_order():
    page = "GR क्रमांक: TEST-०३\nविषय: निधी"
    words = [_w("GR", 0, 0, 10, 10), _w("क्रमांक:", 12, 0, 60, 10), _w("TEST-०३", 62, 0, 120, 10), _w("विषय:", 0, 20, 40, 30), _w("निधी", 42, 20, 80, 30)]
    res = align_words(page, words, prepare_text)
    assert (res.n_words, res.n_invalid_box, res.n_unmatched) == (5, 0, 0)
    assert [page[s.start : s.end] for s in res.spans] == ["GR", "क्रमांक:", "TEST-०३", "विषय:", "निधी"]


def test_align_words_counts_invalid_and_unmatched_and_never_invents_boxes():
    page = "one two three"
    words = [_w("one", 0, 0, 5, 5), _w("two", 9, 0, 5, 5), _w("missing", 0, 0, 5, 5), {"text": "three"}, "junk", _w("", 0, 0, 5, 5), _w("three", 20, 0, 40, 5)]
    res = align_words(page, words, prepare_text)
    assert res.n_invalid_box == 2  # reversed x, and the one with no coordinates
    assert res.n_unmatched == 3  # "missing", "junk", ""
    assert [page[s.start : s.end] for s in res.spans] == ["one", "three"]


def test_align_words_ignores_far_away_false_match():
    page = "alpha " + "x" * 200 + " ा"
    res = align_words(page, [_w("alpha", 0, 0, 5, 5), _w("ा", 0, 0, 5, 5)], prepare_text, max_skip_chars=40)
    assert len(res.spans) == 1 and res.n_unmatched == 1


def test_align_words_prepares_word_text_like_the_page():
    page = prepare_text("\u095c पहिला")  # page text is NFC-decomposed
    res = align_words(page, [_w("\u095c", 0, 0, 5, 5), _w("पहिला", 6, 0, 40, 5)], prepare_text)
    assert len(res.spans) == 2


def test_bbox_for_span_unions_only_overlapping_words():
    page = "aa bb cc dd"
    words = [_w("aa", 0, 0, 10, 10), _w("bb", 12, 0, 22, 10), _w("cc", 0, 20, 10, 30), _w("dd", 12, 20, 22, 30)]
    spans = align_words(page, words, prepare_text).spans
    assert bbox_for_span(spans, 3, 8) == {"x0": 0.0, "y0": 0.0, "x1": 22.0, "y1": 30.0}  # "bb cc"
    assert bbox_for_span(spans, 0, 2) == {"x0": 0.0, "y0": 0.0, "x1": 10.0, "y1": 10.0}
    assert bbox_for_span(spans, 100, 120) is None
    assert bbox_for_span([], 0, 10) is None


def test_synthetic_dataset_boxes_are_valid_except_the_labelled_bad_one():
    path = Path(__file__).resolve().parents[1] / "data" / "samples" / "synthetic_pages.json"
    pages = json.loads(path.read_text(encoding="utf-8"))
    invalid = [(p["gr_id"], p["page"], w["text"]) for p in pages for w in p.get("words", []) if try_bbox(w) is None]
    assert invalid == [("SYNTH0002", 1, "Subject:")]
