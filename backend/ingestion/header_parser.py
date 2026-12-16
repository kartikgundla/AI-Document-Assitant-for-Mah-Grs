"""Build ``data/gr_register.json`` (docs/data-format.md, section 1).

What is reliable and what is best effort
    * ``gr_date``    from the GR id (YYYYMMDDHHMMSS + 4 digits). Reliable: it matched the
                     printed date in every GR checked by hand.
    * ``department`` from ``data/download_manifest.csv`` (written by download.py).
    * ``gr_number`` and ``subject`` are read from page 1 with regexes. Best effort: pages
                     whose text layer uses a legacy font come out garbled, and then the
                     value is garbled too. Anything not found stays ``null`` (never guessed).

Run from ``backend/`` (after ``python -m ingestion.load_pages``)::

    python -m ingestion.header_parser
"""

from __future__ import annotations

import csv
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

__all__ = ["date_from_gr_id", "parse_gr_number", "parse_subject", "build_register", "main"]

_DASHES = "-:–—ः"  # ः (visarga) is how "क्रमांकः" is usually written
DEFAULT_DEPARTMENT = "Higher and Technical Education Department"
# Heading line such as "शासन निर्णय क्रमांक : XYZ" or "शासन आदेश क्र. XYZ". The text layer often garbles
# the letters ("शासि", "िासन", "क्रमांल", "क्रमाांक"), so the first word is any 3-6 Devanagari letters,
# the second any word, and the keyword is "क्र" plus an optional "मांक"-like tail. References further
# down ("संदर्भ :- 1) शासन ... क्र. ...") do not match because the line must start with that first word.
_NUMBER_RE = re.compile(r"^\s*[\u0900-\u097F]{3,6}\s+\S+\s+क्र(?:मा[ंा]*\S?|ं)?\.?\s*[" + _DASHES + r"]*\s*(?P<num>\S.*)")
_NUMBER_EN_RE = re.compile(r"Government\s+(?:Resolution|Order|Circular)\s*(?:No\.?|Number)\s*[" + _DASHES + r"]*\s*(?P<num>\S.*)", re.IGNORECASE)
_SUBJECT_MARK_RE = re.compile(r"^\s*(?:विषय|Subject)\s*[" + _DASHES + r"]*\s*(?P<rest>.*)$", re.IGNORECASE)
_SUBJECT_STOP_RE = re.compile(r"(प्रस्तावना|संदर्भ|वाचा|Reference|Preamble)", re.IGNORECASE)
_TITLE_BREAK_RE = re.compile(r"महाराष्ट्र\s+शासन|Government\s+of\s+Maharashtra", re.IGNORECASE)


def date_from_gr_id(gr_id: str) -> Optional[str]:
    """``'201801011619226708'`` -> ``'2018-01-01'``; ``None`` if the id has no valid date."""
    m = re.match(r"^(\d{4})(\d{2})(\d{2})\d{6}", str(gr_id))
    if not m:
        return None
    try:
        return datetime(int(m[1]), int(m[2]), int(m[3])).date().isoformat()
    except ValueError:
        return None


def parse_gr_number(text: Optional[str], max_lines: int = 40) -> Optional[str]:
    """First GR number found in the top ``max_lines`` lines of page 1, else ``None``."""
    for line in (text or "").splitlines()[:max_lines]:
        m = _NUMBER_RE.match(line) or _NUMBER_EN_RE.search(line)
        if m:
            num = re.sub(r"\s+", " ", m.group("num")).strip(" .,-:ः")
            if len(num) >= 3:
                return num[:120]
    return None


def parse_subject(text: Optional[str], max_lines: int = 40) -> Optional[str]:
    """Subject line(s): after a "विषय :-" marker, else the title lines above "महाराष्ट्र शासन"."""
    lines = [ln.strip() for ln in (text or "").splitlines()[:max_lines]]
    for i, ln in enumerate(lines):
        m = _SUBJECT_MARK_RE.match(ln)
        if m:
            parts = [m.group("rest")] if m.group("rest") else []
            for nxt in lines[i + 1 : i + 5]:
                if not nxt or _SUBJECT_STOP_RE.search(nxt):
                    break
                parts.append(nxt)
            subject = re.sub(r"\s+", " ", " ".join(parts)).strip()
            if subject:
                return subject[:300]
    for i, ln in enumerate(lines):
        if _TITLE_BREAK_RE.search(ln) and i > 0:
            subject = re.sub(r"\s+", " ", " ".join(x for x in lines[:i] if x)).strip()
            if 5 <= len(subject) <= 300:
                return subject
            break
    return None


def _read_manifest(path: Path) -> Dict[str, Dict[str, str]]:
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8", newline="") as f:
        return {row["gr_id"]: row for row in csv.DictReader(f) if row.get("gr_id")}


def build_register(pages: List[Dict[str, Any]], manifest: Dict[str, Dict[str, str]], *, pdf_ref_prefix: str = "data/pdfs") -> List[Dict[str, Any]]:
    """One register entry per GR found in ``pages``."""
    by_gr: Dict[str, List[Dict[str, Any]]] = {}
    for rec in pages:
        by_gr.setdefault(str(rec["gr_id"]), []).append(rec)

    register = []
    for gr_id in sorted(by_gr):
        recs = sorted(by_gr[gr_id], key=lambda r: r["page"])
        first = recs[0]
        row = manifest.get(gr_id, {})
        dept = (row.get("department") or "").replace("_", " ").strip() or DEFAULT_DEPARTMENT
        register.append(
            {
                "gr_id": gr_id,
                "gr_number": parse_gr_number(first.get("text")),
                "gr_date": date_from_gr_id(gr_id),
                "department": dept,
                "subject": parse_subject(first.get("text")),
                "language": first.get("language"),
                "num_pages": max(r["page"] for r in recs),
                "pdf_path": f"{pdf_ref_prefix}/{gr_id}.pdf",
                "source_url": None,  # not known from the manifest; fill in if a public URL exists
            }
        )
    return register


def main(argv: Optional[List[str]] = None) -> int:
    import config

    pages = json.loads(Path(config.PAGES_FILE).read_text(encoding="utf-8"))
    manifest = _read_manifest(config.DATA_DIR / "download_manifest.csv")
    register = build_register(pages, manifest)

    out = Path(config.REGISTER_FILE)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(register, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, out)

    n = len(register)
    print(f"{n} GRs -> {out}")
    for field in ("gr_number", "gr_date", "department", "subject"):
        print(f"  {field}: found for {sum(1 for r in register if r[field])}/{n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())