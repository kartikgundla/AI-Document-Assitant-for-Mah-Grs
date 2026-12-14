"""Marathi / Devanagari Unicode normalisation and matching helpers."""
import re
import unicodedata

# Zero-width space/non-joiner/joiner, word joiner, BOM, soft hyphen: invisible, break matching.
_INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"))
_DIGITS = {ord(d): str(i) for i, d in enumerate("०१२३४५६७८९")}
_QUOTES = {ord("‘"): "'", ord("’"): "'", ord("“"): '"', ord("”"): '"',
           ord("\u00a0"): " ", ord("\u2009"): " ", ord("\u202f"): " "}

# a space directly before a vowel sign / virama / anusvara / chandrabindu is an OCR split
_SPACE_BEFORE_SIGN = re.compile(r"[ \t]+([\u093a-\u094d\u0901-\u0903])")
_SPACES = re.compile(r"[ \t]+")
_NOT_TOKEN = re.compile(r"[^0-9a-z\u0900-\u0963\u0970-\u097f]+")  # keeps Devanagari, drops danda
_TOKEN = re.compile(r"[0-9a-z\u0900-\u0963\u0970-\u097f]+")


def to_ascii_digits(text: str) -> str:
    """Devanagari digits (०-९) -> ASCII (0-9)."""
    return (text or "").translate(_DIGITS)


def normalise_text(text: str) -> str:
    """Safe normalisation for display AND search. Keeps line breaks and Devanagari digits."""
    if not text:
        return ""
    t = unicodedata.normalize("NFC", text)
    t = t.translate(_INVISIBLE).translate(_QUOTES)
    t = _SPACE_BEFORE_SIGN.sub(r"\1", t)
    t = _SPACES.sub(" ", t)
    return "\n".join(line.strip() for line in t.split("\n")).strip()


def fold_for_match(text: str) -> str:
    """Aggressive form for matching (BM25, quote verification): ASCII digits, lowercase,
    no punctuation, single spaces. Never show this to users."""
    t = to_ascii_digits(normalise_text(text)).lower()
    return _NOT_TOKEN.sub(" ", t).strip()


def tokenize(text: str) -> list:
    """Tokens for keyword search. Use this for documents AND queries."""
    return _TOKEN.findall(to_ascii_digits(normalise_text(text)).lower())
