from ingestion.clean import clean_page, clean_pages, clean_word


def W(text, x0, y0, conf=90.0):
    return {"text": text, "x0": x0, "y0": y0, "x1": x0 + 30, "y1": y0 + 12, "conf": conf}


def test_drops_latin_junk_and_symbols_on_marathi_pages():
    assert clean_word(W("UR", 0, 0, 55), "mr") is None
    assert clean_word(W("—", 0, 0), "mr") is None
    assert clean_word(W("जि", 0, 0, 20), "mr") is None            # below MIN_WORD_CONF
    assert clean_word(W("GR", 0, 0, 92), "mr")["text"] == "GR"     # confident Latin word is kept


def test_strips_stray_symbols_inside_words():
    assert clean_word(W("209¢,", 0, 0), "mr")["text"] == "209,"


def test_page_text_rebuilt_and_lines_numbered():
    rec = {"gr_id": 1, "page": 1, "language": "mr", "text": "x"}
    words = [W("शासन", 10, 100), W("निर्णय", 50, 101), W("दिनांक", 10, 130)]
    p = clean_page(rec, words)
    assert p["text"] == "शासन निर्णय दिनांक"
    assert [w["line"] for w in p["words"]] == [1, 1, 2]


def test_text_only_page_falls_back():
    p = clean_page({"gr_id": "a", "page": 2, "text": "शा\u200bसन \n निर्णय"})
    assert p["text"] == "शासन निर्णय" and p["words"] == []


def test_repeated_footer_and_page_numbers_removed():
    pages, words = [], {}
    for n in (1, 2, 3):
        pages.append({"gr_id": "g", "page": n, "text": "", "language": "mr", "page_height": 792.0})
        words.setdefault("g", {})[str(n)] = [
            W("मजकूर", 50, 300), W("पृष्ठ", 50, 770), W("गोपनीय", 100, 770), W(str(n), 300, 775)]
    out = clean_pages(pages, words)
    assert all(p["text"] == "मजकूर" for p in out)


def test_low_confidence_flag():
    out = clean_pages([{"gr_id": "g", "page": 1, "text": "abc def", "ocr_confidence": 31.3}])
    assert out[0]["low_confidence"] is True
