"""The subject of a GR is printed at the top of page 1, above "महाराष्ट्र शासन"."""
import re

_HEADER = re.compile(r"महाराष्ट्?र?\s*शासन(?![\u0900-\u097f])")


def subject_from_page(text: str) -> str:
    m = _HEADER.search(text or "")
    if not m:
        return ""
    subject = " ".join(text[:m.start()].split()).strip(" .-–—:|")
    return subject if 15 <= len(subject) <= 400 else ""