from ingestion.chunk import box_from_words, chunk_page, chunk_pages


def page_with_words(n, per_line=10):
    words = []
    for i in range(n):
        words.append({"text": f"शब्द{i}", "x0": 72.0 + (i % per_line) * 40, "y0": 100.0 + (i // per_line) * 15,
                      "x1": 72.0 + (i % per_line) * 40 + 35, "y1": 112.0 + (i // per_line) * 15,
                      "line": i // per_line + 1})
    return {"gr_id": "g1", "page": 3, "words": words, "text": " ".join(w["text"] for w in words),
            "source": "ocr", "ocr_confidence": 85.0}


def test_small_page_is_one_chunk_with_exact_box():
    c = chunk_page(page_with_words(5))
    assert len(c) == 1 and c[0]["chunk_id"] == "g1_p3_c1" and c[0]["page"] == 3
    assert c[0]["bbox"] == {"page": 3, "x": 72.0, "y": 100.0, "width": 35 + 4 * 40, "height": 12.0}


def test_long_page_splits_inside_size_limits_and_keeps_page():
    chunks = chunk_page(page_with_words(300), target=300, max_chars=420)
    assert len(chunks) > 3
    assert all(len(c["text"]) <= 420 and c["page"] == 3 for c in chunks)
    assert [c["chunk_id"] for c in chunks] == [f"g1_p3_c{i}" for i in range(1, len(chunks) + 1)]


def test_every_word_is_covered_and_chunks_overlap():
    p = page_with_words(200)
    chunks = chunk_page(p, target=300, max_chars=420, overlap_words=5)
    covered = set(" ".join(c["text"] for c in chunks).split())
    assert covered == {w["text"] for w in p["words"]}
    assert chunks[1]["text"].split()[0] in chunks[0]["text"].split()


def test_offsets_point_into_page_text():
    p = page_with_words(120)
    for c in chunk_page(p, target=300, max_chars=420):
        assert p["text"][c["char_start"]:c["char_end"]] == c["text"]


def test_no_tiny_last_chunk():
    chunks = chunk_page(page_with_words(120), target=300, max_chars=420)
    assert all(len(c["text"]) >= 0.3 * 300 for c in chunks)


def test_line_boxes_one_per_line():
    c = chunk_page(page_with_words(25))[0]
    assert len(c["line_boxes"]) == 3 and set(c["line_boxes"][0]) == {"x", "y", "width", "height"}


def test_text_only_page_has_no_box():
    c = chunk_page({"gr_id": "g", "page": 1, "words": [], "text": "एक दोन तीन"})
    assert c[0]["bbox"] is None and c[0]["line_boxes"] == []


def test_empty_page_gives_no_chunks():
    assert chunk_page({"gr_id": "g", "page": 1, "words": [], "text": ""}) == []


def test_box_from_words_empty():
    assert box_from_words([], 1) is None
