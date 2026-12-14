"""Short, page-linked GR summaries (extractive: every point is a real sentence from a real page,
so each one can be cited and verified). Output format = docs/data-format.md section 6.

Run from backend/:  python -m ingestion.summarise
"""
import json
import re
from pathlib import Path

import config
from ingestion.clean import clean_pages
from ingestion.load_pages import load_page_store
from ingestion.normalise import to_ascii_digits

_SPLIT = re.compile(r"(?<=[.।?!])\s+")
MIN_SENT = 40
MAX_POINT = 300
# cue words for "what was decided" in Marathi GRs
CUES = ("शासन निर्णय", "निर्णय", "मान्यता", "मंजूर", "आदेश", "अनुदान", "नियुक्ती", "प्रशासकीय",
        "येत आहे", "येत आहेत", "देण्यात", "करण्यात", "approved", "sanction")
DECISION_VERBS = ("येत आहे", "येत आहेत", "आले आहे", "आले आहेत")


def split_sentences(text: str) -> list:
    """Split on sentence ends, then merge fragments (e.g. 'क्र.', 'दि.') into the next piece."""
    out, buf = [], ""
    for piece in _SPLIT.split(text.strip()):
        buf = f"{buf} {piece}".strip()
        if len(buf) >= MIN_SENT:
            out.append(buf)
            buf = ""
    if buf:
        if out:
            out[-1] += " " + buf
        else:
            out.append(buf)
    return out


def _trim(s: str) -> str:
    if len(s) <= MAX_POINT:
        return s
    return s[:MAX_POINT].rsplit(" ", 1)[0] + "…"


def summarise_gr(gr_pages: list, n_points=5) -> dict:
    scored = []
    for p in gr_pages:
        for s in split_sentences(p["text"]):
            if len(to_ascii_digits(s)) < MIN_SENT:
                continue
            score = sum(2 for c in CUES if c in s) + sum(3 for v in DECISION_VERBS if v in s)
            score += 1 if p["page"] == 1 else 0
            if p.get("low_confidence"):
                score -= 3                                   # don't summarise from shaky OCR
            scored.append((score, p["page"], s))
    best = sorted(scored, key=lambda x: (-x[0], x[1]))[:n_points]
    best.sort(key=lambda x: x[1])                            # read in page order
    return {"gr_id": gr_pages[0]["gr_id"],
            "points": [{"text": _trim(s), "page": pg} for _, pg, s in best]}


def summarise_all(clean: list, n_points=5) -> list:
    by_gr = {}
    for p in clean:
        by_gr.setdefault(p["gr_id"], []).append(p)
    return [summarise_gr(sorted(v, key=lambda p: p["page"]), n_points) for v in by_gr.values()]


if __name__ == "__main__":
    pages, words = load_page_store()
    result = summarise_all(clean_pages(pages, words))
    Path(config.SUMMARIES_FILE).parent.mkdir(parents=True, exist_ok=True)
    Path(config.SUMMARIES_FILE).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(result)} summaries -> {config.SUMMARIES_FILE}")
