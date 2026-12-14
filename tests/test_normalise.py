"""Tests for backend/ingestion/normalise.py."""
import unicodedata

import pytest

from ingestion.normalise import contains_devanagari, is_normalised, normalise_text, prepare_text

MARATHI = "महाराष्ट्र शासन निर्णय क्रमांक: ०००१, दिनांक ०१/०१/२०२४"


def test_nfc_is_default_and_composes():
    assert normalise_text("e\u0301") == "\u00e9"
    assert normalise_text("e\u0301") == unicodedata.normalize("NFC", "e\u0301")


def test_normal_marathi_is_unchanged_and_stays_devanagari():
    out = normalise_text(MARATHI)
    assert out == MARATHI
    assert contains_devanagari(out)


def test_zwj_is_preserved():
    s = "क्\u200dष"
    assert normalise_text(s) == s


def test_precomposed_nukta_letters_are_decomposed_by_nfc():
    # U+095C (ड़) is a composition exclusion: NFC gives U+0921 U+093C (same appearance).
    assert normalise_text("\u095c") == "\u0921\u093c"
    assert is_normalised(normalise_text("\u095c"))
    assert not is_normalised("\u095c")


def test_no_transliteration_or_translation():
    assert normalise_text("Government resolution") == "Government resolution"
    assert normalise_text("शासन") == "शासन"
    assert contains_devanagari(normalise_text("शासन")) and not contains_devanagari("shasan")


def test_mixed_language_and_digits_and_punctuation_preserved():
    s = "GR क्रमांक TEST-०३/2024 (a) — “quote” §12.3 ₹5,00,000"
    assert normalise_text(s) == unicodedata.normalize("NFC", s)
    for token in ["०३", "2024", "(a)", "§12.3", "₹5,00,000", "—"]:
        assert token in normalise_text(s)


@pytest.mark.parametrize("value", [None, ""])
def test_empty_inputs(value):
    assert normalise_text(value) == ""


def test_non_string_raises():
    with pytest.raises(TypeError):
        normalise_text(5)


def test_unknown_form_raises():
    with pytest.raises(ValueError):
        normalise_text("a", "NFX")


def test_lossy_compat_forms_need_explicit_opt_in():
    with pytest.raises(ValueError):
        normalise_text("x²", "NFKC")
    assert normalise_text("x²", "NFKC", allow_compat=True) == "x2"


def test_nfd_is_available_and_roundtrips_to_nfc():
    nfd = normalise_text("\u00e9", "NFD")
    assert nfd == "e\u0301"
    assert normalise_text(nfd) == "\u00e9"


def test_normalisation_is_idempotent():
    once = normalise_text("\u095c e\u0301 क्\u200dष")
    assert normalise_text(once) == once


def test_prepare_text_cleans_then_normalises():
    assert prepare_text("\u095c\u00a0\u00a0x\r\n") == "\u0921\u093c x"
    assert prepare_text(None) == ""
    out = prepare_text("a\u200b  b")
    assert prepare_text(out) == out
