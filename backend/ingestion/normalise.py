"""Conservative cleanup for OCR text; Marathi characters are preserved."""

import re
import unicodedata

NOISE_LINE = re.compile(r"^[\s_=|~:;.,()\-]+$")
OCR_ARTIFACTS = {"Against)", "Against", "|", "_", "===", "~~"}


def clean_text(text):
    value = unicodedata.normalize("NFC", text or "")
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    lines = []
    for raw in value.split("\n"):
        line = re.sub(r"[ \t]+", " ", raw).strip()
        if not line or line in OCR_ARTIFACTS or NOISE_LINE.fullmatch(line):
            continue
        lines.append(line)
    return re.sub(r"(?<=\w)-\n(?=\w)", "", "\n".join(lines)).strip()
