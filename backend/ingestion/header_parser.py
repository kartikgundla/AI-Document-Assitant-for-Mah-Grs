import json
import re
import unicodedata
from datetime import date
from pathlib import Path

MONTHS = {
    "january": 1, "jan": 1, "जानेवारी": 1,
    "february": 2, "feb": 2, "फेब्रुवारी": 2,
    "march": 3, "mar": 3, "मार्च": 3,
    "april": 4, "apr": 4, "एप्रिल": 4,
    "may": 5, "मे": 5,
    "june": 6, "jun": 6, "जून": 6,
    "july": 7, "jul": 7, "जुलै": 7,
    "august": 8, "aug": 8, "ऑगस्ट": 8,
    "september": 9, "sep": 9, "सप्टेंबर": 9,
    "october": 10, "oct": 10, "ऑक्टोबर": 10,
    "november": 11, "nov": 11, "नोव्हेंबर": 11,
    "december": 12, "dec": 12, "डिसेंबर": 12,
}
DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def _text(value):
    return unicodedata.normalize("NFC", value or "")


def _parse_date(text):
    value = _text(text).translate(DEVANAGARI_DIGITS).strip()
    numeric = re.search(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b", value)
    if numeric:
        day, month, year = map(int, numeric.groups())
    else:
        named = re.search(
            r"\b(\d{1,2})\s+([^\s,]+)\s*,?\s*(\d{4})\b",
            value,
            flags=re.UNICODE,
        )
        if not named:
            return None
        day, month_name, year = named.groups()
        month = MONTHS.get(month_name.casefold())
        if month is None:
            return None
        day, year = int(day), int(year)

    try:
        parsed = date(year, month, day)
    except ValueError:
        return None
    return parsed.isoformat()


def _extract_subject(text):
    lines = text.splitlines()
    end = None
    for index, line in enumerate(lines):
        if (re.search(r"महाराष्ट्र\s+शासन|विभाग|शासन\s+(?:निर्णय|आदेश)", line)
                and index > 0):
            end = index
            break
    if end is None:
        return None
    title_lines = [
        line.strip() for line in lines[:end]
        if line.strip() and not re.fullmatch(r"[\d०-९\s.,/-]+", line.strip())
    ]
    candidate = " ".join(" ".join(title_lines).split()).strip(" .:-–—")
    if not candidate or len(candidate) > 700:
        return None
    if any(token in candidate for token in ("संदर्भाधीन", "उमेदवारांना", "आयोगाच्या")):
        return None
    return candidate


def parse_gr_header(gr_id, texts):
    candidates = [_text(value) for value in texts if value]
    gr_number = None
    gr_date = None
    subject = None

    for text in candidates:
        if gr_number is None:
            match = re.search(
                r"(?:शासन\s*(?:निर्णय|आदेश)\s*)?क्रमांक\s*[:：\-–]?\s*([^\r\n]+)",
                text,
            )
            if match:
                gr_number = match.group(1).strip(" :-–—")
                gr_number = re.sub(r"\s+", "", gr_number)

        if gr_date is None:
            match = re.search(r"दिनांक\s*[:：]?\s*([^\r\n]+)", text)
            if match:
                gr_date = _parse_date(match.group(1))

        if subject is None:
            subject = _extract_subject(text)

        if gr_number and gr_date and subject:
            break

    return {
        "gr_id": str(gr_id),
        "gr_number": gr_number,
        "gr_date": gr_date,
        "subject": subject,
    }


def upsert_gr_register(register_path, records):
    path = Path(register_path)
    if path.exists():
        existing = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(existing, list):
            raise ValueError(f"GR register must contain a JSON list: {path}")
    else:
        existing = []

    by_id = {}
    for record in existing:
        if not isinstance(record, dict) or not record.get("gr_id"):
            raise ValueError(f"Invalid record in GR register: {path}")
        by_id[str(record["gr_id"])] = record

    for record in records:
        gr_id = str(record["gr_id"])
        merged = by_id.get(gr_id, {"gr_id": gr_id})
        merged.update({key: value for key, value in record.items()
                       if value is not None})
        by_id[gr_id] = merged

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(sorted(by_id.values(), key=lambda item: item["gr_id"]),
                   ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)
