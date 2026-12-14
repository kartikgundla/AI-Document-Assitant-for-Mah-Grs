"""Tests for backend/ingestion/clean.py (all text is synthetic)."""
import pytest

from ingestion.clean import CleaningError, clean_text

LEGAL_MR = "शासन निर्णय क्रमांक: चाचणी-०००१/प्र.क्र.१/कक्ष-१ दिनांक: ०१.०१.२०२४ (१) रुपये ५,००,००० (अ)"
LEGAL_EN = "Resolution No. TEST-0002/Case-5 dated 15.02.2024: Rs. 1,25,000 under Section 12(3)(a)."


@pytest.mark.parametrize("value", [None, "", "   ", "\n\n\t \n", "\u200b\ufeff"])
def test_empty_and_blank_inputs_give_empty_string(value):
    assert clean_text(value) == ""


def test_bytes_are_decoded_and_bad_bytes_do_not_crash():
    assert clean_text("मराठी".encode("utf-8")) == "मराठी"
    out = clean_text(b"abc \xff\xfe def")
    assert out.startswith("abc") and out.endswith("def")


@pytest.mark.parametrize("value", [123, 4.5, ["a"], {"a": 1}, object()])
def test_unsupported_types_raise_meaningful_error(value):
    with pytest.raises(CleaningError):
        clean_text(value)


def test_line_endings_are_unified():
    assert clean_text("a\r\nb\rc\x0cd\u2028e") == "a\nb\nc\nd\ne"


def test_control_characters_and_surrogates_removed():
    assert clean_text("a\x00b\x07c\x1fd\x7fe\x85f") == "abcde\nf"
    assert clean_text("a\ud800b") == "ab"


def test_invisible_layout_characters_removed():
    assert clean_text("a\u00adb\u200bc\ufeffd\u2060e\u200ff") == "abcdef"


def test_zwj_zwnj_kept_after_devanagari_only():
    keep = "क्\u200dष"  # ZWJ after virama changes the rendering
    assert clean_text(keep) == keep
    assert clean_text("क\u200cष") == "क\u200cष"
    assert clean_text("a\u200db\u200cc") == "abc"
    assert clean_text("\u200dक") == "क"


def test_spaces_collapsed_and_unicode_spaces_mapped():
    assert clean_text("a  \t b\u00a0\u00a0c\u2009d\u3000e") == "a b c d e"


def test_trailing_and_leading_line_spaces_removed():
    assert clean_text("  one  \n   two   \n") == "one\ntwo"


def test_repeated_blank_lines_collapse_to_one_paragraph_break():
    assert clean_text("a\n\n\n\n\nb\n \n \n \nc") == "a\n\nb\n\nc"


def test_single_newlines_are_preserved():
    assert clean_text("(१) पहिले\n(२) दुसरे") == "(१) पहिले\n(२) दुसरे"


@pytest.mark.parametrize("text", [LEGAL_MR, LEGAL_EN, LEGAL_MR + " " + LEGAL_EN, "Clause 4: या योजनेअंतर्गत १५ दिवसांत।"])
def test_meaningful_content_is_unchanged(text):
    assert clean_text(text) == text


def test_messy_mixed_language_text():
    messy = "\ufeff  GR क्रमांक:\u00a0TEST-०३ \r\n\r\n\r\n\r\nविषय:  Test   विभाग\t\x00  (a) \n"
    assert clean_text(messy) == "GR क्रमांक: TEST-०३\n\nविषय: Test विभाग (a)"


@pytest.mark.parametrize("text", ["a\u200b b\r\n\r\n\r\nc", "क्\u200dष  \u00a0x", "", "  \n x  "])
def test_cleaning_is_idempotent(text):
    once = clean_text(text)
    assert clean_text(once) == once
