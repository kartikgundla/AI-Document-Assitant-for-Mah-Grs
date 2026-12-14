from ingestion.normalise import fold_for_match, normalise_text, to_ascii_digits, tokenize


def test_removes_invisible_characters():
    assert normalise_text("शा\u200bसन\u200d") == "शासन"


def test_joins_split_matra():
    assert normalise_text("शासन निर्णय क्र ा") == "शासन निर्णय क्रा"


def test_digits_and_folding():
    assert to_ascii_digits("२०१८-१९") == "2018-19"
    assert fold_for_match("दिनांक: २७ जून, २०१८.") == "दिनांक 27 जून 2018"


def test_nfc_makes_equal_strings_equal():
    assert normalise_text("e\u0301") == normalise_text("\u00e9")


def test_tokenize_keeps_devanagari_words_whole():
    assert tokenize("शासन निर्णय, क्र. २१०") == ["शासन", "निर्णय", "क्र", "210"]


def test_empty():
    assert normalise_text(None) == "" and tokenize("") == []
